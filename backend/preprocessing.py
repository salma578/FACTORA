"""Dataset cleaning, leakage-aware splitting, and training-only TF-IDF fitting."""

import argparse
import hashlib
import html
import json
import math
import re
import sys
import unicodedata
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
import sklearn
from datasketch import MinHash, MinHashLSH
from scipy.sparse import save_npz
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.pipeline import Pipeline


PROJECT_ROOT = Path(__file__).resolve().parents[1]
RANDOM_SEED = 42
NEAR_DUPLICATE_THRESHOLD = 0.90
MINHASH_CANDIDATE_THRESHOLD = 0.80
MINHASH_PERMUTATIONS = 64
SHINGLE_WIDTH = 5
MAX_SHINGLES_PER_ARTICLE = 96
MIN_SHINGLES_PER_ARTICLE = 20
CLASS_NAMES = {0: "fake", 1: "real"}
INPUT_FILES = (("Fake.csv", 0), ("True.csv", 1))

HTML_TAG_RE = re.compile(r"<[^>]*>")
WHITESPACE_RE = re.compile(r"\s+")
URL_RE = re.compile(r"\b(?:https?://|www\.)\S+", re.IGNORECASE)
TOKEN_RE = re.compile(r"(?u)\b[\w]+(?:['’][\w]+)*\b")
WIRE_ATTRIBUTION_RE = re.compile(
    r"^\s*(?:[A-Z][A-Z0-9 .,'’/&-]{1,70}?\s+)?"
    r"\((?:Reuters|Associated Press|AP|Agence France-Presse)\)"
    r"\s*[-–—:]\s*",
    re.IGNORECASE,
)
SOURCE_MENTION_PATTERNS = {
    "Reuters": re.compile(r"\bReuters\b", re.IGNORECASE),
    "Associated Press": re.compile(r"\bAssociated\s+Press\b", re.IGNORECASE),
    "Agence France-Presse": re.compile(r"\bAgence\s+France-Presse\b", re.IGNORECASE),
    "AP": re.compile(r"\bAP\b"),
}
SOURCE_NAME_PATTERN = (
    r"(?:the\s+)?(?:Reuters|Associated\s+Press|Agence\s+France-Presse|AP)"
)
SOURCE_ATTRIBUTION_PHRASE_RE = re.compile(
    rf"\b(?:according\s+to|source\s*:?)\s*{SOURCE_NAME_PATTERN}"
    rf"(?:\s*(?:,|and|or)\s*{SOURCE_NAME_PATTERN})*\s*[,;:]?",
    re.IGNORECASE,
)


def _surface_text(value: Any) -> str:
    if value is None or pd.isna(value):
        return ""
    text = html.unescape(str(value))
    text = HTML_TAG_RE.sub(" ", text)
    text = unicodedata.normalize("NFKC", text)
    return WHITESPACE_RE.sub(" ", text).strip()


def _remove_wire_attribution(text: str) -> tuple[str, bool]:
    cleaned, count = WIRE_ATTRIBUTION_RE.subn("", text, count=1)
    return WHITESPACE_RE.sub(" ", cleaned).strip(), count > 0


def _remove_source_mentions(text: str) -> str:
    text = SOURCE_ATTRIBUTION_PHRASE_RE.sub(" ", text)
    for pattern in SOURCE_MENTION_PATTERNS.values():
        text = pattern.sub(" ", text)
    text = re.sub(r"\b(?:and|or)\s*(?=[,;:.])", " ", text, flags=re.IGNORECASE)
    text = re.sub(r"\s+([,;:.])", r"\1", text)
    text = text.lstrip(" ,;:/-")
    return WHITESPACE_RE.sub(" ", text).strip()


def combine_article_text(headline: Any, article: Any) -> str:
    """Combine headline and body consistently after minimal markup cleanup."""
    clean_headline, _ = _remove_wire_attribution(_surface_text(headline))
    clean_article, _ = _remove_wire_attribution(_surface_text(article))
    clean_headline = _remove_source_mentions(clean_headline)
    clean_article = _remove_source_mentions(clean_article)
    parts = [part for part in (clean_headline, clean_article) if part]
    return "\n".join(parts)


def prepare_bert_text(headline: Any, article: Any) -> str:
    """Return the case- and punctuation-preserving text used by DistilBERT."""
    return combine_article_text(headline, article)


def clean_classical_text(text: Any) -> str:
    """Normalize text for word TF-IDF while preserving negation tokens."""
    cleaned = _surface_text(text)
    cleaned, _ = _remove_wire_attribution(cleaned)
    cleaned = _remove_source_mentions(cleaned)
    cleaned = URL_RE.sub(" ", cleaned)
    cleaned = cleaned.casefold()
    return WHITESPACE_RE.sub(" ", cleaned).strip()


def tokenize_cleaned_text(text: str) -> list[str]:
    return TOKEN_RE.findall(text)


def tokenize_classical_text(text: Any) -> list[str]:
    return tokenize_cleaned_text(clean_classical_text(text))


def make_tfidf_pipeline() -> Pipeline:
    vectorizer = TfidfVectorizer(
        preprocessor=clean_classical_text,
        tokenizer=tokenize_cleaned_text,
        token_pattern=None,
        lowercase=False,
        stop_words=None,
        ngram_range=(1, 2),
        min_df=2,
        sublinear_tf=True,
    )
    return Pipeline([("tfidf", vectorizer)])


def transform_article(
    headline: Any,
    article: Any,
    fitted_pipeline: Pipeline,
):
    """Transform one article with the same text assembly and fitted TF-IDF pipeline."""
    return fitted_pipeline.transform([combine_article_text(headline, article)])


def _make_record_id(filename: str, row_number: int) -> str:
    return hashlib.sha256(f"{filename}:{row_number}".encode("utf-8")).hexdigest()


def _is_missing_or_blank(series: pd.Series) -> pd.Series:
    blank = series.astype("string").str.strip().eq("").fillna(False)
    return series.isna() | blank


def _load_raw_articles(dataset_dir: Path) -> tuple[pd.DataFrame, dict[str, Any]]:
    frames = []
    file_stats: dict[str, Any] = {}
    source_prefix_counts = {name: 0 for name in CLASS_NAMES.values()}
    source_marker_row_counts = {
        name: {marker: 0 for marker in SOURCE_MENTION_PATTERNS}
        for name in CLASS_NAMES.values()
    }
    empty_combined_count = 0

    for filename, label in INPUT_FILES:
        path = dataset_dir / filename
        if not path.is_file():
            raise FileNotFoundError(
                f"Required dataset file not found: {path}. "
                "Place Fake.csv and True.csv directly in the dataset folder."
            )
        raw = pd.read_csv(
            path,
            encoding="utf-8-sig",
            encoding_errors="replace",
            low_memory=False,
        )
        raw.columns = [str(column).strip().lower() for column in raw.columns]
        if "text" not in raw.columns:
            raise ValueError(f"{filename} must contain a 'text' column.")
        if "title" not in raw.columns:
            raw["title"] = ""

        missing = {
            column: int(_is_missing_or_blank(raw[column]).sum())
            for column in raw.columns
        }
        file_stats[filename] = {
            "rows_loaded": int(len(raw)),
            "columns": list(raw.columns),
            "missing_or_blank_values": missing,
        }
        date_column = raw["date"] if "date" in raw.columns else pd.Series("", index=raw.index)
        records = []
        for row_number, (headline, article, publication_date) in enumerate(
            zip(raw["title"], raw["text"], date_column, strict=True)
        ):
            clean_headline = _surface_text(headline)
            clean_article = _surface_text(article)
            raw_combined = f"{clean_headline} {clean_article}"
            _, has_headline_attribution = _remove_wire_attribution(clean_headline)
            _, has_article_attribution = _remove_wire_attribution(clean_article)
            if has_headline_attribution or has_article_attribution:
                source_prefix_counts[CLASS_NAMES[label]] += 1
            for marker, pattern in SOURCE_MENTION_PATTERNS.items():
                if pattern.search(raw_combined):
                    source_marker_row_counts[CLASS_NAMES[label]][marker] += 1
            bert_text = prepare_bert_text(headline, article)
            if not bert_text:
                empty_combined_count += 1
                continue
            records.append(
                {
                    "record_id": _make_record_id(filename, row_number),
                    "headline": clean_headline,
                    "bert_text": bert_text,
                    "publication_date": _surface_text(publication_date),
                    "label": label,
                    "_source_file": filename,
                    "_source_row": row_number,
                }
            )
        frames.append(pd.DataFrame.from_records(records))

    articles = pd.concat(frames, ignore_index=True)
    articles["_dedup_key"] = articles["bert_text"].map(clean_classical_text)
    stats = {
        "input_files": file_stats,
        "rows_with_empty_combined_text_dropped": empty_combined_count,
        "leading_wire_attribution_rows_detected": source_prefix_counts,
        "source_marker_rows_detected_before_cleaning": source_marker_row_counts,
    }
    return articles, stats


def _audit_rows(frame: pd.DataFrame, reason: str) -> list[dict[str, Any]]:
    return [
        {
            "record_id": row["record_id"],
            "source_file": row["_source_file"],
            "label": CLASS_NAMES[int(row["label"])],
            "reason": reason,
            "headline_excerpt": str(row["headline"])[:240],
        }
        for row in frame[["record_id", "_source_file", "label", "headline"]].to_dict(
            orient="records"
        )
    ]


def _collapse_exact_duplicates(
    articles: pd.DataFrame,
) -> tuple[pd.DataFrame, dict[str, int], list[dict[str, Any]]]:
    audit: list[dict[str, Any]] = []
    label_counts = articles.groupby("_dedup_key", sort=False)["label"].nunique()
    conflict_keys = set(label_counts[label_counts.gt(1)].index)
    exact_conflicts = articles.loc[articles["_dedup_key"].isin(conflict_keys)]
    audit.extend(_audit_rows(exact_conflicts, "conflicting exact-duplicate labels"))
    eligible = articles.loc[~articles["_dedup_key"].isin(conflict_keys)].copy()

    eligible["_content_length"] = eligible["bert_text"].str.len()
    eligible = eligible.sort_values(
        ["_content_length", "_source_file", "_source_row"],
        ascending=[False, True, True],
        kind="stable",
    )
    duplicate_mask = eligible.duplicated("_dedup_key", keep="first")
    exact_duplicates = eligible.loc[duplicate_mask]
    audit.extend(_audit_rows(exact_duplicates, "exact duplicate collapsed"))
    unique_articles = eligible.loc[~duplicate_mask].copy()
    unique_articles = unique_articles.sort_values(
        ["_source_file", "_source_row"], kind="stable"
    )
    return unique_articles, {
        "exact_conflict_groups": int(len(conflict_keys)),
        "exact_conflict_rows_removed": int(len(exact_conflicts)),
        "exact_duplicate_rows_removed": int(len(exact_duplicates)),
    }, audit


def _sampled_shingles(text: str) -> list[bytes]:
    tokens = TOKEN_RE.findall(text)
    window_count = len(tokens) - SHINGLE_WIDTH + 1
    if window_count < MIN_SHINGLES_PER_ARTICLE:
        return []
    step = max(1, math.ceil(window_count / MAX_SHINGLES_PER_ARTICLE))
    return [
        " ".join(tokens[start : start + SHINGLE_WIDTH]).encode("utf-8")
        for start in range(0, window_count, step)
    ]


class _UnionFind:
    def __init__(self, size: int):
        self.parent = list(range(size))
        self.rank = [0] * size

    def find(self, value: int) -> int:
        while self.parent[value] != value:
            self.parent[value] = self.parent[self.parent[value]]
            value = self.parent[value]
        return value

    def union(self, left: int, right: int) -> None:
        left_root = self.find(left)
        right_root = self.find(right)
        if left_root == right_root:
            return
        if self.rank[left_root] < self.rank[right_root]:
            left_root, right_root = right_root, left_root
        self.parent[right_root] = left_root
        if self.rank[left_root] == self.rank[right_root]:
            self.rank[left_root] += 1


def _find_near_duplicate_groups(
    articles: pd.DataFrame,
) -> tuple[pd.DataFrame, dict[str, int], list[dict[str, Any]]]:
    work = articles.reset_index(drop=True).copy()
    union_find = _UnionFind(len(work))
    lsh = MinHashLSH(
        threshold=MINHASH_CANDIDATE_THRESHOLD,
        num_perm=MINHASH_PERMUTATIONS,
    )
    near_duplicate_pairs = 0

    for row_index, text in enumerate(work["_dedup_key"]):
        shingles = _sampled_shingles(text)
        if not shingles:
            continue
        signature = MinHash(num_perm=MINHASH_PERMUTATIONS, seed=RANDOM_SEED)
        for shingle in shingles:
            signature.update(shingle)
        current_shingles: set[bytes] | None = None
        for candidate_key in lsh.query(signature):
            candidate_index = int(candidate_key)
            if current_shingles is None:
                current_shingles = set(shingles)
            candidate_shingles = set(
                _sampled_shingles(work.at[candidate_index, "_dedup_key"])
            )
            union_size = len(current_shingles | candidate_shingles)
            similarity = (
                len(current_shingles & candidate_shingles) / union_size
                if union_size
                else 0
            )
            if similarity >= NEAR_DUPLICATE_THRESHOLD:
                union_find.union(row_index, candidate_index)
                near_duplicate_pairs += 1
        lsh.insert(str(row_index), signature)

    work["_group_root"] = [union_find.find(index) for index in range(len(work))]
    group_sizes = work.groupby("_group_root", sort=False)["_group_root"].transform("size")
    duplicated_groups = work.loc[group_sizes.gt(1)]
    conflicting_roots = set(
        duplicated_groups.groupby("_group_root")["label"]
        .nunique()
        .loc[lambda values: values.gt(1)]
        .index
    )
    conflicting_near = work.loc[work["_group_root"].isin(conflicting_roots)]
    audit = _audit_rows(
        conflicting_near,
        "near-duplicate group has conflicting labels",
    )
    eligible = work.loc[~work["_group_root"].isin(conflicting_roots)].copy()
    collapsible_group_count = int(
        eligible["_group_root"].value_counts().gt(1).sum()
    )
    eligible["_content_length"] = eligible["bert_text"].str.len()
    eligible = eligible.sort_values(
        ["_content_length", "_source_file", "_source_row"],
        ascending=[False, True, True],
        kind="stable",
    )
    near_duplicate_mask = eligible.duplicated("_group_root", keep="first")
    near_duplicate_rows = eligible.loc[near_duplicate_mask]
    audit.extend(_audit_rows(near_duplicate_rows, "near duplicate collapsed"))
    retained = eligible.loc[~near_duplicate_mask].copy()

    retained["group_id"] = retained["_group_root"].map(
        lambda value: hashlib.sha256(f"near-duplicate-group:{value}".encode("utf-8")).hexdigest()
    )
    retained = retained.sort_values(
        ["_source_file", "_source_row"], kind="stable"
    ).reset_index(drop=True)
    return retained, {
        "near_duplicate_similarity_threshold": NEAR_DUPLICATE_THRESHOLD,
        "near_duplicate_pairs_above_threshold": int(near_duplicate_pairs),
        "near_duplicate_groups_collapsed": collapsible_group_count,
        "near_duplicate_rows_removed": int(len(near_duplicate_rows)),
        "conflicting_near_duplicate_groups": int(len(conflicting_roots)),
        "conflicting_near_duplicate_rows_removed": int(len(conflicting_near)),
    }, audit


def split_grouped(
    articles: pd.DataFrame,
    random_state: int = RANDOM_SEED,
) -> dict[str, pd.DataFrame]:
    """Create approximately 80/10/10 stratified splits with disjoint groups."""
    if articles["label"].nunique() != 2:
        raise ValueError("Both classes are required to create stratified splits.")
    if articles["group_id"].nunique() < 10:
        raise ValueError("At least 10 distinct article groups are required.")

    labels = articles["label"].to_numpy()
    groups = articles["group_id"].to_numpy()
    outer = StratifiedGroupKFold(n_splits=10, shuffle=True, random_state=random_state)
    train_validation_indices, test_indices = next(
        outer.split(np.zeros(len(articles)), labels, groups)
    )
    train_validation = articles.iloc[train_validation_indices].reset_index(drop=True)
    inner = StratifiedGroupKFold(
        n_splits=9,
        shuffle=True,
        random_state=random_state + 1,
    )
    train_indices, validation_indices = next(
        inner.split(
            np.zeros(len(train_validation)),
            train_validation["label"].to_numpy(),
            train_validation["group_id"].to_numpy(),
        )
    )
    splits = {
        "train": train_validation.iloc[train_indices].reset_index(drop=True),
        "validation": train_validation.iloc[validation_indices].reset_index(drop=True),
        "test": articles.iloc[test_indices].reset_index(drop=True),
    }

    group_sets = {
        name: set(frame["group_id"]) for name, frame in splits.items()
    }
    split_names = tuple(splits)
    for index, left in enumerate(split_names):
        for right in split_names[index + 1 :]:
            if group_sets[left] & group_sets[right]:
                raise RuntimeError(f"Article groups overlap between {left} and {right}.")
    return splits


def _distribution(frame: pd.DataFrame) -> dict[str, Any]:
    counts = frame["label"].value_counts().reindex([0, 1], fill_value=0)
    return {
        "rows": int(len(frame)),
        "class_counts": {
            CLASS_NAMES[label]: int(counts[label]) for label in CLASS_NAMES
        },
        "class_percentages": {
            CLASS_NAMES[label]: round(float(counts[label] / len(frame) * 100), 2)
            if len(frame)
            else 0
            for label in CLASS_NAMES
        },
        "groups": int(frame["group_id"].nunique()),
    }


def _class_counts(frame: pd.DataFrame) -> dict[str, int]:
    return {
        CLASS_NAMES[label]: int(frame["label"].eq(label).sum())
        for label in CLASS_NAMES
    }


def _remaining_wire_marker_counts(articles: pd.DataFrame) -> dict[str, Any]:
    result = {}
    for marker, pattern in SOURCE_MENTION_PATTERNS.items():
        has_marker = articles["bert_text"].map(
            lambda text: bool(pattern.search(text))
        )
        result[marker] = {
            CLASS_NAMES[label]: int(
                (has_marker & articles["label"].eq(label)).sum()
            )
            for label in CLASS_NAMES
        }
    return result


def run_preprocessing(
    dataset_dir: Path = PROJECT_ROOT / "dataset",
    output_dir: Path = PROJECT_ROOT / "data" / "processed",
    random_state: int = RANDOM_SEED,
) -> dict[str, Any]:
    dataset_dir = Path(dataset_dir).resolve()
    output_dir = Path(output_dir).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)

    articles, load_stats = _load_raw_articles(dataset_dir)
    exact_unique, exact_stats, exact_audit = _collapse_exact_duplicates(articles)
    near_unique, near_stats, near_audit = _find_near_duplicate_groups(exact_unique)
    splits = split_grouped(near_unique, random_state=random_state)

    output_columns = [
        "record_id",
        "group_id",
        "label",
        "headline",
        "bert_text",
        "publication_date",
    ]
    for name, frame in splits.items():
        frame[output_columns].to_csv(output_dir / f"{name}.csv", index=False)

    pipeline = make_tfidf_pipeline()
    train_matrix = pipeline.fit_transform(splits["train"]["bert_text"])
    validation_matrix = pipeline.transform(splits["validation"]["bert_text"])
    test_matrix = pipeline.transform(splits["test"]["bert_text"])
    save_npz(output_dir / "X_train_tfidf.npz", train_matrix)
    save_npz(output_dir / "X_validation_tfidf.npz", validation_matrix)
    save_npz(output_dir / "X_test_tfidf.npz", test_matrix)
    joblib.dump(pipeline, output_dir / "tfidf_pipeline.joblib")

    audit = exact_audit + near_audit
    audit_columns = [
        "record_id",
        "source_file",
        "label",
        "reason",
        "headline_excerpt",
    ]
    pd.DataFrame(audit, columns=audit_columns).to_csv(
        output_dir / "excluded_records.csv", index=False
    )
    excluded_by_class = {
        name: sum(row["label"] == name for row in audit)
        for name in CLASS_NAMES.values()
    }

    split_stats = {name: _distribution(frame) for name, frame in splits.items()}
    summary = {
        "random_state": random_state,
        "input": load_stats,
        "class_counts_before_deduplication": _class_counts(articles),
        "exact_duplicate_and_conflict_handling": exact_stats,
        "near_duplicate_and_conflict_handling": near_stats,
        "rows_after_deduplication": int(len(near_unique)),
        "class_counts_after_deduplication": _class_counts(near_unique),
        "excluded_rows_by_class": excluded_by_class,
        "remaining_wire_service_marker_counts": _remaining_wire_marker_counts(
            near_unique
        ),
        "split_strategy": (
            "StratifiedGroupKFold: approximately 80% train, 10% validation, "
            "10% test; group IDs are disjoint."
        ),
        "splits": split_stats,
        "split_group_overlap": False,
        "tfidf": {
            "fitted_on": "train split only",
            "validation_and_test": "transform only; never used to fit vocabulary or IDF",
            "ngram_range": [1, 2],
            "stop_words": None,
            "negation_preserved": True,
            "vocabulary_size": int(len(pipeline.named_steps["tfidf"].vocabulary_)),
            "matrix_shapes": {
                "train": list(train_matrix.shape),
                "validation": list(validation_matrix.shape),
                "test": list(test_matrix.shape),
            },
            "scikit_learn_version": sklearn.__version__,
        },
        "leakage_mitigation": {
            "subject_metadata_used_as_feature": False,
            "source_filename_used_as_feature": False,
            "wire_service_names_removed_from_both_text_versions": list(
                SOURCE_MENTION_PATTERNS
            ),
            "near_duplicate_detection": (
                "MinHash over sampled five-word shingles, fixed seed, "
                f"sampled-shingle Jaccard threshold {NEAR_DUPLICATE_THRESHOLD:.2f}"
            ),
            "date_split_used": False,
            "date_split_reason": (
                "Phase 2 showed class-dependent date coverage; stratified grouped "
                "splits preserve both classes while keeping duplicate clusters together."
            ),
        },
        "artifacts": [
            "train.csv",
            "validation.csv",
            "test.csv",
            "excluded_records.csv",
            "tfidf_pipeline.joblib",
            "X_train_tfidf.npz",
            "X_validation_tfidf.npz",
            "X_test_tfidf.npz",
            "preprocessing_summary.json",
        ],
    }
    (output_dir / "preprocessing_summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    print(json.dumps(summary, indent=2))
    print(f"\nProcessed splits and fitted pipeline saved to: {output_dir}")
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Clean FACTORA news data and fit a train-only unigram/bigram TF-IDF pipeline."
    )
    parser.add_argument("--dataset-dir", type=Path, default=PROJECT_ROOT / "dataset")
    parser.add_argument("--output-dir", type=Path, default=PROJECT_ROOT / "data" / "processed")
    parser.add_argument("--random-state", type=int, default=RANDOM_SEED)
    args = parser.parse_args()
    try:
        run_preprocessing(args.dataset_dir, args.output_dir, args.random_state)
    except (FileNotFoundError, ValueError, pd.errors.ParserError) as error:
        print(f"Preprocessing failed: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.path.insert(0, str(PROJECT_ROOT))
    from backend.preprocessing import main as package_main

    raise SystemExit(package_main())

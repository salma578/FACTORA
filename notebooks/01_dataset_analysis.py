"""Explore the Kaggle Fake and Real News CSVs and save reproducible EDA results."""

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import pandas as pd


PROJECT_ROOT = Path(__file__).resolve().parents[1]
EXPECTED_FILES = {"fake": "Fake.csv", "real": "True.csv"}
CLASS_NAMES = {0: "Fake", 1: "Real"}
SOURCE_COLUMNS = ("source", "publisher", "outlet", "source_name", "publisher_name")
WIRE_MARKERS = ("Reuters", "Associated Press", "Agence France-Presse")


def find_csv(dataset_dir: Path, expected_name: str) -> Path:
    if not dataset_dir.is_dir():
        raise FileNotFoundError(
            f"Dataset folder not found: {dataset_dir}\n"
            "Extract Fake.csv and True.csv into the dataset folder, or pass "
            "--dataset-dir with the correct folder."
        )

    matches = [
        path
        for path in dataset_dir.iterdir()
        if path.is_file() and path.name.casefold() == expected_name.casefold()
    ]
    if len(matches) != 1:
        available = ", ".join(
            path.name for path in dataset_dir.iterdir() if path.is_file()
        ) or "(no files)"
        raise FileNotFoundError(
            f"Expected exactly one {expected_name} in {dataset_dir}; "
            f"found {len(matches)}. Files present: {available}"
        )
    return matches[0]


def load_labeled_csv(path: Path, label: int) -> tuple[pd.DataFrame, dict]:
    frame = pd.read_csv(
        path,
        encoding="utf-8-sig",
        encoding_errors="replace",
        low_memory=False,
    )
    original_columns = [str(column) for column in frame.columns]
    normalized_columns = [str(column).strip().lower() for column in frame.columns]
    if len(normalized_columns) != len(set(normalized_columns)):
        raise ValueError(f"{path.name} has duplicate columns after normalization.")
    frame.columns = normalized_columns

    if "text" not in frame.columns:
        raise ValueError(
            f"{path.name} must contain a 'text' column; found: {original_columns}"
        )
    if "title" not in frame.columns:
        frame["title"] = ""

    missing = {}
    for column in frame.columns:
        values = frame[column]
        blank_values = values.astype("string").str.strip().eq("").fillna(False)
        count = int((values.isna() | blank_values).sum())
        missing[column] = {
            "count": count,
            "percent": round(float(count / len(frame) * 100), 4) if len(frame) else 0,
        }
    frame["label"] = label
    frame["dataset_file"] = path.name
    metadata = {
        "filename": path.name,
        "rows": int(len(frame)),
        "columns": original_columns,
        "missing_values": missing,
    }
    return frame, metadata


def normalize_text(series: pd.Series) -> pd.Series:
    return (
        series.fillna("")
        .astype(str)
        .str.replace(r"\s+", " ", regex=True)
        .str.strip()
        .str.casefold()
    )


def duplicate_summary(frame: pd.DataFrame, key_column: str) -> dict:
    eligible = frame.loc[frame[key_column].ne(""), [key_column, "label"]]
    groups = eligible.groupby(key_column, sort=False)["label"].agg(["size", "nunique"])
    duplicate_groups = groups.loc[groups["size"].gt(1)]
    conflicting_groups = duplicate_groups.loc[duplicate_groups["nunique"].gt(1)]
    return {
        "duplicate_groups": int(len(duplicate_groups)),
        "duplicate_rows_beyond_first": int((duplicate_groups["size"] - 1).sum()),
        "conflicting_label_groups": int(len(conflicting_groups)),
        "rows_in_conflicting_groups": int(conflicting_groups["size"].sum()),
    }


def metadata_profile(frame: pd.DataFrame, column: str, output_dir: Path) -> dict:
    values = frame[column].fillna("").astype(str).str.strip()
    valid = frame.loc[values.ne(""), ["label"]].copy()
    valid[column] = values.loc[values.ne("")]
    table = (
        valid.groupby([column, "label"])
        .size()
        .unstack(fill_value=0)
        .reindex(columns=[0, 1], fill_value=0)
    )
    table.columns = ["fake_count", "real_count"]
    table["total"] = table["fake_count"] + table["real_count"]
    table["dominant_class_share"] = (
        table[["fake_count", "real_count"]].max(axis=1) / table["total"]
    )
    table.sort_values("total", ascending=False).to_csv(
        output_dir / f"{column}_distribution.csv", index_label=column
    )
    strongly_associated = [
        {
            "value": str(value),
            "total": int(row["total"]),
            "fake_count": int(row["fake_count"]),
            "real_count": int(row["real_count"]),
            "dominant_class_share": round(float(row["dominant_class_share"]), 4),
        }
        for value, row in table.loc[table["dominant_class_share"].ge(0.95)].iterrows()
    ]
    return {
        "column": column,
        "unique_nonempty_values": int(len(table)),
        "strongly_class_associated_values_at_95_percent": strongly_associated,
        "top_values": [
            {
                "value": str(value),
                "fake_count": int(row["fake_count"]),
                "real_count": int(row["real_count"]),
                "total": int(row["total"]),
                "dominant_class_share": round(float(row["dominant_class_share"]), 4),
            }
            for value, row in table.head(20).iterrows()
        ],
    }


def date_summary(frame: pd.DataFrame, output_dir: Path) -> dict:
    if "date" not in frame.columns:
        return {"available": False, "reason": "No date column is present."}

    dates = pd.to_datetime(frame["date"], format="mixed", errors="coerce", utc=True)
    valid_dates = dates.notna()
    if not valid_dates.any():
        return {
            "available": True,
            "parsed_count": 0,
            "unparsed_count": int(dates.isna().sum()),
            "reason": "A date column exists, but no values could be parsed.",
        }

    dated = pd.DataFrame({"date": dates[valid_dates], "label": frame.loc[valid_dates, "label"]})
    dated["year"] = dated["date"].dt.year
    by_year = (
        dated.groupby(["year", "label"])
        .size()
        .unstack(fill_value=0)
        .reindex(columns=[0, 1], fill_value=0)
    )
    by_year.columns = ["fake_count", "real_count"]
    by_year.to_csv(output_dir / "publication_year_distribution.csv", index_label="year")

    by_class = {}
    for label, name in CLASS_NAMES.items():
        class_dates = dates[frame["label"].eq(label) & valid_dates]
        if not class_dates.empty:
            by_class[name.lower()] = {
                "parsed_count": int(len(class_dates)),
                "earliest": class_dates.min().isoformat(),
                "latest": class_dates.max().isoformat(),
            }
    return {
        "available": True,
        "parsed_count": int(valid_dates.sum()),
        "unparsed_count": int(dates.isna().sum()),
        "earliest": dates.min().isoformat(),
        "latest": dates.max().isoformat(),
        "by_class": by_class,
        "year_distribution_file": "publication_year_distribution.csv",
    }


def save_charts(frame: pd.DataFrame, output_dir: Path) -> None:
    counts = frame["label"].map(CLASS_NAMES).value_counts().reindex(["Fake", "Real"], fill_value=0)
    fig, axis = plt.subplots(figsize=(7, 5))
    bars = axis.bar(counts.index, counts.values, color=["#173a5e", "#20a39e"])
    axis.set(title="Dataset class distribution", ylabel="Number of articles")
    axis.bar_label(bars, fmt="%.0f")
    fig.tight_layout()
    fig.savefig(output_dir / "class_distribution.png", dpi=160)
    plt.close(fig)

    fig, axis = plt.subplots(figsize=(8, 5))
    for label, color in ((0, "#173a5e"), (1, "#20a39e")):
        lengths = frame.loc[frame["label"].eq(label), "word_count"]
        axis.hist(lengths, bins=60, alpha=0.55, color=color, label=CLASS_NAMES[label])
    axis.set(
        title="Article body length by class",
        xlabel="Words per article",
        ylabel="Number of articles",
    )
    axis.legend()
    fig.tight_layout()
    fig.savefig(output_dir / "text_length_distribution.png", dpi=160)
    plt.close(fig)


def run_analysis(dataset_dir: Path, output_dir: Path) -> dict:
    output_dir.mkdir(parents=True, exist_ok=True)
    loaded = {}
    input_metadata = {}
    for class_name, filename in EXPECTED_FILES.items():
        path = find_csv(dataset_dir, filename)
        label = 0 if class_name == "fake" else 1
        frame, metadata = load_labeled_csv(path, label)
        loaded[class_name] = frame
        input_metadata[class_name] = metadata
        print(f"{path.name}: {metadata['rows']:,} rows; columns={metadata['columns']}")

    combined = pd.concat([loaded["fake"], loaded["real"]], ignore_index=True, sort=False)
    combined["title"] = combined["title"].fillna("").astype(str)
    combined["text"] = combined["text"].fillna("").astype(str)
    combined["word_count"] = combined["text"].str.split().str.len()
    combined["character_count"] = combined["text"].str.len()
    combined["normalized_title"] = normalize_text(combined["title"])
    combined["normalized_text"] = normalize_text(combined["text"])
    combined["article_key"] = (
        combined["normalized_title"] + "\n" + combined["normalized_text"]
    )
    combined.loc[
        combined["normalized_title"].eq("") & combined["normalized_text"].eq(""),
        "article_key",
    ] = ""

    class_counts = combined["label"].value_counts().reindex([0, 1], fill_value=0)
    class_distribution = {
        CLASS_NAMES[label].lower(): int(class_counts[label]) for label in CLASS_NAMES
    }
    class_distribution_percent = {
        CLASS_NAMES[label].lower(): round(float(class_counts[label] / len(combined) * 100), 2)
        if len(combined)
        else 0
        for label in CLASS_NAMES
    }
    missing_rows = []
    for class_name, metadata in input_metadata.items():
        for column, result in metadata["missing_values"].items():
            missing_rows.append(
                {
                    "dataset": metadata["filename"],
                    "column": column,
                    "missing_count": result["count"],
                    "missing_percent": result["percent"],
                }
            )
    pd.DataFrame(
        missing_rows,
        columns=["dataset", "column", "missing_count", "missing_percent"],
    ).to_csv(output_dir / "missing_values.csv", index=False)

    length_summary = {}
    for label, name in CLASS_NAMES.items():
        lengths = combined.loc[combined["label"].eq(label), "word_count"]
        length_summary[name.lower()] = {
            "count": int(len(lengths)),
            "mean_words": round(float(lengths.mean()), 2),
            "median_words": round(float(lengths.median()), 2),
            "p95_words": round(float(lengths.quantile(0.95)), 2),
            "empty_articles": int(lengths.eq(0).sum()),
        }

    duplicate_analysis = {
        "exact_normalized_title_and_text": duplicate_summary(combined, "article_key"),
        "exact_normalized_text": duplicate_summary(combined, "normalized_text"),
        "exact_normalized_title": duplicate_summary(combined, "normalized_title"),
    }
    duplicated_mask = combined["article_key"].ne("") & combined["article_key"].duplicated(
        keep=False
    )
    duplicate_records = combined.loc[
        duplicated_mask,
        ["article_key", "title", "text", "dataset_file", "label", "word_count"],
    ].copy()
    duplicate_records["duplicate_group_id"] = duplicate_records["article_key"].map(
        lambda value: hashlib.sha256(value.encode("utf-8")).hexdigest()
    )
    duplicate_records["conflicting_labels"] = duplicate_records["article_key"].map(
        combined.groupby("article_key")["label"].nunique().gt(1)
    )
    duplicate_records["label"] = duplicate_records["label"].map(CLASS_NAMES)
    duplicate_records["text_excerpt"] = duplicate_records["text"].str.slice(0, 300)
    duplicate_records[
        [
            "duplicate_group_id",
            "title",
            "text_excerpt",
            "dataset_file",
            "label",
            "word_count",
            "conflicting_labels",
        ]
    ].to_csv(output_dir / "duplicate_articles.csv", index=False)
    category_column = next(
        (column for column in ("subject", "category") if column in combined.columns),
        None,
    )
    source_column = next(
        (column for column in SOURCE_COLUMNS if column in combined.columns),
        None,
    )
    metadata_analysis = {
        "category": metadata_profile(combined, category_column, output_dir)
        if category_column
        else {"available": False, "reason": "No subject/category column is present."},
        "source": metadata_profile(combined, source_column, output_dir)
        if source_column
        else {"available": False, "reason": "No publisher/source column is present."},
    }

    wire_markers = {}
    for marker in WIRE_MARKERS:
        has_marker = combined["text"].str.contains(
            re.escape(marker), case=False, regex=True, na=False
        )
        wire_markers[marker] = {
            CLASS_NAMES[label].lower(): {
                "articles_with_marker": int(
                    (has_marker & combined["label"].eq(label)).sum()
                ),
                "class_article_count": int(class_counts[label]),
                "percent_of_class": round(
                    float(
                        (has_marker & combined["label"].eq(label)).sum()
                        / class_counts[label]
                        * 100
                    ),
                    4,
                )
                if class_counts[label]
                else 0,
            }
            for label in CLASS_NAMES
        }

    samples = combined.groupby("label", sort=True).head(3).copy()
    sample_columns = [
        column for column in ("title", "text", "subject", "category", "date") if column in samples
    ]
    sample_output = samples[sample_columns + ["label"]].copy()
    sample_output["label"] = sample_output["label"].map(CLASS_NAMES)
    sample_output["text"] = sample_output["text"].str.slice(0, 500)
    sample_output.to_csv(output_dir / "sample_articles.csv", index=False)
    samples_for_json = [
        {
            "label": CLASS_NAMES[int(row["label"])],
            "title": str(row["title"])[:300],
            "text_excerpt": str(row["text"])[:500],
        }
        for _, row in samples.iterrows()
    ]

    save_charts(combined, output_dir)
    date_stats = date_summary(combined, output_dir)
    findings = [
        "The dataset labels are inherited from the source files (Fake.csv=0, True.csv=1); "
        "they are dataset labels, not independent fact-checks.",
        "Check the saved category/source distributions for class-specific metadata. "
        "Values associated with only one label can become shortcuts if included in a model.",
        "Exact duplicates that occur across labels are reported as conflicting-label groups. "
        "Keep duplicates grouped when splitting data in later phases to reduce leakage.",
    ]
    for key, description in (
        ("exact_normalized_title_and_text", "identical normalized title and body"),
        ("exact_normalized_text", "identical normalized body"),
    ):
        duplicate_count = duplicate_analysis[key]["duplicate_rows_beyond_first"]
        if duplicate_count:
            findings.append(
                f"The dataset contains {duplicate_count:,} repeated rows beyond the first "
                f"for {description}; keep duplicate groups together during train/test splits."
            )
    if not metadata_analysis["source"]["available"]:
        findings.append(
            "The files contain no recognized publisher/source column, so source-specific "
            "comparisons cannot be established from metadata alone."
        )
    if date_stats.get("available") and date_stats.get("by_class"):
        findings.append(
            "Compare the per-class publication date ranges and yearly counts; differing "
            "time periods can act as a dataset shortcut."
        )
    if metadata_analysis["category"].get(
        "strongly_class_associated_values_at_95_percent"
    ):
        findings.append(
            "At least one category is at least 95% associated with a class in these data. "
            "This is a potential topic/label shortcut, not proof of leakage."
        )
    for marker, prevalence in wire_markers.items():
        fake_percent = prevalence["fake"]["percent_of_class"]
        real_percent = prevalence["real"]["percent_of_class"]
        if abs(fake_percent - real_percent) >= 20:
            findings.append(
                f"The text marker '{marker}' appears in {fake_percent:.2f}% of fake-labeled "
                f"articles and {real_percent:.2f}% of real-labeled articles. This may encode "
                "publisher/provenance differences and should not be mistaken for factual evidence."
            )

    output_files = [
        "analysis_summary.json",
        "missing_values.csv",
        "duplicate_articles.csv",
        "sample_articles.csv",
        "class_distribution.png",
        "text_length_distribution.png",
    ]
    if category_column:
        output_files.append(f"{category_column}_distribution.csv")
    if source_column:
        output_files.append(f"{source_column}_distribution.csv")
    if date_stats.get("year_distribution_file"):
        output_files.append(date_stats["year_distribution_file"])

    summary = {
        "dataset_files": input_metadata,
        "total_articles": int(len(combined)),
        "class_distribution": class_distribution,
        "class_distribution_percent": class_distribution_percent,
        "missing_values_file": "missing_values.csv",
        "duplicate_analysis": duplicate_analysis,
        "text_length_words": length_summary,
        "category_analysis": metadata_analysis["category"],
        "source_analysis": metadata_analysis["source"],
        "publication_dates": date_stats,
        "wire_service_marker_prevalence": wire_markers,
        "samples": samples_for_json,
        "findings_and_limitations": findings,
        "outputs": output_files,
    }
    (output_dir / "analysis_summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False, default=str),
        encoding="utf-8",
    )

    print(f"\nTotal articles: {len(combined):,}")
    print(
        f"Fake (label 0): {class_distribution['fake']:,} | "
        f"Real (label 1): {class_distribution['real']:,}"
    )
    if missing_rows:
        print("\nMissing or blank values by file:")
        print(pd.DataFrame(missing_rows).to_string(index=False))
    else:
        print("\nMissing or blank values: none found.")
    print("\nWord counts:")
    print(pd.DataFrame(length_summary).T.to_string())
    print("\nExact duplicate and conflicting-label analysis:")
    print(json.dumps(duplicate_analysis, indent=2))
    for column in (category_column, source_column):
        if column:
            print(f"\n{column.title()} distribution (top 20):")
            print(
                pd.read_csv(output_dir / f"{column}_distribution.csv")
                .head(20)
                .to_string(index=False)
            )
    print("\nPublication date summary:")
    print(json.dumps(date_stats, indent=2))
    print("\nSample headlines and article excerpts:")
    print(sample_output.to_string(index=False))
    print(f"\nSaved analysis results to: {output_dir}")
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Analyze Kaggle Fake.csv and True.csv without altering the source files."
    )
    parser.add_argument(
        "--dataset-dir",
        type=Path,
        default=PROJECT_ROOT / "dataset",
        help="Folder directly containing Fake.csv and True.csv.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=PROJECT_ROOT / "reports" / "dataset_analysis",
        help="Folder for JSON, CSV, and PNG analysis outputs.",
    )
    args = parser.parse_args()
    try:
        run_analysis(args.dataset_dir.resolve(), args.output_dir.resolve())
    except (FileNotFoundError, ValueError, pd.errors.ParserError) as error:
        print(f"Dataset analysis failed: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

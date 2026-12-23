"""Convert feature contributions into safe character offsets."""

import re
from typing import Any


def _word_occurrences(text: str, feature: str) -> list[tuple[int, int]]:
    escaped = re.escape(feature)
    pattern = re.compile(rf"(?<![\w]){escaped}(?![\w])", re.IGNORECASE)
    return [(match.start(), match.end()) for match in pattern.finditer(text)]


def build_highlight_spans(
    text: str,
    features: list[dict[str, Any]],
    max_spans: int = 100,
) -> list[dict[str, Any]]:
    spans = []
    for feature in features:
        if "start" in feature and "end" in feature:
            occurrences = [(int(feature["start"]), int(feature["end"]))]
        else:
            occurrences = _word_occurrences(text, str(feature.get("feature", "")))
        for start, end in occurrences:
            spans.append(
                {
                    "start": start,
                    "end": end,
                    "text": text[start:end],
                    "feature": feature.get("feature"),
                    "contribution": float(feature.get("contribution", 0)),
                    "direction": feature.get("direction"),
                    "target_class": feature.get("target_class"),
                }
            )
    spans.sort(key=lambda item: (item["start"], item["end"]))
    result = []
    for span in spans:
        if any(
            span["start"] < existing["end"]
            and span["end"] > existing["start"]
            and abs(span["contribution"]) <= abs(existing["contribution"])
            for existing in result
        ):
            continue
        result.append(span)
        if len(result) >= max_spans:
            break
    return result


def linguistic_analysis(headline: str, article: str) -> dict[str, Any]:
    text = " ".join((headline, article)).strip()
    words = re.findall(r"\b[\w'-]+\b", text)
    sentences = [
        item
        for item in re.split(r"[.!?]+", text)
        if item.strip()
    ]
    word_counts = {}
    for word in words:
        normalized = word.lower()
        word_counts[normalized] = word_counts.get(normalized, 0) + 1
    repeated = sorted(
        (
            {"word": word, "count": count}
            for word, count in word_counts.items()
            if count > 1
        ),
        key=lambda item: item["count"],
        reverse=True,
    )
    return {
        "word_count": len(words),
        "sentence_count": len(sentences),
        "average_sentence_length": (
            round(len(words) / len(sentences), 2) if sentences else 0.0
        ),
        "uppercase_word_count": sum(
            1 for word in words if word.isupper()
        ),
        "exclamation_mark_count": text.count("!"),
        "question_mark_count": text.count("?"),
        "repeated_words": repeated[:20],
        "headline_length": len(headline),
        "article_length": len(article),
        "combined_text_length": len(text),
    }

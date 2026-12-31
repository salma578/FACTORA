"""Heuristic search query generation for News API."""

import re
from typing import Iterable

STOP_WORDS = {
    "said",
    "says",
    "according",
    "report",
    "reports",
    "news",
    "article",
    "new",
    "city",
    "people",
}
IMPORTANT_PATTERN = re.compile(
    r"\b(?:[A-Z][A-Za-z]+(?:\s+[A-Z][A-Za-z]+){0,3}|"
    r"\d{1,4}(?:[-/]\d{1,2}){0,2}|"
    r"(?:no|not|never|denies|denied|refutes|refuted|rejects|rejected))\b"
)
WORD_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9'-]*")


def _normalize(value: str) -> str:
    return re.sub(r"\s+", " ", value.lower()).strip()


def _unique(values: Iterable[str]) -> list[str]:
    result = []
    seen = set()
    for value in values:
        normalized = _normalize(value)
        if normalized and normalized not in seen:
            seen.add(normalized)
            result.append(value.strip())
    return result


def extract_keywords(headline: str, article: str, limit: int = 12) -> list[str]:
    text = " ".join((headline, article)).strip()
    if not text:
        return []
    try:
        from sklearn.feature_extraction.text import TfidfVectorizer

        vectorizer = TfidfVectorizer(
            stop_words="english",
            ngram_range=(1, 2),
            max_features=40,
            token_pattern=r"(?u)\b[\w'-]+\b",
        )
        matrix = vectorizer.fit_transform([text])
        feature_names = vectorizer.get_feature_names_out()
        scores = matrix.toarray()[0]
        ranked = sorted(
            zip(feature_names, scores),
            key=lambda item: item[1],
            reverse=True,
        )
        keywords = [
            term
            for term, score in ranked
            if score > 0 and term.lower() not in STOP_WORDS
        ]
    except ValueError:
        keywords = []
    important = IMPORTANT_PATTERN.findall(text)
    return _unique([*important, *keywords])[:limit]


def build_search_queries(
    headline: str,
    article: str = "",
    max_queries: int = 3,
    max_query_length: int = 500,
) -> list[str]:
    headline = re.sub(r"\s+", " ", headline).strip()
    article = re.sub(r"\s+", " ", article).strip()
    if not headline and not article:
        return []

    keywords = extract_keywords(headline, article)
    headline_words = WORD_PATTERN.findall(headline)
    important = IMPORTANT_PATTERN.findall(headline)
    candidates = []
    if headline:
        candidates.append(" ".join(headline_words[:14]))
    if important:
        candidates.append(" ".join(important[:8]))
    if keywords:
        candidates.append(" ".join(keywords[:8]))
    if headline and keywords:
        candidates.append(
            " ".join(
                _unique([*important, *headline_words[:6], *keywords[:5]])[:10]
            )
        )

    queries = []
    for candidate in _unique(candidates):
        query = re.sub(r"\s+", " ", candidate).strip()
        if query:
            queries.append(query[:max_query_length])
        if len(queries) >= max_queries:
            break
    return queries

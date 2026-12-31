"""Heuristic relevance scoring for retrieved news articles."""

import re
from typing import Any

TOKEN_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9'-]*")
ENTITY_PATTERN = re.compile(
    r"\b(?:[A-Z][A-Za-z]+(?:\s+[A-Z][A-Za-z]+){0,3})\b"
)
DATE_PATTERN = re.compile(
    r"\b(?:\d{4}|\d{1,2}[/-]\d{1,2}(?:[/-]\d{2,4})?)\b"
)


def _tokens(text: str) -> set[str]:
    return {
        token.lower()
        for token in TOKEN_PATTERN.findall(text)
        if len(token) > 2
    }


def _article_text(article: dict[str, Any]) -> str:
    return " ".join(
        str(article.get(field) or "")
        for field in ("title", "description", "content")
    )


def calculate_similarity(
    headline: str,
    article: str | dict[str, Any],
) -> dict[str, float]:
    claim = " ".join((headline, article if isinstance(article, str) else "")).strip()
    article_text = article if isinstance(article, str) else _article_text(article)
    if not claim or not article_text:
        return {
            "relevance_score": 0.0,
            "topic_similarity": 0.0,
            "keyword_overlap": 0.0,
            "entity_match": 0.0,
            "date_location_match": 0.0,
        }

    try:
        from sklearn.feature_extraction.text import TfidfVectorizer
        from sklearn.metrics.pairwise import cosine_similarity

        vectorizer = TfidfVectorizer(
            stop_words="english",
            ngram_range=(1, 2),
            token_pattern=r"(?u)\b[\w'-]+\b",
        )
        matrix = vectorizer.fit_transform([claim, article_text])
        topic_similarity = float(cosine_similarity(matrix[0], matrix[1])[0][0])
    except ValueError:
        topic_similarity = 0.0

    claim_tokens = _tokens(claim)
    article_tokens = _tokens(article_text)
    keyword_overlap = (
        len(claim_tokens & article_tokens) / max(1, len(claim_tokens))
    )
    claim_entities = {
        item.lower() for item in ENTITY_PATTERN.findall(claim)
    }
    article_entities = {
        item.lower() for item in ENTITY_PATTERN.findall(article_text)
    }
    entity_match = (
        len(claim_entities & article_entities) / max(1, len(claim_entities))
    )
    claim_dates = set(DATE_PATTERN.findall(claim))
    article_dates = set(DATE_PATTERN.findall(article_text))
    date_location_match = (
        1.0
        if claim_dates and claim_dates & article_dates
        else 0.0
    )
    relevance = (
        0.55 * topic_similarity
        + 0.25 * keyword_overlap
        + 0.20 * entity_match
    )
    return {
        "relevance_score": round(min(1.0, max(0.0, relevance)), 6),
        "topic_similarity": round(topic_similarity, 6),
        "keyword_overlap": round(keyword_overlap, 6),
        "entity_match": round(entity_match, 6),
        "date_location_match": round(date_location_match, 6),
    }


def rank_articles(
    headline: str,
    article: str,
    articles: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    claim = " ".join((headline, article)).strip()
    ranked = []
    for item in articles:
        result = dict(item)
        result["similarity"] = calculate_similarity(claim, item)
        result["relevance_score"] = result["similarity"]["relevance_score"]
        ranked.append(result)
    return sorted(
        ranked,
        key=lambda item: item["relevance_score"],
        reverse=True,
    )

"""Cautious evidence classification from retrieved article text."""

import re
from typing import Any


OPPOSITE_TERMS = (
    ("approved", "rejected"),
    ("confirmed", "denied"),
    ("supported", "refuted"),
    ("increased", "decreased"),
    ("won", "lost"),
    ("found", "missing"),
    ("true", "false"),
)
NEGATION_TERMS = {"no", "not", "never", "denied", "denies", "refuted", "refutes"}


def _terms(text: str) -> set[str]:
    return {
        term.lower()
        for term in re.findall(r"[A-Za-z]+", text)
        if len(term) > 2
    }


def contradiction_score(claim: str, article_text: str) -> float:
    claim_terms = _terms(claim)
    article_terms = _terms(article_text)
    score = 0.0
    for first, second in OPPOSITE_TERMS:
        if (first in claim_terms and second in article_terms) or (
            second in claim_terms and first in article_terms
        ):
            score += 0.35
    if (claim_terms & NEGATION_TERMS) != (article_terms & NEGATION_TERMS):
        score += 0.15
    return min(1.0, score)


def assess_article(
    claim: str,
    article: dict[str, Any],
    relevance_score: float,
    support_threshold: float = 0.35,
    related_threshold: float = 0.12,
    contradiction_threshold: float = 0.30,
) -> dict[str, Any]:
    article_text = " ".join(
        str(article.get(field) or "")
        for field in ("title", "description", "content")
    )
    contradiction = contradiction_score(claim, article_text)
    if relevance_score < related_threshold:
        classification = "insufficient_information"
    elif contradiction >= contradiction_threshold and relevance_score >= support_threshold:
        classification = "potentially_conflicting_evidence"
    elif relevance_score >= support_threshold:
        classification = "potentially_supporting_evidence"
    else:
        classification = "related_coverage_only"
    result = dict(article)
    result["evidence_classification"] = classification
    result["contradiction_score"] = round(contradiction, 6)
    result["available_text_quality"] = (
        "title_description_and_excerpt"
        if article.get("content")
        else "title_and_description"
        if article.get("description")
        else "title_only"
    )
    return result


def summarize_evidence(articles: list[dict[str, Any]]) -> dict[str, Any]:
    counts = {
        "potentially_supporting": 0,
        "potentially_conflicting": 0,
        "related_coverage_only": 0,
        "insufficient_information": 0,
    }
    for item in articles:
        classification = item.get("evidence_classification")
        if classification == "potentially_supporting_evidence":
            counts["potentially_supporting"] += 1
        elif classification == "potentially_conflicting_evidence":
            counts["potentially_conflicting"] += 1
        elif classification == "related_coverage_only":
            counts["related_coverage_only"] += 1
        else:
            counts["insufficient_information"] += 1

    if counts["potentially_supporting"] and counts["potentially_conflicting"]:
        status = "conflicting_evidence"
    elif counts["potentially_conflicting"]:
        status = "potentially_contradicted"
    elif counts["potentially_supporting"]:
        status = "potentially_supported"
    elif counts["related_coverage_only"]:
        status = "related_coverage_only"
    else:
        status = "insufficient_evidence"
    return {"status": status, "counts": counts}

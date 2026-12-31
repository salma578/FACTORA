"""Combine AI predictions with retrieved news evidence."""

from datetime import datetime, timedelta, timezone
from pathlib import Path
from time import perf_counter
from typing import Any
from uuid import uuid4

from backend.errors import APIError
from backend.services.article_similarity import rank_articles
from backend.services.evidence_service import assess_article, summarize_evidence
from backend.services.news_service import NewsService
from backend.services.prediction_service import predict_one
from backend.services.query_builder import build_search_queries


def _summary(
    status: str,
    ai_prediction: str,
    source_count: int,
    temporarily_unavailable: bool = False,
) -> str:
    if status == "retrieval_disabled":
        summary = (
            "The AI classification was completed, but related-news retrieval "
            "was disabled for this request."
        )
    elif status == "verification_unavailable":
        if temporarily_unavailable:
            summary = (
                "The AI classification is available, but live supporting news "
                "is temporarily unavailable. No news articles were returned; "
                "please try again later."
            )
        else:
            summary = (
                "The AI classification was completed, but external news evidence "
                "could not be retrieved. Real-time verification is unavailable."
            )
    elif status == "potentially_supported":
        summary = (
            "The submitted claim has potentially supporting coverage from "
            f"{source_count} distinct source(s). The AI classification and "
            "retrieved evidence should be considered together; further "
            "independent verification may still be necessary."
        )
    elif status == "potentially_contradicted":
        summary = (
            "Retrieved sources contain potentially conflicting information "
            "about the submitted claim. Further verification is recommended."
        )
    elif status == "conflicting_evidence":
        summary = (
            "Retrieved sources contain both potentially supporting and "
            "potentially conflicting coverage. Further verification is recommended."
        )
    elif status == "related_coverage_only":
        summary = (
            "Retrieved sources discuss related coverage, but the available "
            "text does not provide enough basis for a supporting or conflicting assessment."
        )
    else:
        summary = (
            "The system could not find enough relevant news coverage to assess "
            "the claim. This does not establish that the news is false."
        )
    return (
        f"{summary} Related article coverage is context, not proof that the "
        "claim is true or false."
    )


def _ai_evidence_disagreement(
    ai_prediction: str,
    evidence_status: str,
) -> bool:
    return (
        ai_prediction == "potentially_fake"
        and evidence_status == "potentially_supported"
    ) or (
        ai_prediction == "potentially_real"
        and evidence_status == "potentially_contradicted"
    )


def verify_news(
    headline: str,
    article: str,
    model: str,
    language: str,
    max_results: int,
    news_service: NewsService,
    ml_dir: Path,
    dl_dir: Path,
    support_threshold: float = 0.35,
    related_threshold: float = 0.12,
    retrieve_news: bool = True,
) -> dict[str, Any]:
    started = perf_counter()
    ai_result = predict_one(
        headline,
        article,
        model,
        ml_dir,
        dl_dir,
    )
    news_provider = getattr(news_service, "provider", "newsapi")
    claim = " ".join((headline, article)).strip()
    queries = build_search_queries(headline, article, max_queries=3)
    if not queries:
        queries = [headline.strip()]

    from_date = (
        datetime.now(timezone.utc) - timedelta(days=news_service.lookback_days)
    ).date().isoformat()
    retrieved_articles = []
    search_error: APIError | None = None
    used_queries = []
    temporary_news_error_codes = {
        "gdelt_cooldown",
        "gdelt_connection_error",
        "gdelt_rate_limited",
        "gdelt_service_unavailable",
        "gdelt_timeout",
        "gdelt_upstream_error",
        "news_api_connection_error",
        "news_api_rate_limited",
        "news_api_service_unavailable",
        "news_api_timeout",
    }
    for query in queries[:2] if retrieve_news else []:
        used_queries.append(query)
        try:
            response = news_service.search(
                query=query,
                language=language,
                max_results=max_results,
                from_date=from_date,
            )
        except APIError as error:
            search_error = error
            break
        retrieved_articles.extend(response["articles"])
        ranked = rank_articles(headline, article, retrieved_articles)
        relevant = [
            item
            for item in ranked
            if item["relevance_score"] >= related_threshold
        ]
        if len(relevant) >= 2:
            break

    if not retrieve_news:
        evidence_status = "retrieval_disabled"
        evidence_counts = {
            "potentially_supporting": 0,
            "potentially_conflicting": 0,
            "related_coverage_only": 0,
            "insufficient_information": 0,
        }
        assessed = []
        news_api_status = {
            **news_service.status(),
            "retrieval_requested": False,
        }
    elif search_error is not None:
        evidence_status = "verification_unavailable"
        evidence_counts = {
            "potentially_supporting": 0,
            "potentially_conflicting": 0,
            "related_coverage_only": 0,
            "insufficient_information": 0,
        }
        assessed = []
        news_api_status = news_service.status()
        news_api_status["error"] = {
            "code": search_error.code,
            "message": search_error.message,
        }
        if search_error.code in temporary_news_error_codes:
            news_api_status["availability_status"] = "temporarily_unavailable"
            news_api_status["service_available"] = False
    else:
        unique = {}
        for item in retrieved_articles:
            unique[item["url"]] = item
        ranked = rank_articles(headline, article, list(unique.values()))
        assessed = [
            assess_article(
                claim,
                item,
                item["relevance_score"],
                support_threshold=support_threshold,
                related_threshold=related_threshold,
            )
            for item in ranked
        ]
        evidence_summary = summarize_evidence(assessed)
        evidence_status = evidence_summary["status"]
        evidence_counts = evidence_summary["counts"]
        news_api_status = news_service.status()

    relevant_articles = [
        item
        for item in assessed
        if item["relevance_score"] >= related_threshold
    ]
    distinct_sources = {
        item.get("source_id") or item.get("source_name")
        for item in relevant_articles
        if item.get("source_id") or item.get("source_name")
    }
    disagreement = _ai_evidence_disagreement(
        ai_result["prediction"],
        evidence_status,
    )
    summary = _summary(
        evidence_status,
        ai_result["prediction"],
        len(distinct_sources),
        temporarily_unavailable=bool(
            search_error and search_error.code in temporary_news_error_codes
        ),
    )
    if disagreement:
        summary += (
            " The AI classification and the retrieved evidence appear to "
            "disagree; these outputs are separate and should not be averaged."
        )
    system_limitations = [
        "Article relevance and evidence categories are heuristic.",
        "Related news coverage is context, not proof that a claim is true.",
        "AI confidence is not factual certainty.",
        "Evidence does not prove factual accuracy.",
        (
            "GDELT returns article metadata and publisher links, not full "
            "article text."
            if news_provider == "gdelt"
            else "NewsAPI may provide descriptions or truncated excerpts only."
        ),
    ]
    if news_provider == "gdelt":
        system_limitations.append(
            "News metadata provided by GDELT Project: https://www.gdeltproject.org/"
        )

    return {
        "verification_id": str(uuid4()),
        "ai_prediction": ai_result["prediction"],
        "label": ai_result.get("label"),
        "actual_model": ai_result["actual_model"],
        "requested_model": ai_result.get("requested_model"),
        "ai_confidence": ai_result["confidence"],
        "fake_news_probability": ai_result["fake_news_probability"],
        "real_news_probability": ai_result["real_news_probability"],
        "generated_search_queries": used_queries,
        "evidence_status": evidence_status,
        "verification_summary": summary,
        "number_of_relevant_articles": len(relevant_articles),
        "number_of_distinct_sources": len(distinct_sources),
        "potentially_supporting_evidence_count": evidence_counts[
            "potentially_supporting"
        ],
        "potentially_conflicting_evidence_count": evidence_counts[
            "potentially_conflicting"
        ],
        "related_coverage_count": evidence_counts["related_coverage_only"],
        "retrieved_articles": assessed,
        "processing_duration_ms": (perf_counter() - started) * 1000,
        "verification_timestamp": datetime.now(timezone.utc).isoformat(),
        "system_limitations": system_limitations,
        "news_api_availability": news_api_status,
        "ai_evidence_disagreement": disagreement,
        "fallback": ai_result["fallback"],
        "fallback_reason": ai_result["fallback_reason"],
        "requested_model": ai_result.get("requested_model"),
    }

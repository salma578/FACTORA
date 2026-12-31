"""Text cleanup shared by inference and dataset preparation."""

import html
import re
import unicodedata
from typing import Any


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
    "Agence France-Presse": re.compile(
        r"\bAgence France-Presse\b",
        re.IGNORECASE,
    ),
    "AP": re.compile(r"\bAP\b"),
}
SOURCE_NAME_PATTERN = (
    r"(?:the\s+)?(?:Reuters|Associated\s+Press|Agence France-Presse|AP)"
)
SOURCE_ATTRIBUTION_PHRASE_RE = re.compile(
    rf"\b(?:according\s+to|source\s*:?)\s*{SOURCE_NAME_PATTERN}"
    rf"(?:\s*(?:,|and|or)\s*{SOURCE_NAME_PATTERN})*\s*[,;:]?",
    re.IGNORECASE,
)


def _surface_text(value: Any) -> str:
    if value is None:
        return ""
    if not isinstance(value, str):
        import pandas as pd

        if pd.isna(value):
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

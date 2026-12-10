"""Deterministic grounding check for question entities.

A question that names an entity absent from every retrieved chunk is asking about something the
corpus does not contain. That is cheap to detect without a judge: proper nouns and numeric tokens
from the question must appear in the retrieved text, its title, section or document id.

Deliberately conservative: sentence-initial words, question words and a small stop list are ignored,
and number comparison strips thousands separators. Synonyms are not attempted, so this can only
abstain, never answer.
"""

from __future__ import annotations

import re

QUESTION_STARTERS = {
    "what", "which", "who", "whom", "whose", "when", "where", "why", "how",
    "does", "do", "did", "is", "are", "was", "were", "can", "could", "should",
    "would", "will", "shall", "may", "must", "if", "under", "according", "explain",
    "list", "compare", "tell", "describe", "state", "give", "per", "in", "on", "at",
    "to", "for", "the", "a", "an", "and", "or", "of", "by", "with", "from", "as",
    "there", "their", "it", "its", "this", "that", "these", "those", "any",
}

TOKEN = re.compile(r"[A-Za-z][A-Za-z0-9&.\-]*|\d[\d,.\-]*")
QUOTED = re.compile(r"\"([^\"]{2,60})\"|'([^']{2,60})'")


def _number_key(token: str) -> str:
    return re.sub(r"[,\s\-.]", "", token)


def candidate_terms(question: str) -> list[str]:
    """Proper nouns, quoted strings and numbers a chunk set must cover."""
    terms: list[str] = []

    for match in QUOTED.finditer(question):
        phrase = (match.group(1) or match.group(2) or "").strip()
        if phrase:
            terms.append(phrase)

    tokens = list(TOKEN.finditer(question))
    for index, match in enumerate(tokens):
        token = match.group(0)
        if any(char.isdigit() for char in token):
            if len(_number_key(token)) >= 2:
                terms.append(token)
            continue
        if index == 0:
            continue
        if not token[0].isupper():
            continue
        if token.lower() in QUESTION_STARTERS:
            continue
        if len(token) < 3:
            continue
        terms.append(token)

    seen: set[str] = set()
    unique: list[str] = []
    for term in terms:
        key = term.lower()
        if key not in seen:
            seen.add(key)
            unique.append(term)
    return unique


def unsupported_terms(question: str, chunks: list[dict]) -> list[str]:
    """Terms from the question that no supplied chunk supports."""
    if not chunks:
        return candidate_terms(question)
    haystack = " ".join(
        " ".join(
            str(chunk.get(field) or "")
            for field in ("text", "title", "section", "doc_id")
        )
        for chunk in chunks
    ).lower()
    numbers = {_number_key(token) for token in TOKEN.findall(haystack) if any(c.isdigit() for c in token)}
    missing: list[str] = []
    for term in candidate_terms(question):
        lowered = term.lower()
        if any(char.isdigit() for char in term):
            if _number_key(term) not in numbers and _number_key(term) not in haystack.replace(",", ""):
                missing.append(term)
            continue
        if lowered not in haystack:
            missing.append(term)
    return missing

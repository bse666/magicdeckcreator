"""Typo-tolerant suggestions for themes, card types and keywords."""

from dataclasses import dataclass
from difflib import SequenceMatcher

from app.themes.catalog import Theme
from app.themes.index import CardIndex
from app.themes.matching import TagKind

MIN_SCORE = 0.6


@dataclass(frozen=True, slots=True)
class Suggestion:
    kind: TagKind
    value: str
    label: str
    matched: str
    card_count: int | None
    score: float


def similarity(query: str, term: str) -> float:
    """Score 0..1 for how well a typed query matches a term (prefixes rank high)."""
    q, t = query.casefold().strip(), term.casefold()
    if not q:
        return 0.0
    if q == t:
        return 1.0
    if t.startswith(q):
        return 0.9 + 0.05 * len(q) / len(t)
    if any(word.startswith(q) for word in t.split()):
        return 0.85
    if q in t:
        return 0.8
    whole = SequenceMatcher(None, q, t).ratio()
    prefix = SequenceMatcher(None, q, t[: len(q)]).ratio() if len(t) > len(q) else 0.0
    return max(whole, prefix * 0.9) * 0.85


def suggest(query: str, themes: list[Theme], index: CardIndex, limit: int) -> list[Suggestion]:
    found: list[Suggestion] = []
    for theme in themes:
        best, matched = max(
            ((similarity(query, term), term) for term in [theme.name, *theme.aliases]),
            key=lambda pair: pair[0],
        )
        if best >= MIN_SCORE:
            # Curated themes win ties against raw types and keywords.
            found.append(Suggestion("theme", theme.id, theme.name, matched, None, best + 0.01))
    sources: list[tuple[TagKind, dict[str, int]]] = [
        ("type", dict(index.subtype_counts)),
        ("keyword", dict(index.keyword_counts)),
    ]
    for kind, counts in sources:
        for term, count in counts.items():
            score = similarity(query, term)
            if score >= MIN_SCORE:
                found.append(Suggestion(kind, term, term, term, count, score))
    found.sort(key=lambda s: (-s.score, -(s.card_count or 0), s.label))
    return found[:limit]

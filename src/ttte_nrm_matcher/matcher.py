from __future__ import annotations

from dataclasses import dataclass
from difflib import SequenceMatcher
import json
from pathlib import Path
import re
from typing import Protocol

from .models import CharacterBasis, MatchResult, RollingStockItem


class CharacterSource(Protocol):
    def fetch_train_characters_with_basis(self) -> list[CharacterBasis]:
        ...


class RollingStockSource(Protocol):
    def fetch_rolling_stock(self) -> list[RollingStockItem]:
        ...


@dataclass(slots=True)
class MatchConfig:
    threshold: float = 65.0


FALLBACK_RAILWAY_EXPANSIONS: dict[str, str] = {
    "LNER": "London and North Eastern Railway",
    "GWR": "Great Western Railway",
    "LMS": "London Midland and Scottish Railway",
    "LBSC": "London Brighton and South Coast Railway",
    "LB&SCR": "London Brighton and South Coast Railway",
    "SR": "Southern Railway",
    "BR": "British Railways",
    "NBR": "North British Railway",
    "CR": "Caledonian Railway",
}

FALLBACK_CLASS_EXEMPLAR_ALIASES: dict[str, tuple[str, ...]] = {
    "A4": (
        "Mallard",
        "Bittern",
        "Sir Nigel Gresley",
        "Dwight D Eisenhower",
        "Union of South Africa",
        "Dominion of Canada",
        "Commonwealth of Australia",
        "Silver Link",
    ),
    "A3": ("Flying Scotsman",),
}

CLASS_TOKEN_PATTERN = re.compile(r"\b(?:class\s+)?([A-Z]?\d{1,3}[A-Z]?)\b", re.IGNORECASE)


def _simple_normalize(value: str) -> str:
    lowered = value.lower().strip()
    filtered = "".join(ch if ch.isalnum() or ch.isspace() else " " for ch in lowered)
    return " ".join(filtered.split())


def _load_matcher_knowledge() -> tuple[dict[str, str], dict[str, tuple[str, ...]]]:
    path = Path(__file__).with_name("matcher_knowledge.json")
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        return FALLBACK_RAILWAY_EXPANSIONS, FALLBACK_CLASS_EXEMPLAR_ALIASES

    railway_expansions_raw = payload.get("railway_expansions")
    aliases_raw = payload.get("class_exemplar_aliases")

    if not isinstance(railway_expansions_raw, dict) or not isinstance(aliases_raw, dict):
        return FALLBACK_RAILWAY_EXPANSIONS, FALLBACK_CLASS_EXEMPLAR_ALIASES

    railway_expansions: dict[str, str] = {}
    for key, value in railway_expansions_raw.items():
        if isinstance(key, str) and isinstance(value, str):
            railway_expansions[key] = value

    class_aliases: dict[str, tuple[str, ...]] = {}
    for key, value in aliases_raw.items():
        if not isinstance(key, str) or not isinstance(value, list):
            continue
        aliases = tuple(item for item in value if isinstance(item, str))
        if aliases:
            class_aliases[key.upper()] = aliases

    if not railway_expansions or not class_aliases:
        return FALLBACK_RAILWAY_EXPANSIONS, FALLBACK_CLASS_EXEMPLAR_ALIASES
    return railway_expansions, class_aliases


RAILWAY_EXPANSIONS, CLASS_EXEMPLAR_ALIASES = _load_matcher_knowledge()
RAILWAY_KEYS: tuple[str, ...] = tuple(
    sorted({_simple_normalize(expanded_name) for expanded_name in RAILWAY_EXPANSIONS.values()})
)


class ThomasNrmMatcher:
    def __init__(
        self,
        character_source: CharacterSource,
        rolling_stock_source: RollingStockSource,
        config: MatchConfig | None = None,
    ) -> None:
        self.character_source = character_source
        self.rolling_stock_source = rolling_stock_source
        self.config = config or MatchConfig()

    def match(self) -> list[MatchResult]:
        characters = self.character_source.fetch_train_characters_with_basis()
        rolling_stock = self.rolling_stock_source.fetch_rolling_stock()
        return self.match_from_data(characters=characters, rolling_stock=rolling_stock)

    def match_from_data(
        self,
        characters: list[CharacterBasis],
        rolling_stock: list[RollingStockItem],
    ) -> list[MatchResult]:
        results: list[MatchResult] = []
        normalized_stock: list[tuple[RollingStockItem, str]] = []

        for item in rolling_stock:
            normalized_title = _normalize(_expand_railway_acronyms(item.title))
            if normalized_title:
                normalized_stock.append((item, normalized_title))

        for character in characters:
            normalized_basis = _normalize(_expand_railway_acronyms(character.basis_model))
            if not normalized_basis:
                continue

            for item, normalized_title in normalized_stock:
                score, reasons = _score_match(
                    basis_raw=character.basis_model,
                    basis_normalized=normalized_basis,
                    title_raw=item.title,
                    title_normalized=normalized_title,
                )

                if score >= self.config.threshold:
                    results.append(
                        MatchResult(
                            character_name=character.character_name,
                            basis_model=character.basis_model,
                            rolling_stock_title=item.title,
                            rolling_stock_id=item.item_id,
                            score=round(score, 2),
                            rolling_stock_url=item.url,
                            match_reasons="; ".join(reasons),
                        )
                    )

        deduped = _dedupe_keep_best(results)
        return sorted(deduped, key=lambda match: match.score, reverse=True)


def _normalize(value: str) -> str:
    lowered = value.lower().strip()
    filtered = "".join(ch if ch.isalnum() or ch.isspace() else " " for ch in lowered)
    return " ".join(filtered.split())


def _expand_railway_acronyms(value: str) -> str:
    expanded = value
    for acronym, full_name in RAILWAY_EXPANSIONS.items():
        expanded = re.sub(rf"\b{re.escape(acronym)}\b", full_name, expanded, flags=re.IGNORECASE)
    return expanded


def _score_match(
    basis_raw: str,
    basis_normalized: str,
    title_raw: str,
    title_normalized: str,
) -> tuple[float, list[str]]:
    reasons: list[str] = []
    fuzzy = _fuzzy_score(basis_normalized, title_normalized)
    score = fuzzy * 0.55
    reasons.append(f"fuzzy={fuzzy:.1f}")

    basis_classes = _extract_class_codes(basis_raw)
    title_classes = _extract_class_codes(title_raw)
    shared_classes = basis_classes & title_classes
    if shared_classes:
        score += 30.0
        reasons.append(f"class_match={','.join(sorted(shared_classes))}")

    alias_hits = _find_alias_hits(basis_classes, title_normalized)
    if alias_hits:
        score += 60.0
        reasons.append(f"alias_match={','.join(alias_hits)}")

    shared_railway = _extract_railway_keys(basis_normalized) & _extract_railway_keys(title_normalized)
    if shared_railway:
        score += 10.0
        reasons.append(f"railway_match={','.join(sorted(shared_railway))}")

    if _contains_score(basis_normalized, title_normalized) == 100.0:
        score += 5.0
        reasons.append("substring_match")

    return min(100.0, score), reasons


def _extract_class_codes(text: str) -> set[str]:
    classes: set[str] = set()
    for raw in CLASS_TOKEN_PATTERN.findall(text):
        token = raw.upper()
        if token.isdigit():
            continue
        if len(token) >= 2 and any(ch.isdigit() for ch in token):
            classes.add(token)
    return classes


def _find_alias_hits(basis_classes: set[str], title_normalized: str) -> list[str]:
    hits: list[str] = []
    for class_code in basis_classes:
        aliases = CLASS_EXEMPLAR_ALIASES.get(class_code, ())
        for alias in aliases:
            if _normalize(alias) in title_normalized:
                hits.append(alias)
    return list(dict.fromkeys(hits))


def _extract_railway_keys(normalized_text: str) -> set[str]:
    keys: set[str] = set()
    for railway in RAILWAY_KEYS:
        if railway in normalized_text:
            keys.add(railway)
    return keys


def _fuzzy_score(left: str, right: str) -> float:
    token_score = _token_set_ratio(left, right)
    overlap_score = _token_overlap_ratio(left, right)
    contains_score = _contains_score(left, right)
    full = SequenceMatcher(None, left, right).ratio() * 100.0
    return max(token_score, overlap_score, contains_score, full)


def _token_set_ratio(left: str, right: str) -> float:
    left_tokens = set(left.split())
    right_tokens = set(right.split())
    if not left_tokens or not right_tokens:
        return 0.0

    intersection = " ".join(sorted(left_tokens & right_tokens))
    left_only = " ".join(sorted(left_tokens - right_tokens))
    right_only = " ".join(sorted(right_tokens - left_tokens))

    combined_left = f"{intersection} {left_only}".strip()
    combined_right = f"{intersection} {right_only}".strip()

    return SequenceMatcher(None, combined_left, combined_right).ratio() * 100.0


def _contains_score(left: str, right: str) -> float:
    if not left or not right:
        return 0.0

    shorter, longer = (left, right) if len(left) <= len(right) else (right, left)
    return 100.0 if shorter in longer else 0.0


def _token_overlap_ratio(left: str, right: str) -> float:
    left_tokens = set(left.split())
    right_tokens = set(right.split())
    if not left_tokens or not right_tokens:
        return 0.0

    overlap = len(left_tokens & right_tokens)
    smaller = min(len(left_tokens), len(right_tokens))
    return (overlap / smaller) * 100.0


def _dedupe_keep_best(matches: list[MatchResult]) -> list[MatchResult]:
    best: dict[tuple[str, str], MatchResult] = {}
    for match in matches:
        key = (match.character_name, match.rolling_stock_id)
        current = best.get(key)
        if current is None or match.score > current.score:
            best[key] = match
    return list(best.values())

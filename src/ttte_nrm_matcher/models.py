from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class CharacterBasis:
    character_name: str
    basis_model: str
    source_page: str


@dataclass(frozen=True, slots=True)
class RollingStockItem:
    item_id: str
    title: str
    museum: str | None = None
    url: str | None = None


@dataclass(frozen=True, slots=True)
class MatchResult:
    character_name: str
    basis_model: str
    rolling_stock_title: str
    rolling_stock_id: str
    score: float
    rolling_stock_url: str | None = None
    match_reasons: str | None = None

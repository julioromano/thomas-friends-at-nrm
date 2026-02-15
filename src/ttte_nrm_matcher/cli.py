from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from typing import Any

from .fandom_api import FandomApiClient
from .matcher import MatchConfig, ThomasNrmMatcher
from .models import CharacterBasis, MatchResult, RollingStockItem
from .nrm_api import NrmApiClient


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Match Thomas & Friends train character basis models to "
            "NRM York rolling stock."
        )
    )
    parser.add_argument(
        "--threshold",
        type=float,
        default=65.0,
        help="Minimum fuzzy score required to keep a match.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("matches.csv"),
        help="Path to output file (CSV if --format csv, JSON otherwise).",
    )
    parser.add_argument(
        "--format",
        choices=("csv", "json"),
        default="csv",
        help="Output format.",
    )
    parser.add_argument(
        "--refresh",
        action="store_true",
        help="Ignore cached intermediate files and fetch fresh data from APIs.",
    )
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()

    fandom_client = FandomApiClient()
    nrm_client = NrmApiClient()
    matcher = ThomasNrmMatcher(
        character_source=fandom_client,
        rolling_stock_source=nrm_client,
        config=MatchConfig(threshold=args.threshold),
    )

    characters_output = args.output.with_name("train_characters_with_basis.json")
    if characters_output.exists() and not args.refresh:
        characters = _load_characters_json(characters_output)
        print(f"Loaded {len(characters)} character basis row(s) from {characters_output}")
    else:
        print("Fetching character basis data from Fandom...")
        characters = fandom_client.fetch_train_characters_with_basis()
        _write_json(characters_output, [_character_to_dict(item) for item in characters])
        print(f"Wrote {len(characters)} character basis row(s) to {characters_output}")

    rolling_stock_output = args.output.with_name("rolling_stock.json")
    if rolling_stock_output.exists() and not args.refresh:
        rolling_stock = _load_rolling_stock_json(rolling_stock_output)
        print(f"Loaded {len(rolling_stock)} rolling stock row(s) from {rolling_stock_output}")
    else:
        print("Fetching rolling stock data from NRM...")
        rolling_stock = nrm_client.fetch_rolling_stock()
        _write_json(rolling_stock_output, [_rolling_stock_to_dict(item) for item in rolling_stock])
        print(f"Wrote {len(rolling_stock)} rolling stock row(s) to {rolling_stock_output}")

    matches = matcher.match_from_data(characters=characters, rolling_stock=rolling_stock)
    if args.format == "csv":
        _write_csv(args.output, matches)
    else:
        _write_json(args.output, [_match_to_dict(match) for match in matches])

    unmatched_output = args.output.with_name("unmatched_characters.json")
    unmatched = _compute_unmatched_characters(characters=characters, matches=matches)
    _write_json(unmatched_output, [_character_to_dict(item) for item in unmatched])
    print(f"Wrote {len(unmatched)} unmatched character row(s) to {unmatched_output}")
    print(f"Wrote {len(matches)} match(es) to {args.output}")
    return 0


def _write_csv(path: Path, matches: list[MatchResult]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(
            file,
            fieldnames=[
                "character_name",
                "basis_model",
                "rolling_stock_title",
                "rolling_stock_id",
                "score",
                "rolling_stock_url",
                "match_reasons",
            ],
        )
        writer.writeheader()
        for match in matches:
            writer.writerow(_match_to_dict(match))


def _write_json(path: Path, payload: list[dict[str, str | float | None]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def _match_to_dict(match: MatchResult) -> dict[str, str | float | None]:
    return {
        "character_name": match.character_name,
        "basis_model": match.basis_model,
        "rolling_stock_title": match.rolling_stock_title,
        "rolling_stock_id": match.rolling_stock_id,
        "score": match.score,
        "rolling_stock_url": match.rolling_stock_url,
        "match_reasons": match.match_reasons,
    }


def _character_to_dict(character: CharacterBasis) -> dict[str, str]:
    return {
        "character_name": character.character_name,
        "basis_model": character.basis_model,
        "source_page": character.source_page,
    }


def _rolling_stock_to_dict(item: RollingStockItem) -> dict[str, str | None]:
    return {
        "item_id": item.item_id,
        "title": item.title,
        "museum": item.museum,
        "url": item.url,
    }


def _load_json_array(path: Path) -> list[dict[str, Any]]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, list):
        raise ValueError(f"Expected JSON array in {path}")
    rows: list[dict[str, Any]] = []
    for item in payload:
        if isinstance(item, dict):
            rows.append(item)
    return rows


def _load_characters_json(path: Path) -> list[CharacterBasis]:
    rows = _load_json_array(path)
    characters: list[CharacterBasis] = []
    for row in rows:
        character_name = row.get("character_name")
        basis_model = row.get("basis_model")
        source_page = row.get("source_page")
        if not isinstance(character_name, str) or not isinstance(basis_model, str):
            continue
        if not isinstance(source_page, str):
            source_page = character_name
        characters.append(
            CharacterBasis(
                character_name=character_name,
                basis_model=basis_model,
                source_page=source_page,
            )
        )
    return characters


def _load_rolling_stock_json(path: Path) -> list[RollingStockItem]:
    rows = _load_json_array(path)
    items: list[RollingStockItem] = []
    for row in rows:
        item_id = row.get("item_id")
        title = row.get("title")
        museum = row.get("museum")
        url = row.get("url")
        if not isinstance(item_id, str) or not isinstance(title, str):
            continue
        items.append(
            RollingStockItem(
                item_id=item_id,
                title=title,
                museum=museum if isinstance(museum, str) else None,
                url=url if isinstance(url, str) else None,
            )
        )
    return items


def _compute_unmatched_characters(
    characters: list[CharacterBasis],
    matches: list[MatchResult],
) -> list[CharacterBasis]:
    matched_keys = {(match.character_name, match.basis_model) for match in matches}
    return [
        character
        for character in characters
        if (character.character_name, character.basis_model) not in matched_keys
    ]


if __name__ == "__main__":
    raise SystemExit(main())

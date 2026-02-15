from __future__ import annotations

import unittest

from ttte_nrm_matcher.matcher import MatchConfig, ThomasNrmMatcher
from ttte_nrm_matcher.models import CharacterBasis, RollingStockItem


class FakeFandomClient:
    def fetch_train_characters_with_basis(self) -> list[CharacterBasis]:
        return [
            CharacterBasis(
                character_name="Gordon",
                basis_model="LNER A1 Pacific",
                source_page="Gordon",
            ),
            CharacterBasis(
                character_name="Emily",
                basis_model="Stirling Single",
                source_page="Emily",
            ),
        ]


class FakeNrmClient:
    def fetch_rolling_stock(self) -> list[RollingStockItem]:
        return [
            RollingStockItem(
                item_id="co123",
                title="LNER Class A1 Pacific locomotive",
                museum="NRM",
                url="https://example.com/co123",
            ),
            RollingStockItem(
                item_id="co999",
                title="Brake van",
                museum="NRM",
                url="https://example.com/co999",
            ),
        ]


class MatcherTests(unittest.TestCase):
    def test_matcher_returns_expected_fuzzy_match(self) -> None:
        matcher = ThomasNrmMatcher(
            character_source=FakeFandomClient(),
            rolling_stock_source=FakeNrmClient(),
            config=MatchConfig(threshold=70),
        )

        results = matcher.match()

        self.assertEqual(len(results), 1)
        self.assertEqual(results[0].character_name, "Gordon")
        self.assertEqual(results[0].rolling_stock_id, "co123")
        self.assertGreaterEqual(results[0].score, 70)
        self.assertIn("class_match=A1", results[0].match_reasons or "")

    def test_matcher_dedupes_to_best_score_for_same_item(self) -> None:
        class DuplicateBasisFandomClient(FakeFandomClient):
            def fetch_train_characters_with_basis(self) -> list[CharacterBasis]:
                return [
                    CharacterBasis(
                        character_name="Gordon",
                        basis_model="LNER A1",
                        source_page="Gordon",
                    ),
                    CharacterBasis(
                        character_name="Gordon",
                        basis_model="LNER A1 Pacific",
                        source_page="Gordon",
                    ),
                ]

        matcher = ThomasNrmMatcher(
            character_source=DuplicateBasisFandomClient(),
            rolling_stock_source=FakeNrmClient(),
            config=MatchConfig(threshold=50),
        )

        results = matcher.match()

        self.assertEqual(len(results), 1)
        self.assertEqual(results[0].character_name, "Gordon")
        self.assertEqual(results[0].rolling_stock_id, "co123")

    def test_matcher_uses_alias_for_class_exemplar_matching(self) -> None:
        class SpencerClient:
            def fetch_train_characters_with_basis(self) -> list[CharacterBasis]:
                return [
                    CharacterBasis(
                        character_name="Spencer",
                        basis_model="LNER Class A4 Pacific",
                        source_page="Spencer",
                    )
                ]

        class MallardClient:
            def fetch_rolling_stock(self) -> list[RollingStockItem]:
                return [
                    RollingStockItem(
                        item_id="co_mallard",
                        title="Mallard locomotive",
                        museum="NRM",
                        url="https://example.com/co_mallard",
                    )
                ]

        matcher = ThomasNrmMatcher(
            character_source=SpencerClient(),
            rolling_stock_source=MallardClient(),
            config=MatchConfig(threshold=65),
        )
        results = matcher.match()

        self.assertEqual(len(results), 1)
        self.assertEqual(results[0].rolling_stock_id, "co_mallard")
        self.assertIn("alias_match=Mallard", results[0].match_reasons or "")

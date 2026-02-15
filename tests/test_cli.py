from __future__ import annotations

import unittest

from ttte_nrm_matcher.cli import _compute_unmatched_characters
from ttte_nrm_matcher.models import CharacterBasis, MatchResult


class CliTests(unittest.TestCase):
    def test_compute_unmatched_characters(self) -> None:
        characters = [
            CharacterBasis(character_name="A", basis_model="Basis A", source_page="A"),
            CharacterBasis(character_name="B", basis_model="Basis B", source_page="B"),
            CharacterBasis(character_name="C", basis_model="Basis C", source_page="C"),
        ]
        matches = [
            MatchResult(
                character_name="A",
                basis_model="Basis A",
                rolling_stock_title="Item 1",
                rolling_stock_id="co1",
                score=90.0,
            ),
            MatchResult(
                character_name="C",
                basis_model="Basis C",
                rolling_stock_title="Item 2",
                rolling_stock_id="co2",
                score=80.0,
            ),
        ]

        unmatched = _compute_unmatched_characters(characters=characters, matches=matches)

        self.assertEqual(len(unmatched), 1)
        self.assertEqual(unmatched[0].character_name, "B")
        self.assertEqual(unmatched[0].basis_model, "Basis B")

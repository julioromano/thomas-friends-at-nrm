from __future__ import annotations

import unittest
from typing import Any

from ttte_nrm_matcher.fandom_api import FandomApiClient


class FakeResponse:
    def __init__(self, payload: dict[str, Any]) -> None:
        self._payload = payload

    def raise_for_status(self) -> None:
        return None

    def json(self) -> dict[str, Any]:
        return self._payload


class FakeSession:
    def __init__(self, payloads: list[dict[str, Any]]) -> None:
        self.payloads = payloads
        self.call_count = 0

    def get(self, *_: Any, **__: Any) -> FakeResponse:
        payload = self.payloads[self.call_count]
        self.call_count += 1
        return FakeResponse(payload)


class FandomApiTests(unittest.TestCase):
    def test_fetch_train_characters_with_basis_extracts_values(self) -> None:
        category_payload = {
            "query": {
                "categorymembers": [
                    {"title": "Gordon"},
                    {"title": "Thomas"},
                ]
            }
        }

        batch_payload = {
            "query": {
                "pages": [
                    {
                        "title": "Gordon",
                        "revisions": [
                            {
                                "slots": {
                                    "main": {
                                        "content": (
                                            "| vehicle = Locomotive\n"
                                            "| basis = [[LNER Class A1|LNER A1 Pacific]]"
                                        )
                                    }
                                }
                            }
                        ]
                    },
                    {
                        "title": "Thomas",
                        "revisions": [
                            {
                                "slots": {
                                    "main": {
                                        "content": (
                                            "| vehicle = Locomotive\n"
                                            "| basis = LB&SCR E2 class"
                                        )
                                    }
                                }
                            }
                        ]
                    }
                ]
            }
        }

        client = FandomApiClient(session=FakeSession([category_payload, batch_payload]))
        results = client.fetch_train_characters_with_basis()

        basis_map = {(item.character_name, item.basis_model) for item in results}
        self.assertIn(("Gordon", "LNER A1 Pacific"), basis_map)
        self.assertIn(("Thomas", "LB&SCR E2 class"), basis_map)

    def test_prose_only_basis_text_is_ignored(self) -> None:
        category_payload = {
            "query": {"categorymembers": []}
        }
        fallback_category_payload = {
            "query": {"categorymembers": [{"title": "Thomas"}]}
        }
        batch_payload = {
            "query": {
                "pages": [
                    {
                        "title": "Thomas",
                        "revisions": [
                            {
                                "slots": {
                                    "main": {
                                        "content": (
                                            "'''Thomas''' is a blue tank engine.\n"
                                            "Thomas is based on the [[LBSC Stroudley Coaches|LB&SCR E2 class]]."
                                        )
                                    }
                                }
                            }
                        ]
                    }
                ]
            }
        }

        client = FandomApiClient(
            session=FakeSession(
                [
                    category_payload,
                    fallback_category_payload,
                    batch_payload,
                ]
            )
        )
        results = client.fetch_train_characters_with_basis()

        self.assertEqual(len(results), 0)

    def test_non_rail_vehicle_page_is_filtered_out(self) -> None:
        category_payload = {
            "query": {"categorymembers": [{"title": "Ace"}]}
        }
        batch_payload = {
            "query": {
                "pages": [
                    {
                        "title": "Ace",
                        "revisions": [
                            {
                                "slots": {
                                    "main": {
                                        "content": (
                                            "| vehicle = Road vehicle\n"
                                            "| basis = Triumph Spitfire 1500"
                                        )
                                    }
                                }
                            }
                        ]
                    }
                ]
            }
        }

        client = FandomApiClient(session=FakeSession([category_payload, batch_payload]))
        results = client.fetch_train_characters_with_basis()

        self.assertEqual(len(results), 0)

    def test_empty_basis_does_not_capture_next_infobox_field(self) -> None:
        category_payload = {
            "query": {"categorymembers": [{"title": "Slate Trucks (T&F)"}]}
        }
        batch_payload = {
            "query": {
                "pages": [
                    {
                        "title": "Slate Trucks (T&F)",
                        "revisions": [
                            {
                                "slots": {
                                    "main": {
                                        "content": (
                                            "| vehicle=Rolling stock\n"
                                            "| basis=\n"
                                            "| gauge={{Narrow gauge}}\n"
                                            "| power_type=none\n"
                                        )
                                    }
                                }
                            }
                        ],
                    }
                ]
            }
        }

        client = FandomApiClient(session=FakeSession([category_payload, batch_payload]))
        results = client.fetch_train_characters_with_basis()

        self.assertEqual(len(results), 0)

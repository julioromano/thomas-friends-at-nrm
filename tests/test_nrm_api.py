from __future__ import annotations

import unittest
from typing import Any

from ttte_nrm_matcher.nrm_api import NrmApiClient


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


class NrmApiTests(unittest.TestCase):
    def test_fetch_rolling_stock_parses_expected_fields(self) -> None:
        payload_page_1 = {
            "data": [
                {
                    "id": "co1",
                    "attributes": {
                        "title": "LNER Class A1 Pacific locomotive",
                        "museum": "NRM",
                        "url": "https://example.com/co1",
                    },
                },
                {
                    "id": "co2",
                    "attributes": {
                        "summary": "Stirling Single locomotive",
                        "museum": "NRM",
                        "url": "https://example.com/co2",
                    },
                },
            ]
        }
        payload_page_2 = {"data": []}

        client = NrmApiClient(session=FakeSession([payload_page_1, payload_page_2]))
        results = client.fetch_rolling_stock(max_pages=2, page_size=100)

        self.assertEqual(len(results), 2)
        self.assertEqual(results[0].item_id, "co1")
        self.assertEqual(results[0].title, "LNER Class A1 Pacific locomotive")
        self.assertEqual(results[1].title, "Stirling Single locomotive")

    def test_fetch_rolling_stock_parses_list_title_shape(self) -> None:
        payload_page_1 = {
            "data": [
                {
                    "id": "co3",
                    "attributes": {
                        "title": [
                            {"value": "Fallback title", "primary": False},
                            {"value": "Primary title", "primary": True},
                        ],
                        "museum": "National Railway Museum",
                        "url": "https://example.com/co3",
                    },
                }
            ]
        }
        payload_page_2 = {"data": []}

        client = NrmApiClient(session=FakeSession([payload_page_1, payload_page_2]))
        results = client.fetch_rolling_stock(max_pages=2, page_size=100)

        self.assertEqual(len(results), 1)
        self.assertEqual(results[0].item_id, "co3")
        self.assertEqual(results[0].title, "Primary title")

    def test_fetch_rolling_stock_without_max_pages_uses_api_pagination(self) -> None:
        payload_page_1 = {
            "data": [
                {"id": "co1", "attributes": {"title": "One"}},
            ],
            "meta": {"total_pages": 3},
            "links": {"next": "https://example.com/page/2"},
        }
        payload_page_2 = {
            "data": [
                {"id": "co2", "attributes": {"title": "Two"}},
            ],
            "meta": {"total_pages": 3},
            "links": {"next": "https://example.com/page/3"},
        }
        payload_page_3 = {
            "data": [
                {"id": "co3", "attributes": {"title": "Three"}},
            ],
            "meta": {"total_pages": 3},
            "links": {},
        }

        client = NrmApiClient(session=FakeSession([payload_page_1, payload_page_2, payload_page_3]))
        results = client.fetch_rolling_stock(page_size=1)

        self.assertEqual(len(results), 3)
        self.assertEqual([item.item_id for item in results], ["co1", "co2", "co3"])

    def test_fetch_rolling_stock_stops_when_next_link_missing(self) -> None:
        payload_page_1 = {
            "data": [{"id": "co1", "attributes": {"title": "One"}}],
            "links": {"next": "https://example.com/page/2"},
        }
        payload_page_2 = {
            "data": [{"id": "co2", "attributes": {"title": "Two"}}],
            "links": {},
        }

        session = FakeSession([payload_page_1, payload_page_2])
        client = NrmApiClient(session=session)
        results = client.fetch_rolling_stock(page_size=1)

        self.assertEqual(len(results), 2)
        self.assertEqual(session.call_count, 2)

    def test_extract_total_pages_accepts_numeric_string(self) -> None:
        payload = {"meta": {"total_pages": "7"}}
        self.assertEqual(NrmApiClient._extract_total_pages(payload), 7)

    def test_fetch_rolling_stock_falls_back_to_dump(self) -> None:
        class DumpFallbackClient(NrmApiClient):
            def _fetch_rolling_stock_from_api(
                self,
                query: str,
                max_pages: int | None,
                page_size: int,
            ) -> list:
                raise RuntimeError("blocked")

            def _iter_dump_csv_rows(self):
                yield {
                    "uid": "co1",
                    "title": "Steam locomotive sample",
                    "description": "railway object",
                    "category": "Locomotives and Rolling Stock",
                }
                yield {
                    "uid": "co2",
                    "title": "Non-rail item",
                    "description": "misc object",
                    "category": "Domestic appliances",
                }

        client = DumpFallbackClient()
        results = client.fetch_rolling_stock(query="railway")

        self.assertEqual(len(results), 1)
        self.assertEqual(results[0].item_id, "co1")
        self.assertIn("/objects/co1", results[0].url or "")

    def test_normalize_url_handles_relative_path_and_spaces(self) -> None:
        client = NrmApiClient()
        normalized = client._normalize_url(
            "/search/museum/national-railway-museum/category/locomotives and rolling stock?q=railway&page[size]=100&page[number]=1"
        )
        self.assertIn("https://collection.sciencemuseumgroup.org.uk/search/", normalized)
        self.assertIn("locomotives%20and%20rolling%20stock", normalized)

    def test_fetch_rolling_stock_uses_dump_when_api_raises(self) -> None:
        class AutoSourceClient(NrmApiClient):
            def _fetch_rolling_stock_from_api(
                self,
                query: str,
                max_pages: int | None,
                page_size: int,
            ) -> list:
                raise RuntimeError("blocked")

            def _fetch_rolling_stock_from_dump(self, query: str) -> list:
                from ttte_nrm_matcher.models import RollingStockItem

                return [RollingStockItem(item_id="co3", title="co3")]

        client = AutoSourceClient()
        results = client.fetch_rolling_stock(page_size=100)
        self.assertEqual([item.item_id for item in results], ["co3"])

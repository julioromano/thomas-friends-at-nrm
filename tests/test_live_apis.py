from __future__ import annotations

import os
import unittest
from urllib.error import URLError

from ttte_nrm_matcher.fandom_api import FandomApiClient
from ttte_nrm_matcher.nrm_api import NrmApiClient

RUN_LIVE = os.getenv("RUN_LIVE_API_TESTS") == "1"


@unittest.skipUnless(RUN_LIVE, "Set RUN_LIVE_API_TESTS=1 to run live API integration tests")
class LiveApiTests(unittest.TestCase):
    def test_fandom_live_api_returns_page_content(self) -> None:
        client = FandomApiClient(timeout_seconds=30.0)
        try:
            content = client._fetch_page_wikitext("Thomas")
        except URLError as error:
            self.skipTest(f"Network/DNS unavailable for Fandom API: {error}")

        self.assertIsNotNone(content)
        assert content is not None
        self.assertGreater(len(content), 0)

    def test_nrm_live_api_returns_rolling_stock_rows(self) -> None:
        client = NrmApiClient(timeout_seconds=30.0)
        try:
            results = client.fetch_rolling_stock(max_pages=2, page_size=50)
        except URLError as error:
            self.skipTest(f"Network/DNS unavailable for NRM API: {error}")

        self.assertGreater(len(results), 0)
        self.assertTrue(any(item.item_id and item.title for item in results))

from __future__ import annotations

import json
import time
import csv
from typing import Any
from collections.abc import Iterator
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urljoin, urlsplit, urlunsplit, quote
from urllib.request import Request, urlopen

from .models import RollingStockItem


class NrmApiClient:
    """Client for Science Museum Group collections (includes NRM York)."""

    DEFAULT_HEADERS: dict[str, str] = {
        "User-Agent": (
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/122.0.0.0 Safari/537.36"
        ),
        "Accept": "application/json",
        "Accept-Language": "en-US,en;q=0.9",
    }
    RETRYABLE_STATUS_CODES: tuple[int, ...] = (403, 429, 500, 502, 503, 504)
    DUMP_CSV_URL: str = (
        "https://coimages.sciencemuseumgroup.org.uk/datasets/"
        "smg_object_records_all_09_04_2025.csv"
    )

    def __init__(
        self,
        base_url: str = "https://collection.sciencemuseumgroup.org.uk/search",
        session: Any | None = None,
        timeout_seconds: float = 20.0,
    ) -> None:
        self.base_url = base_url
        self.session = session
        self.timeout_seconds = timeout_seconds

    def fetch_rolling_stock(
        self,
        query: str = "",
        max_pages: int | None = None,
        page_size: int = 100,
    ) -> list[RollingStockItem]:
        try:
            return self._fetch_rolling_stock_from_api(query=query, max_pages=max_pages, page_size=page_size)
        except RuntimeError:
            # Fall back to official bulk dump when the API is blocked by CDN.
            return self._fetch_rolling_stock_from_dump(query=query)

    def _fetch_rolling_stock_from_api(
        self,
        query: str,
        max_pages: int | None,
        page_size: int,
    ) -> list[RollingStockItem]:
        items: list[RollingStockItem] = []
        pages_fetched = 0
        total_pages: int | None = None
        next_page_url: str | None = None

        while True:
            try:
                if next_page_url is None:
                    params: dict[str, str | int] = {
                        "page[size]": page_size,
                        "page[number]": 0,
                        "filter[museum]": "National Railway Museum",
                        "filter[categories]": "Locomotives and Rolling Stock",
                    }
                    if query.strip():
                        params["q"] = query
                    payload = self._request_json(params)
                else:
                    payload = self._request_json_url(next_page_url)
            except HTTPError as error:
                if error.code == 400 and pages_fetched > 0:
                    break
                raise

            data = payload.get("data")
            if not isinstance(data, list) or not data:
                break

            parsed_page_items = self._parse_items(data)
            items.extend(parsed_page_items)
            pages_fetched += 1

            if total_pages is None:
                total_pages = self._extract_total_pages(payload)

            if max_pages is not None and pages_fetched >= max_pages:
                break
            if total_pages is not None and pages_fetched >= total_pages:
                break
            next_page_url = self._extract_next_page_url(payload)
            if next_page_url is None:
                break

        deduplicated: dict[str, RollingStockItem] = {item.item_id: item for item in items}
        return list(deduplicated.values())

    def _fetch_rolling_stock_from_dump(self, query: str) -> list[RollingStockItem]:
        query_text = query.strip().lower()
        items: list[RollingStockItem] = []

        for row in self._iter_dump_csv_rows():
            category = (row.get("category") or "").strip()
            if category != "Locomotives and Rolling Stock":
                continue

            title = (row.get("title") or "").strip()
            description = (row.get("description") or "").strip()
            search_blob = f"{title} {description}".lower()
            if query_text and query_text not in search_blob:
                continue

            uid = (row.get("uid") or "").strip()
            if not uid or not title:
                continue

            items.append(
                RollingStockItem(
                    item_id=uid,
                    title=title,
                    museum=None,
                    url=f"https://collection.sciencemuseumgroup.org.uk/objects/{uid}",
                )
            )

        deduplicated: dict[str, RollingStockItem] = {item.item_id: item for item in items}
        return list(deduplicated.values())

    def _iter_dump_csv_rows(self) -> Iterator[dict[str, str]]:
        request = Request(
            self.DUMP_CSV_URL,
            headers=self.DEFAULT_HEADERS,
        )
        with urlopen(request, timeout=max(self.timeout_seconds, 120.0)) as response:
            decoded_lines = (line.decode("utf-8", errors="replace") for line in response)
            reader = csv.DictReader(decoded_lines)
            for row in reader:
                yield row

    def _parse_items(self, data: list[dict[str, Any]]) -> list[RollingStockItem]:
        parsed_items: list[RollingStockItem] = []

        for entry in data:
            item_id = entry.get("id")
            attributes = entry.get("attributes", {}) if isinstance(entry.get("attributes"), dict) else {}
            title = self._extract_title(attributes)
            if not isinstance(item_id, str) or not title:
                continue

            museum = attributes.get("museum")
            url = self._extract_url(attributes)

            parsed_items.append(
                RollingStockItem(
                    item_id=item_id,
                    title=title,
                    museum=museum if isinstance(museum, str) else None,
                    url=url,
                )
            )

        return parsed_items

    @staticmethod
    def _extract_title(attributes: dict[str, Any]) -> str | None:
        title = attributes.get("title")

        if isinstance(title, list):
            # Current API returns title as a list of title objects.
            primary_values = [
                item.get("value")
                for item in title
                if isinstance(item, dict)
                and item.get("primary") is True
                and isinstance(item.get("value"), str)
            ]
            if primary_values:
                return primary_values[0].strip()

            for item in title:
                if isinstance(item, dict):
                    value = item.get("value")
                    if isinstance(value, str) and value.strip():
                        return value.strip()

        if isinstance(title, str) and title.strip():
            return title.strip()

        summary = attributes.get("summary")
        if isinstance(summary, str) and summary.strip():
            return summary.strip()

        return None

    @staticmethod
    def _extract_url(attributes: dict[str, Any]) -> str | None:
        url = attributes.get("url")
        if isinstance(url, str) and url.strip():
            return url.strip()
        return None

    @staticmethod
    def _extract_total_pages(payload: dict[str, Any]) -> int | None:
        meta = payload.get("meta")
        if not isinstance(meta, dict):
            return None
        total_pages = meta.get("total_pages")
        if isinstance(total_pages, int) and total_pages > 0:
            return total_pages
        if isinstance(total_pages, str) and total_pages.isdigit():
            parsed = int(total_pages)
            return parsed if parsed > 0 else None
        return None

    @staticmethod
    def _extract_next_page_url(payload: dict[str, Any]) -> str | None:
        links = payload.get("links")
        if not isinstance(links, dict):
            return None
        next_link = links.get("next")
        return next_link if isinstance(next_link, str) and next_link.strip() else None

    def _request_json(self, params: dict[str, str | int]) -> dict[str, Any]:
        query = urlencode(params)
        return self._request_json_url(f"{self.base_url}?{query}")

    def _request_json_url(self, url: str) -> dict[str, Any]:
        normalized_url = self._normalize_url(url)
        last_error: Exception | None = None
        for attempt in range(4):
            try:
                if self.session is not None:
                    response = self.session.get(
                        normalized_url,
                        timeout=self.timeout_seconds,
                        headers=self.DEFAULT_HEADERS,
                    )
                    response.raise_for_status()
                    payload = response.json()
                else:
                    request = Request(
                        normalized_url,
                        headers=self.DEFAULT_HEADERS,
                    )
                    with urlopen(request, timeout=self.timeout_seconds) as response:
                        payload = json.loads(response.read().decode("utf-8"))

                if not isinstance(payload, dict):
                    raise ValueError("Unexpected API response payload")
                return payload
            except HTTPError as error:
                last_error = error
                if error.code not in self.RETRYABLE_STATUS_CODES or attempt == 3:
                    break
            except URLError as error:
                last_error = error
                if attempt == 3:
                    break

            time.sleep(1.5 * (2**attempt))

        if isinstance(last_error, HTTPError):
            raise RuntimeError(
                "NRM API request failed after retries "
                f"(HTTP {last_error.code}). The endpoint may be blocking this client/IP."
            ) from last_error
        if last_error is not None:
            raise RuntimeError("NRM API request failed after retries.") from last_error
        raise RuntimeError("NRM API request failed without a captured error.")

    def _normalize_url(self, url: str) -> str:
        absolute_url = urljoin(self.base_url, url)
        split = urlsplit(absolute_url)
        safe_path = quote(split.path, safe="/:%")
        safe_query = quote(split.query, safe="=&[],:+%")
        return urlunsplit((split.scheme, split.netloc, safe_path, safe_query, split.fragment))

from __future__ import annotations

import json
import re
from typing import Any
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from .models import CharacterBasis


class FandomApiClient:
    """Client for the Thomas & Friends Fandom MediaWiki API."""

    DEFAULT_HEADERS: dict[str, str] = {
        "User-Agent": "ttte-nrm-matcher/0.1 (+https://ttte.fandom.com/)",
        "Accept": "application/json",
    }
    WIKITEXT_BATCH_SIZE: int = 50

    def __init__(
        self,
        base_url: str = "https://ttte.fandom.com/api.php",
        session: Any | None = None,
        timeout_seconds: float = 20.0,
    ) -> None:
        self.base_url = base_url
        self.session = session
        self.timeout_seconds = timeout_seconds

    def fetch_train_characters_with_basis(
        self,
        category_title: str = "Category:Thomas & Friends characters",
        limit: int = 500,
    ) -> list[CharacterBasis]:
        pages = self._fetch_character_pages(category_title=category_title, limit=limit)
        results: list[CharacterBasis] = []

        for content_by_page in self._fetch_pages_wikitext(pages):
            for page_title, content in content_by_page.items():
                if content is None:
                    continue
                if not self._is_rail_vehicle_page(content):
                    continue
                basis_entries = self._extract_basis_values(content)
                for basis in basis_entries:
                    if not basis:
                        continue
                    results.append(
                        CharacterBasis(
                            character_name=page_title,
                            basis_model=basis,
                            source_page=page_title,
                        )
                    )

        return results

    def _fetch_pages_wikitext(self, titles: list[str]) -> list[dict[str, str | None]]:
        batches: list[dict[str, str | None]] = []
        for start in range(0, len(titles), self.WIKITEXT_BATCH_SIZE):
            chunk = titles[start : start + self.WIKITEXT_BATCH_SIZE]
            if not chunk:
                continue
            batches.append(self._fetch_wikitext_batch(chunk))
        return batches

    def _fetch_wikitext_batch(self, titles: list[str]) -> dict[str, str | None]:
        params: dict[str, str] = {
            "action": "query",
            "format": "json",
            "prop": "revisions",
            "titles": "|".join(titles),
            "rvslots": "main",
            "rvprop": "content",
            "formatversion": "2",
        }
        payload = self._request_json(params)
        pages = payload.get("query", {}).get("pages", [])
        if not isinstance(pages, list):
            return {}

        content_by_title: dict[str, str | None] = {}
        for page in pages:
            if not isinstance(page, dict):
                continue
            title = page.get("title")
            if not isinstance(title, str):
                continue
            revisions = page.get("revisions", [])
            if not isinstance(revisions, list) or not revisions:
                content_by_title[title] = None
                continue
            revision = revisions[0]
            slots = revision.get("slots", {}) if isinstance(revision, dict) else {}
            main_slot = slots.get("main", {}) if isinstance(slots, dict) else {}
            content = main_slot.get("content") if isinstance(main_slot, dict) else None
            content_by_title[title] = content if isinstance(content, str) else None

        return content_by_title

    def _fetch_page_wikitext(self, title: str) -> str | None:
        batch = self._fetch_wikitext_batch([title])
        return batch.get(title)

    def _fetch_character_pages(self, category_title: str, limit: int) -> list[str]:
        candidate_categories = [
            category_title,
            "Category:Thomas & Friends characters",
        ]

        for candidate in candidate_categories:
            pages = self._fetch_category_members(category_title=candidate, limit=limit)
            if pages:
                return pages

        return []

    def _fetch_category_members(self, category_title: str, limit: int) -> list[str]:
        members: list[str] = []
        continue_token: str | None = None

        while True:
            params: dict[str, str | int] = {
                "action": "query",
                "format": "json",
                "list": "categorymembers",
                "cmtitle": category_title,
                "cmlimit": "max",
                "cmtype": "page",
            }
            if continue_token is not None:
                params["cmcontinue"] = continue_token

            payload = self._request_json(params)
            query = payload.get("query", {})
            category_members = query.get("categorymembers", [])

            for member in category_members:
                title = member.get("title")
                if isinstance(title, str):
                    members.append(title)
                    if len(members) >= limit:
                        return members

            continuation = payload.get("continue", {})
            continue_token_value = continuation.get("cmcontinue")
            if not isinstance(continue_token_value, str):
                break
            continue_token = continue_token_value

        return members

    def _extract_basis_values(self, wikitext: str) -> list[str]:
        basis_values: list[str] = []
        pattern = re.compile(
            r"^\|\s*basis\d*\s*=\s*(.*?)(?=\n\|\s*[a-zA-Z_]+\s*=|\n\}\}|$)",
            re.IGNORECASE | re.MULTILINE | re.DOTALL,
        )

        for raw in pattern.findall(wikitext):
            cleaned = self._clean_wiki_markup(raw)
            if cleaned.startswith("|"):
                continue
            if cleaned:
                basis_values.append(cleaned)

        unique_values = list(dict.fromkeys(basis_values))
        return unique_values

    def _is_rail_vehicle_page(self, wikitext: str) -> bool:
        vehicle_values = self._extract_infobox_field_values(wikitext, "vehicle")
        type_values = self._extract_infobox_field_values(wikitext, "type")
        power_values = self._extract_infobox_field_values(wikitext, "power_type")

        searchable = " ".join(vehicle_values + type_values + power_values).lower()
        if not searchable:
            return False

        non_rail_markers = (
            "road vehicle",
            "car",
            "bus",
            "aircraft",
            "helicopter",
            "ship",
            "boat",
            "van",
        )
        if any(marker in searchable for marker in non_rail_markers):
            return False

        rail_markers = (
            "locomotive",
            "rolling stock",
            "coach",
            "carriage",
            "wagon",
            "truck",
            "railcar",
            "train",
            "tank engine",
            "tender engine",
            "steam",
            "diesel",
            "electric",
        )
        return any(marker in searchable for marker in rail_markers)

    def _extract_infobox_field_values(self, wikitext: str, field_name: str) -> list[str]:
        values: list[str] = []
        pattern = re.compile(
            rf"^\|\s*{re.escape(field_name)}\d*\s*=\s*(.+)$",
            re.IGNORECASE | re.MULTILINE,
        )
        for raw in pattern.findall(wikitext):
            cleaned = self._clean_wiki_markup(raw)
            if cleaned:
                values.append(cleaned)
        return values

    @staticmethod
    def _clean_wiki_markup(value: str) -> str:
        cleaned = re.sub(r"<ref[^>]*>.*?</ref>", "", value, flags=re.IGNORECASE)
        cleaned = re.sub(r"\{\{[^{}]*\}\}", "", cleaned)
        cleaned = re.sub(r"\[\[(?:[^\]|]+\|)?([^\]]+)\]\]", r"\1", cleaned)
        cleaned = re.sub(r"''+", "", cleaned)
        cleaned = re.sub(r"<[^>]+>", "", cleaned)
        cleaned = re.sub(r"\s+", " ", cleaned).strip()
        return cleaned

    def _request_json(self, params: dict[str, str | int]) -> dict[str, Any]:
        if self.session is not None:
            response = self.session.get(
                self.base_url,
                params=params,
                timeout=self.timeout_seconds,
                headers=self.DEFAULT_HEADERS,
            )
            response.raise_for_status()
            payload = response.json()
        else:
            query = urlencode(params)
            request = Request(
                f"{self.base_url}?{query}",
                headers=self.DEFAULT_HEADERS,
            )
            with urlopen(request, timeout=self.timeout_seconds) as response:
                payload = json.loads(response.read().decode("utf-8"))
        if not isinstance(payload, dict):
            raise ValueError("Unexpected API response payload")
        return payload

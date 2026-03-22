from __future__ import annotations

import logging

from mldl.api_client import (
    _DISCOVERY_MAX_PROBES,
    ApiClient,
)
from mldl.models import ChapterDetails, PageItem


def _client() -> ApiClient:
    return ApiClient(
        api_base="https://api.example",
        site_id=1,
        alt_api_base="https://alt.example/api",
        timeout_ms=1000,
        max_retries=0,
        request_delay_ms=0,
        user_agent="test-agent",
        cookies="",
        use_cloudscraper=False,
    )


def test_get_chapters_uses_fallback_base_and_paths(monkeypatch) -> None:
    client = _client()

    monkeypatch.setattr(client, "_request_json", lambda method, path, params=None: {"data": []})

    def fake_try(api_base: str, method: str, path: str, params=None):
        if api_base == "https://alt.example/api" and path == "/api/manga/77/chapters":
            return {
                "data": [
                    {"id": 2, "item_number": 2, "volume": "1", "number": "2", "name": "", "branches": []},
                    {"id": 1, "item_number": 1, "volume": "1", "number": "1", "name": "", "branches": []},
                ]
            }
        return None

    monkeypatch.setattr(client, "_try_request_json_for_base", fake_try)

    chapters = client.get_chapters("test-slug", manga_id=77)

    assert [item.item_number for item in chapters] == [1, 2]


def test_discovery_respects_probe_limit(monkeypatch) -> None:
    client = _client()
    seen_calls: list[tuple[str, str]] = []

    def fake_probe(slug_url: str, volume: str, number: str, manga_id=None):
        seen_calls.append((volume, number))
        return ChapterDetails(
            id=len(seen_calls),
            volume=volume,
            number=number,
            name="",
            branch_id=None,
            pages=[PageItem(slug=1, image="1.jpg", url="/img/1.jpg")],
        )

    monkeypatch.setattr(client, "_probe_chapter_details", fake_probe)

    chapters = client._discover_chapters_from_details("slug", manga_id=11)

    assert len(seen_calls) == _DISCOVERY_MAX_PROBES
    assert len(chapters) == _DISCOVERY_MAX_PROBES


def test_get_chapters_logs_when_switching_to_fallback(monkeypatch, caplog) -> None:
    client = _client()

    monkeypatch.setattr(client, "_request_json", lambda method, path, params=None: {"data": []})
    monkeypatch.setattr(client, "_try_request_json_for_base", lambda *args, **kwargs: None)
    monkeypatch.setattr(client, "_discover_chapters_from_details", lambda *args, **kwargs: [])

    with caplog.at_level(logging.WARNING):
        chapters = client.get_chapters("empty-slug", manga_id=1)

    assert chapters == []
    assert "switching to fallback discovery" in caplog.text

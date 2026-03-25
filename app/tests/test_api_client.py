from __future__ import annotations

import logging

from mldl.api_client import (
    _DISCOVERY_MAX_PROBES,
    ApiClient,
)
from mldl.exceptions import ApiError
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


def test_usagi_get_chapters_and_details(monkeypatch) -> None:
    client = ApiClient(
        api_base="https://api.example",
        site_id=12,
        alt_api_base="https://alt.example/api",
        timeout_ms=1000,
        max_retries=0,
        request_delay_ms=0,
        user_agent="test-agent",
        cookies="",
        referer_base="https://web.usagi.one/",
        use_cloudscraper=False,
    )

    manga_html = """
    <html>
      <h1>Two People&#39;s Time</h1>
      <table class="table table-hover">
        <tr><td><a href="/chapter-2">Глава 2</a></td></tr>
        <tr><td><a href="/chapter-1">Глава 1</a></td></tr>
      </table>
    </html>
    """
    chapter_html = "<html><script>window.user_hash = 'abc123';</script></html>"
    reader_html = (
        "<script>rm_h.readerInit(["
        "['https://img.one','x',\"/page-1.jpg\"],"
        "['//img.two','x',\"/page-2.webp?cache=1\"]"
        "], 0, 0);</script>"
    )

    responses = {
        "https://web.usagi.one/two_people_s_time": manga_html,
        "https://web.usagi.one/chapter-1": chapter_html,
        "https://web.usagi.one/chapter-1?mtr=true&d=abc123": reader_html,
    }

    monkeypatch.setattr(client, "_request_text_url", lambda url: responses[url])

    manga = client.get_manga("two_people_s_time")
    chapters = client.get_chapters("two_people_s_time")
    details = client.get_chapter(
        slug_url="two_people_s_time",
        volume="1",
        number="1",
        branch_id=None,
        manga_id=None,
    )

    assert manga.name == "Two People's Time"
    assert [chapter.name for chapter in chapters] == ["Глава 1", "Глава 2"]
    assert details.pages[0].url == "https://img.one/page-1.jpg"
    assert details.pages[1].url == "https://img.two/page-2.webp?cache=1"


def test_get_manga_requests_authors_and_artists(monkeypatch) -> None:
    client = _client()

    calls = []

    def fake_request(method: str, path: str, params=None):
        calls.append((method, path, params))
        assert params == {"fields[]": ["authors", "artists"]}
        return {
            "data": {
                "id": 1,
                "slug": "slug",
                "slug_url": "slug",
                "name": "Name",
                "rus_name": "Rus",
                "eng_name": "Eng",
                "site": 1,
                "authors": [{"name": "Author One"}],
                "artists": [{"name": "Artist One"}],
            }
        }

    monkeypatch.setattr(client, "_request_json", fake_request)

    manga = client.get_manga("slug")

    assert calls == [("GET", "/manga/slug", {"fields[]": ["authors", "artists"]})]
    assert manga.authors == ("Author One",)
    assert manga.artists == ("Artist One",)


def test_get_manga_falls_back_when_fields_request_fails(monkeypatch) -> None:
    client = _client()

    calls = []

    def fake_request(method: str, path: str, params=None):
        calls.append((method, path, params))
        if params is not None:
            raise ApiError("no fields")
        return {
            "data": {
                "id": 2,
                "slug": "slug2",
                "slug_url": "slug2",
                "name": "Name2",
                "rus_name": "Rus2",
                "eng_name": "Eng2",
                "site": 1,
            }
        }

    monkeypatch.setattr(client, "_request_json", fake_request)

    manga = client.get_manga("slug2")

    assert calls == [
        ("GET", "/manga/slug2", {"fields[]": ["authors", "artists"]}),
        ("GET", "/manga/slug2", None),
    ]
    assert manga.authors == ()
    assert manga.artists == ()


def test_map_chapters_normalizes_none_name() -> None:
    client = _client()

    mapped = client._map_chapters(
        [
            {
                "id": 1,
                "item_number": 1,
                "volume": "1",
                "number": "1",
                "name": None,
                "branches": [],
            }
        ]
    )

    assert mapped[0].name == ""

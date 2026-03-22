from __future__ import annotations

import pytest

from mldl.exceptions import InvalidMangaUrlError
from mldl.url_parser import parse_manga_url


def test_parse_known_host_and_slug() -> None:
    parsed = parse_manga_url("https://mangalib.me/ru/manga/18743--slug-name?ui=1")

    assert parsed.site_id == 1
    assert parsed.slug_url == "18743--slug-name"
    assert parsed.referer_base == "https://mangalib.me/"


def test_parse_unknown_host_raises() -> None:
    with pytest.raises(InvalidMangaUrlError):
        parse_manga_url("https://example.com/ru/manga/123--title")


def test_parse_mangalist_alias() -> None:
    parsed = parse_manga_url("https://mangalist.org/manga/555--sample")

    assert parsed.site_id == 1
    assert parsed.host == "mangalist.org"


def test_parse_known_host_with_port() -> None:
    parsed = parse_manga_url("https://mangalib.me:443/manga/999--title")

    assert parsed.site_id == 1
    assert parsed.host == "mangalib.me"


def test_parse_usagi_slug_url() -> None:
    parsed = parse_manga_url("https://web.usagi.one/two_people_s_time")

    assert parsed.site_id == 12
    assert parsed.slug_url == "two_people_s_time"


def test_parse_usagi_empty_slug_raises() -> None:
    with pytest.raises(InvalidMangaUrlError):
        parse_manga_url("https://web.usagi.one/")

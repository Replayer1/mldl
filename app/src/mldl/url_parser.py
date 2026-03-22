from __future__ import annotations

import re
from dataclasses import dataclass
from urllib.parse import urlparse

from .exceptions import InvalidMangaUrlError


HOST_SITE_ID = {
    "mangalib.me": 1,
    "mangalib.org": 1,
    "mangalist.org": 1,
    "www.mangalib.me": 1,
    "www.mangalib.org": 1,
    "www.mangalist.org": 1,
    "slashlib.me": 2,
    "slashlib.org": 2,
    "www.slashlib.me": 2,
    "www.slashlib.org": 2,
    "ranobelib.me": 3,
    "ranobelib.org": 3,
    "www.ranobelib.me": 3,
    "www.ranobelib.org": 3,
    "hentailib.me": 4,
    "hentailib.org": 4,
    "www.hentailib.me": 4,
    "www.hentailib.org": 4,
    "web.usagi.one": 12,
    "www.web.usagi.one": 12,
}

_USAGI_HOSTS = {"web.usagi.one", "www.web.usagi.one"}


@dataclass(frozen=True)
class ParsedMangaUrl:
    original_url: str
    host: str
    site_id: int
    slug_url: str
    referer_base: str


def parse_manga_url(url: str) -> ParsedMangaUrl:
    parsed = urlparse(url)
    if not parsed.scheme or not parsed.netloc:
        raise InvalidMangaUrlError("Некорректная ссылка: отсутствует схема или домен.")

    host = (parsed.hostname or "").lower()
    site_id = HOST_SITE_ID.get(host)
    if site_id is None:
        raise InvalidMangaUrlError(
            "Неподдерживаемый домен ссылки. Поддерживаются: "
            "mangalib.me/.org, mangalist.org, slashlib.me/.org, "
            "ranobelib.me/.org, hentailib.me/.org, web.usagi.one."
        )

    if host in _USAGI_HOSTS:
        slug_url = parsed.path.strip("/").split("/", 1)[0]
        if not slug_url:
            raise InvalidMangaUrlError(
                "Некорректная ссылка UsagiOne: ожидается путь вида /{slug}."
            )
    else:
        match = re.search(r"/manga/([^/?#]+)", parsed.path)
        if not match:
            raise InvalidMangaUrlError(
                "Некорректная ссылка: ожидается путь вида /manga/{id--slug}."
            )
        slug_url = match.group(1)

    referer_base = f"{parsed.scheme}://{parsed.netloc}/"

    return ParsedMangaUrl(
        original_url=url,
        host=host,
        site_id=site_id,
        slug_url=slug_url,
        referer_base=referer_base,
    )

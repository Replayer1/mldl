from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class MangaInfo:
    id: int
    slug: str
    slug_url: str
    name: str
    rus_name: str
    eng_name: str
    site: int


@dataclass(frozen=True)
class ChapterBranch:
    id: int
    branch_id: int | None


@dataclass(frozen=True)
class ChapterItem:
    id: int
    item_number: int
    volume: str
    number: str
    name: str
    branches: list[ChapterBranch]


@dataclass(frozen=True)
class PageItem:
    slug: int
    image: str
    url: str


@dataclass(frozen=True)
class ChapterDetails:
    id: int
    volume: str
    number: str
    name: str
    branch_id: int | None
    pages: list[PageItem]

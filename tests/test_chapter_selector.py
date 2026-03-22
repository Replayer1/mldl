from __future__ import annotations

import pytest

from mldl.chapter_selector import select_chapters
from mldl.exceptions import ChapterSelectionError
from mldl.models import ChapterItem


def _chapter(item_number: int, number: str) -> ChapterItem:
    return ChapterItem(
        id=item_number,
        item_number=item_number,
        volume="1",
        number=number,
        name="",
        branches=[],
    )


def test_select_all_returns_sorted() -> None:
    chapters = [_chapter(3, "3"), _chapter(1, "1"), _chapter(2, "2")]

    selected = select_chapters(chapters, chapter=None, range_expr=None, all_chapters=True)

    assert [item.item_number for item in selected] == [1, 2, 3]


def test_select_by_item_number() -> None:
    chapters = [_chapter(10, "1"), _chapter(11, "2")]

    selected = select_chapters(chapters, chapter=11, range_expr=None, all_chapters=False)

    assert len(selected) == 1
    assert selected[0].item_number == 11


def test_select_by_display_number_ambiguous_raises() -> None:
    chapters = [_chapter(1, "5"), _chapter(2, "5")]

    with pytest.raises(ChapterSelectionError):
        select_chapters(chapters, chapter=5, range_expr=None, all_chapters=False)


def test_select_range_requires_a_dash() -> None:
    chapters = [_chapter(1, "1")]

    with pytest.raises(ChapterSelectionError):
        select_chapters(chapters, chapter=None, range_expr="10", all_chapters=False)

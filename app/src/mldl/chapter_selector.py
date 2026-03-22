from __future__ import annotations

from .exceptions import ChapterSelectionError
from .models import ChapterItem


def select_chapters(
    chapters: list[ChapterItem],
    chapter: int | None,
    range_expr: str | None,
    all_chapters: bool,
) -> list[ChapterItem]:
    selected_flags = int(chapter is not None) + int(range_expr is not None) + int(all_chapters)
    if selected_flags != 1:
        raise ChapterSelectionError(
            "Укажите ровно один режим выбора: --chapter N, --range A-B или --all."
        )

    if not chapters:
        raise ChapterSelectionError("Список глав пуст.")

    chapters_sorted = sorted(chapters, key=lambda c: c.item_number)
    by_item_number = {c.item_number: c for c in chapters_sorted}

    if all_chapters:
        return chapters_sorted

    if chapter is not None:
        chosen = by_item_number.get(chapter)
        if chosen:
            return [chosen]

        same_number = [c for c in chapters_sorted if c.number == str(chapter)]
        if len(same_number) == 1:
            return same_number
        if len(same_number) > 1:
            raise ChapterSelectionError(
                "Найдено несколько глав с таким номером. Укажите индекс из списка (item_number)."
            )
        raise ChapterSelectionError(f"Глава с индексом/номером {chapter} не найдена.")

    assert range_expr is not None
    if "-" not in range_expr:
        raise ChapterSelectionError("Некорректный диапазон. Используйте формат A-B, например 10-25.")
    left, right = range_expr.split("-", 1)
    try:
        start = int(left.strip())
        end = int(right.strip())
    except ValueError as exc:
        raise ChapterSelectionError("Диапазон должен состоять из целых чисел, например 10-25.") from exc

    if start > end:
        raise ChapterSelectionError("Левая граница диапазона не может быть больше правой.")

    selected = [c for c in chapters_sorted if start <= c.item_number <= end]
    if not selected:
        raise ChapterSelectionError("В указанном диапазоне не найдено глав.")
    return selected

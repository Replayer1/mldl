from __future__ import annotations

import re
from pathlib import Path


def sanitize_filename(value: str, max_len: int = 120) -> str:
    cleaned = re.sub(r"[\\/:*?\"<>|]", "_", value)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    cleaned = cleaned.rstrip(".")
    if not cleaned:
        cleaned = "untitled"
    return cleaned[:max_len]


def chapter_label(volume: str, number: str, item_number: int, name: str) -> str:
    base = f"{item_number:04d}_v{volume}_c{number}"
    if name:
        return f"{base}_{sanitize_filename(name, max_len=80)}"
    return base


def cbz_filename(title: str, chapter_number: str, chapter_name: str) -> str:
    title_part = sanitize_filename(title, max_len=70).replace(" ", "_")
    number_part = sanitize_filename(chapter_number, max_len=20).replace(" ", "_")
    parts = [title_part, number_part]
    if chapter_name.strip():
        name_part = sanitize_filename(chapter_name, max_len=70).replace(" ", "_")
        parts.append(name_part)
    return "-".join(parts)


def manga_folder_name(rus_title: str, eng_title: str, manga_id: int) -> str:
    rus_part = sanitize_filename(rus_title, max_len=70)
    eng_part = sanitize_filename(eng_title, max_len=70)
    return f"{rus_part} - {eng_part} - {manga_id}"


def ensure_dir(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    return path

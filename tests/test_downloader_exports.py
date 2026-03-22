from __future__ import annotations

from pathlib import Path

import pytest
from PIL import Image

from mldl.downloader import MangaDownloader
from mldl.exceptions import ExportError


class _DummyClient:
    pass


def _create_image(path: Path, mode: str) -> None:
    image = Image.new(mode, (20, 20), color=128)
    image.save(path)


def test_export_pdf_creates_output_for_varied_modes(tmp_path) -> None:
    first = tmp_path / "first.png"
    second = tmp_path / "second.png"
    _create_image(first, "L")
    _create_image(second, "RGBA")

    downloader = MangaDownloader(
        client=_DummyClient(),
        output_dir=tmp_path,
        completed_dir=tmp_path,
        referer_base="https://mangalib.me/",
    )

    output = downloader._export_pdf([first, second], tmp_path / "out.pdf")

    assert output.exists()
    assert output.stat().st_size > 0


def test_export_pdf_raises_for_empty_input(tmp_path) -> None:
    downloader = MangaDownloader(
        client=_DummyClient(),
        output_dir=tmp_path,
        completed_dir=tmp_path,
        referer_base="https://mangalib.me/",
    )

    with pytest.raises(ExportError):
        downloader._export_pdf([], tmp_path / "empty.pdf")

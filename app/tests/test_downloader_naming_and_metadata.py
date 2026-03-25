from __future__ import annotations

from types import SimpleNamespace

from mldl.downloader import MangaDownloader
from mldl.models import ChapterItem, MangaInfo


class _DummyClient:
    pass


def test_download_uses_new_naming_and_writes_metadata(tmp_path, monkeypatch) -> None:
    output_dir = tmp_path / "cache"
    completed_dir = tmp_path / "downloads"

    downloader = MangaDownloader(
        client=_DummyClient(),
        output_dir=output_dir,
        completed_dir=completed_dir,
        referer_base="https://mangalib.me/",
        image_host_override="https://img.example",
    )

    manga = MangaInfo(
        id=1,
        slug="slug",
        slug_url="slug",
        name="My Manga Name",
        rus_name="My Manga Name",
        eng_name="Alt Name",
        site=1,
        alt_names=("Alt Name",),
        authors=("Author Artist",),
        artists=("Author Artist",),
    )
    chapter = ChapterItem(
        id=1,
        item_number=1,
        volume="1",
        number="1",
        name="Chapter Start",
        branches=[],
    )

    def fake_download_single_chapter(
        *,
        manga,
        manga_title,
        chapter,
        chapter_dir,
        download_host,
    ):
        chapter_dir.mkdir(parents=True, exist_ok=True)
        page = chapter_dir / "0001.jpg"
        page.write_bytes(b"fake-jpg")
        return SimpleNamespace(
            chapter=chapter,
            chapter_dir=chapter_dir,
            image_files=[page],
            label=downloader._chapter_output_label(manga_title, chapter),
        )

    monkeypatch.setattr(downloader, "_download_single_chapter", fake_download_single_chapter)

    report = downloader.download(
        manga=manga,
        chapters=[chapter],
        output_formats=["folder"],
        keep_pages=True,
        source_url="https://mangalib.me/ru/manga/test-title",
        total_chapters=12,
        list_output="LIST RESULT",
    )

    assert report.manga_dir == output_dir / "My Manga Name"

    chapter_dir = output_dir / "My Manga Name" / "pages" / "1 - My Manga Name - 1 - Chapter Start"
    assert chapter_dir.exists()

    title_file = output_dir / "My Manga Name" / "Titel.txt"
    list_file = output_dir / "My Manga Name" / "List.txt"

    title_content = title_file.read_text(encoding="utf-8")
    assert "Название тайтла (RU - ALT): My Manga Name - Alt Name" in title_content
    assert "Автор тайтла: Author Artist" in title_content
    assert "Количество глав: 12" in title_content
    assert "Ресурс: mangalib.me + https://mangalib.me/ru/manga/test-title" in title_content

    assert list_file.read_text(encoding="utf-8") == "LIST RESULT\n"

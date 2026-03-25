from __future__ import annotations

import os
import shutil
import zipfile
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse

from PIL import Image

from .api_client import ApiClient
from .exceptions import ApiError, ExportError
from .models import ChapterItem, MangaInfo, PageItem
from .utils import ensure_dir, sanitize_filename

CHAPTER_MAX_ATTEMPTS = 4
_PROGRESS_WIDTH = 28


@dataclass
class ChapterFailure:
    chapter: ChapterItem | None
    reason: str
    stage: str
    attempts: int
    exhausted_retries: bool = False


@dataclass
class DownloadReport:
    created: list[Path]
    total_requested: int
    downloaded_completed: int
    downloaded_failed: int
    converted_completed: int
    converted_failed: int
    failed_chapters: list[ChapterFailure]
    manga_dir: Path | None = None

    @property
    def retry_exhausted(self) -> list[ChapterFailure]:
        return [item for item in self.download_failures if item.exhausted_retries]

    @property
    def download_failures(self) -> list[ChapterFailure]:
        return [item for item in self.failed_chapters if item.stage == "download"]

    @property
    def conversion_failures(self) -> list[ChapterFailure]:
        return [item for item in self.failed_chapters if item.stage == "convert"]

    @property
    def failed(self) -> int:
        return len(self.failed_chapters)


@dataclass
class _DownloadedChapter:
    chapter: ChapterItem
    chapter_dir: Path
    image_files: list[Path]
    label: str


def _guess_ext(page: PageItem) -> str:
    ext = os.path.splitext(page.image)[1].lower()
    if ext in {".jpg", ".jpeg", ".png", ".webp"}:
        return ext
    return ".jpg"


def _compose_page_url(download_host: str, page_url: str) -> str:
    if page_url.startswith("http://") or page_url.startswith("https://"):
        return page_url
    if page_url.startswith("//"):
        return f"{download_host}{page_url}"
    if page_url.startswith("/"):
        return f"{download_host}{page_url}"
    return f"{download_host}/{page_url}"


class MangaDownloader:
    def __init__(
        self,
        client: ApiClient,
        output_dir: Path,
        completed_dir: Path,
        referer_base: str,
        image_host_override: str = "",
        branch_strategy: str = "first",
        parallel_pages: int = 3,
    ) -> None:
        self.client = client
        self.output_dir = output_dir
        self.completed_dir = completed_dir
        self.referer_base = referer_base
        self.image_host_override = image_host_override.rstrip("/")
        self.branch_strategy = branch_strategy
        self.parallel_pages = max(parallel_pages, 1)
        self._last_status_line_len = 0

    def _print_inline_status(self, text: str, *, done: bool = False) -> None:
        padding = " " * max(0, self._last_status_line_len - len(text))
        end = "\n" if done else ""
        print(f"\r{text}{padding}", end=end, flush=True)
        self._last_status_line_len = 0 if done else len(text)

    def fetch_manga_and_chapters(self, slug_url: str) -> tuple[MangaInfo, list[ChapterItem]]:
        manga = self.client.get_manga(slug_url)
        chapters = self.client.get_chapters(slug_url, manga_id=manga.id)
        return manga, chapters

    def _pick_branch_id(self, chapter: ChapterItem) -> int | None:
        if not chapter.branches:
            return None
        if self.branch_strategy == "last":
            return chapter.branches[-1].branch_id
        return chapter.branches[0].branch_id

    def _download_pages(
        self,
        pages: list[PageItem],
        chapter_dir: Path,
        download_host: str,
        progress_callback: Callable[[int, int], None] | None = None,
    ) -> list[Path]:
        ensure_dir(chapter_dir)

        tasks = []
        ordered_output: list[Path] = []
        for i, page in enumerate(pages, start=1):
            ext = _guess_ext(page)
            file_path = chapter_dir / f"{i:04d}{ext}"
            ordered_output.append(file_path)
            url = _compose_page_url(download_host, page.url)
            tasks.append((url, file_path))

        with ThreadPoolExecutor(max_workers=self.parallel_pages) as executor:
            futures = [
                executor.submit(self.client.download_file, url, path, self.referer_base)
                for url, path in tasks
            ]
            completed = 0
            total = len(tasks)
            if progress_callback is not None:
                progress_callback(completed, total)
            for future in as_completed(futures):
                future.result()
                completed += 1
                if progress_callback is not None:
                    progress_callback(completed, total)

        return ordered_output

    def _export_cbz(self, image_files: list[Path], output_path: Path) -> Path:
        ensure_dir(output_path.parent)
        with zipfile.ZipFile(output_path, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
            for image in image_files:
                zf.write(image, arcname=image.name)
        return output_path

    def _export_pdf(self, image_files: list[Path], output_path: Path) -> Path:
        ensure_dir(output_path.parent)
        images: list[Image.Image] = []
        try:
            for file_path in image_files:
                with Image.open(file_path) as source:
                    if source.mode == "RGB":
                        prepared = source.copy()
                    else:
                        prepared = source.convert("RGB")
                images.append(prepared)
            if not images:
                raise ExportError("Невозможно создать PDF: пустой список страниц.")
            first, rest = images[0], images[1:]
            first.save(output_path, save_all=True, append_images=rest)
            return output_path
        finally:
            for img in images:
                img.close()

    def _chapter_ref(self, chapter: ChapterItem) -> str:
        return chapter.number or str(chapter.item_number)

    def _manga_title(self, manga: MangaInfo) -> str:
        title = (manga.rus_name or manga.name).strip()
        return title or "untitled"

    def _manga_folder_name(self, manga: MangaInfo) -> str:
        return sanitize_filename(self._manga_title(manga), max_len=120)

    def _chapter_output_label(self, manga_title: str, chapter: ChapterItem) -> str:
        chapter_number = chapter.number.strip() or str(chapter.item_number)
        parts = [
            sanitize_filename(str(chapter.item_number), max_len=12),
            sanitize_filename(manga_title, max_len=70),
            sanitize_filename(chapter_number, max_len=20),
        ]
        chapter_name = chapter.name.strip()
        if chapter_name:
            parts.append(sanitize_filename(chapter_name, max_len=70))
        return " - ".join(parts)

    def _manga_alt_title(self, manga: MangaInfo) -> str:
        main_title = self._manga_title(manga)
        if manga.alt_names:
            for alt in manga.alt_names:
                alt_clean = alt.strip()
                if alt_clean and alt_clean != main_title:
                    return alt_clean
        eng = manga.eng_name.strip()
        if eng and eng != main_title:
            return eng
        return "-"

    def _manga_author_line(self, manga: MangaInfo) -> str:
        authors = [name.strip() for name in manga.authors if name.strip()]
        artists = [name.strip() for name in manga.artists if name.strip()]

        if not authors and not artists:
            return "Не указан"

        if authors and artists:
            if set(authors) == set(artists):
                return ", ".join(authors)
            return f"Автор: {', '.join(authors)}; Художник: {', '.join(artists)}"

        return ", ".join(authors or artists)

    def _title_text(
        self,
        manga: MangaInfo,
        total_chapters: int,
        source_url: str,
    ) -> str:
        source_host = urlparse(source_url).netloc or urlparse(self.referer_base).netloc or "unknown"
        title = self._manga_title(manga)
        alt_title = self._manga_alt_title(manga)
        author_line = self._manga_author_line(manga)
        lines = [
            f"Название тайтла (RU - ALT): {title} - {alt_title}",
            f"Автор тайтла: {author_line}",
            f"Количество глав: {total_chapters}",
            f"Ресурс: {source_host} + {source_url or '-'}",
        ]
        return "\n".join(lines) + "\n"

    def _write_text_file(self, target_path: Path, content: str) -> Path:
        ensure_dir(target_path.parent)
        target_path.write_text(content, encoding="utf-8")
        return target_path

    def _write_metadata_files(
        self,
        target_dirs: list[Path],
        manga: MangaInfo,
        total_chapters: int,
        source_url: str,
        list_output: str,
    ) -> list[Path]:
        unique_dirs: list[Path] = []
        for directory in target_dirs:
            if directory in unique_dirs:
                continue
            unique_dirs.append(directory)

        created_files: list[Path] = []
        title_text = self._title_text(manga=manga, total_chapters=total_chapters, source_url=source_url)
        list_text = list_output if list_output.endswith("\n") else f"{list_output}\n"

        for directory in unique_dirs:
            created_files.append(self._write_text_file(directory / "Titel.txt", title_text))
            created_files.append(self._write_text_file(directory / "List.txt", list_text))

        return created_files

    def _progress_bar(self, done: int, total: int) -> str:
        if total <= 0:
            return f"[{'-' * _PROGRESS_WIDTH}]"
        ratio = done / total
        filled = min(_PROGRESS_WIDTH, int(ratio * _PROGRESS_WIDTH))
        return f"[{'#' * filled}{'-' * (_PROGRESS_WIDTH - filled)}]"

    def _print_progress(self, stage: str, total: int, completed: int, failed: int) -> None:
        done = completed + failed
        bar = self._progress_bar(done, total)
        text = f"{stage}: {bar} {done}/{total} | Completed: {completed} | Failed: {failed}"
        self._print_inline_status(text, done=done >= total)

    def _print_page_progress(self, chapter_ref: str, done: int, total: int) -> None:
        bar = self._progress_bar(done, total)
        text = f"  Глава {chapter_ref}: {bar} {done}/{total} страниц"
        self._print_inline_status(text, done=done >= total)

    def _clear_chapter_dir(self, chapter_dir: Path) -> None:
        if chapter_dir.exists():
            shutil.rmtree(chapter_dir, ignore_errors=True)

    def _dedupe_formats(self, output_formats: list[str]) -> list[str]:
        deduped: list[str] = []
        for fmt in output_formats:
            if fmt not in deduped:
                deduped.append(fmt)
        return deduped

    def _export_cbz_all_in_one(
        self,
        downloaded_chapters: list[_DownloadedChapter],
        output_path: Path,
    ) -> Path:
        ensure_dir(output_path.parent)
        with zipfile.ZipFile(output_path, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
            for downloaded in downloaded_chapters:
                for image in downloaded.image_files:
                    zf.write(image, arcname=f"{downloaded.label}/{image.name}")
        return output_path

    def _remove_empty_dirs(self, root: Path) -> None:
        if not root.exists():
            return
        for current, subdirs, files in os.walk(root, topdown=False):
            if subdirs or files:
                continue
            Path(current).rmdir()

    def _move_completed_cbz_files(self, manga_dir: Path, cbz_files: list[Path]) -> dict[Path, Path]:
        existing_files = [path for path in cbz_files if path.exists()]
        if not existing_files:
            return {}

        target_dir = ensure_dir(self.completed_dir / manga_dir.name)
        moved_map: dict[Path, Path] = {}
        for source_path in existing_files:
            target_path = target_dir / source_path.name
            if target_path.exists():
                target_path.unlink()
            shutil.move(str(source_path), str(target_path))
            moved_map[source_path] = target_path

        self._remove_empty_dirs(manga_dir)
        return moved_map

    def _download_single_chapter(
        self,
        manga: MangaInfo,
        manga_title: str,
        chapter: ChapterItem,
        chapter_dir: Path,
        download_host: str,
    ) -> _DownloadedChapter:
        branch_id = self._pick_branch_id(chapter)
        details = self.client.get_chapter(
            slug_url=manga.slug_url,
            volume=chapter.volume,
            number=chapter.number,
            branch_id=branch_id,
            manga_id=manga.id,
        )
        if not details.pages:
            raise ApiError(f"Глава item_number={chapter.item_number} не содержит страниц для скачивания.")

        chapter_ref = self._chapter_ref(chapter)
        image_files = self._download_pages(
            details.pages,
            chapter_dir,
            download_host,
            progress_callback=lambda done, total: self._print_page_progress(chapter_ref, done, total),
        )
        label = self._chapter_output_label(manga_title, chapter)
        return _DownloadedChapter(
            chapter=chapter,
            chapter_dir=chapter_dir,
            image_files=image_files,
            label=label,
        )

    def _format_error(self, exc: Exception) -> str:
        message = str(exc).strip()
        if message:
            return message
        return exc.__class__.__name__

    def download(
        self,
        manga: MangaInfo,
        chapters: list[ChapterItem],
        output_formats: list[str],
        keep_pages: bool,
        source_url: str = "",
        total_chapters: int | None = None,
        list_output: str = "",
    ) -> DownloadReport:
        if not chapters:
            raise ApiError("Нет выбранных глав для скачивания.")
        if not output_formats:
            raise ExportError("Не выбран ни один формат сохранения.")

        formats = self._dedupe_formats(output_formats)
        supported_formats = {"folder", "cbz", "pdf", "cbz-all-in-one"}
        unsupported = [fmt for fmt in formats if fmt not in supported_formats]
        if unsupported:
            bad = ", ".join(unsupported)
            raise ExportError(f"Неподдерживаемый формат: {bad}")

        manga_title = self._manga_title(manga)
        manga_dir = ensure_dir(self.output_dir / self._manga_folder_name(manga))
        pages_root = ensure_dir(manga_dir / "pages")
        export_roots = {
            fmt: ensure_dir(manga_dir / fmt)
            for fmt in formats
            if fmt != "folder"
        }

        download_host = self.image_host_override or self.client.get_download_server(manga.site)
        total_requested = len(chapters)
        created: list[Path] = []
        created_cbz: list[Path] = []
        failed_chapters: list[ChapterFailure] = []
        downloaded_chapters: list[_DownloadedChapter] = []

        print(f"Стадия 1/2: скачивание глав (до {CHAPTER_MAX_ATTEMPTS} попыток на главу)")
        download_completed = 0
        download_failed = 0
        self._print_progress("Скачивание", total_requested, download_completed, download_failed)

        for chapter in chapters:
            label = self._chapter_output_label(manga_title, chapter)
            chapter_dir = pages_root / label
            chapter_ref = self._chapter_ref(chapter)
            last_error: Exception | None = None

            for attempt in range(1, CHAPTER_MAX_ATTEMPTS + 1):
                self._clear_chapter_dir(chapter_dir)
                try:
                    downloaded = self._download_single_chapter(
                        manga=manga,
                        manga_title=manga_title,
                        chapter=chapter,
                        chapter_dir=chapter_dir,
                        download_host=download_host,
                    )
                    downloaded_chapters.append(downloaded)
                    download_completed += 1
                    break
                except Exception as exc:
                    last_error = exc
                    self._clear_chapter_dir(chapter_dir)
                    if attempt < CHAPTER_MAX_ATTEMPTS:
                        print(
                            f"\nГлава {chapter_ref}: ошибка на попытке {attempt}/{CHAPTER_MAX_ATTEMPTS} - "
                            f"{self._format_error(exc)}"
                        )
            else:
                reason = self._format_error(last_error) if last_error else "Неизвестная ошибка"
                download_failed += 1
                failed_chapters.append(
                    ChapterFailure(
                        chapter=chapter,
                        reason=reason,
                        stage="download",
                        attempts=CHAPTER_MAX_ATTEMPTS,
                        exhausted_retries=True,
                    )
                )

            self._print_progress("Скачивание", total_requested, download_completed, download_failed)

        requested_formats = ", ".join(formats)
        print(f"Стадия 2/2: преобразование глав в форматы [{requested_formats}]")
        per_chapter_formats = [fmt for fmt in formats if fmt in {"folder", "cbz", "pdf"}]
        include_all_in_one = "cbz-all-in-one" in formats

        convert_total = len(downloaded_chapters) * len(per_chapter_formats)
        if include_all_in_one and downloaded_chapters:
            convert_total += 1
        convert_completed = 0
        convert_failed = 0
        self._print_progress("Преобразование", convert_total, convert_completed, convert_failed)

        keep_pages_for_export = keep_pages or "folder" in formats

        for downloaded in downloaded_chapters:
            chapter = downloaded.chapter
            chapter_ref = self._chapter_ref(chapter)
            for fmt in per_chapter_formats:
                try:
                    if fmt == "folder":
                        created.append(downloaded.chapter_dir)
                    elif fmt == "cbz":
                        out_file = self._export_cbz(
                            downloaded.image_files,
                            export_roots[fmt] / f"{downloaded.label}.cbz",
                        )
                        created.append(out_file)
                        created_cbz.append(out_file)
                    elif fmt == "pdf":
                        out_file = self._export_pdf(
                            downloaded.image_files,
                            export_roots[fmt] / f"{downloaded.label}.pdf",
                        )
                        created.append(out_file)

                    convert_completed += 1
                except Exception as exc:
                    convert_failed += 1
                    failed_chapters.append(
                        ChapterFailure(
                            chapter=chapter,
                            reason=f"{fmt}: {self._format_error(exc)}",
                            stage="convert",
                            attempts=1,
                            exhausted_retries=False,
                        )
                    )
                    print(f"\nГлава {chapter_ref}: ошибка преобразования ({fmt}) - {self._format_error(exc)}")

                self._print_progress("Преобразование", convert_total, convert_completed, convert_failed)

            if not keep_pages_for_export and not include_all_in_one:
                self._clear_chapter_dir(downloaded.chapter_dir)

        if include_all_in_one and downloaded_chapters:
            all_in_one_name = sanitize_filename(manga_title, max_len=120)
            try:
                all_in_one_file = self._export_cbz_all_in_one(
                    downloaded_chapters,
                    export_roots["cbz-all-in-one"] / f"{all_in_one_name}.cbz",
                )
                created.append(all_in_one_file)
                created_cbz.append(all_in_one_file)
                convert_completed += 1
            except Exception as exc:
                convert_failed += 1
                failed_chapters.append(
                    ChapterFailure(
                        chapter=None,
                        reason=f"cbz-all-in-one: {self._format_error(exc)}",
                        stage="convert",
                        attempts=1,
                        exhausted_retries=False,
                    )
                )
                print(f"\nОшибка создания cbz-all-in-one: {self._format_error(exc)}")

            self._print_progress("Преобразование", convert_total, convert_completed, convert_failed)

        if include_all_in_one and not keep_pages_for_export:
            for downloaded in downloaded_chapters:
                self._clear_chapter_dir(downloaded.chapter_dir)

        moved_cbz: dict[Path, Path] = {}
        if created_cbz and not failed_chapters:
            moved_cbz = self._move_completed_cbz_files(manga_dir, created_cbz)
            if moved_cbz:
                created = [moved_cbz.get(item, item) for item in created]

        metadata_dirs: list[Path] = []
        if manga_dir.exists():
            metadata_dirs.append(manga_dir)
        if moved_cbz:
            moved_target_dir = next(iter(moved_cbz.values())).parent
            metadata_dirs.append(moved_target_dir)

        chapter_count = total_chapters if total_chapters is not None else len(chapters)
        if not list_output.strip():
            list_output = (
                f"Манга: {manga_title} ({manga.slug_url})\n"
                f"Глав: {chapter_count}\n"
                "item_number | том | глава | название | веток\n"
            )
            for item in chapters:
                list_output += (
                    f"{item.item_number:>11} | {item.volume:<3} | {item.number:<6} | "
                    f"{(item.name or '-')} | {len(item.branches)}\n"
                )

        metadata_files = self._write_metadata_files(
            target_dirs=metadata_dirs or [manga_dir],
            manga=manga,
            total_chapters=chapter_count,
            source_url=source_url,
            list_output=list_output,
        )
        created.extend(metadata_files)

        report_dir: Path | None = None
        if moved_cbz:
            report_dir = next(iter(moved_cbz.values())).parent
        elif manga_dir.exists():
            report_dir = manga_dir

        return DownloadReport(
            created=created,
            total_requested=total_requested,
            downloaded_completed=download_completed,
            downloaded_failed=download_failed,
            converted_completed=convert_completed,
            converted_failed=convert_failed,
            failed_chapters=failed_chapters,
            manga_dir=report_dir,
        )

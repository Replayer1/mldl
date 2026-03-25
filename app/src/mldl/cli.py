from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from textwrap import dedent

from .api_client import ApiClient
from .chapter_selector import select_chapters
from .config import load_config
from .downloader import CHAPTER_MAX_ATTEMPTS, DownloadReport, MangaDownloader
from .exceptions import (
    ApiError,
    BlockedByProtectionError,
    ChapterSelectionError,
    InvalidMangaUrlError,
    MLDLError,
)
from .url_parser import parse_manga_url

_CACHE_DIR = Path("cache")
_DOWNLOADS_DIR = Path("downloads")
_SUPPORTED_FORMATS = ["folder", "cbz", "pdf", "cbz-all-in-one"]


class _HelpFormatter(argparse.ArgumentDefaultsHelpFormatter, argparse.RawTextHelpFormatter):
    pass


def _add_request_options(command: argparse.ArgumentParser) -> None:
    command.add_argument(
        "--delay-ms",
        type=int,
        help="Минимальная задержка между запросами в миллисекундах",
    )
    command.add_argument(
        "--max-retries",
        type=int,
        help="Количество повторов при сетевых/временных ошибках",
    )
    command.add_argument(
        "--timeout-ms",
        type=int,
        help="Таймаут одного HTTP-запроса в миллисекундах",
    )
    command.add_argument(
        "--auth-token",
        help="Bearer-токен авторизации (перекрывает MANGALIB_AUTHORIZATION)",
    )


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="mldl",
        formatter_class=_HelpFormatter,
        description=dedent(
            """
            CLI для скачивания манги с MangaLib-совместимых сайтов и web.usagi.one.

            Запуск через лаунчер:
              mldl <команда> [параметры]

            Быстрый старт:
              mldl list "<URL_манги>"
              mldl download "<URL_манги>" --all --format cbz

            Для подробностей по команде:
              mldl <команда> -h
            """
        ),
        epilog=dedent(
            """
            Примеры:
              mldl list "https://mangalib.me/ru/manga/18743--slug?ui=78663"
              mldl download "https://mangalib.me/ru/manga/18743--slug?ui=78663" --chapter 1
              mldl download "https://mangalib.me/ru/manga/18743--slug?ui=78663" --range 10-25 --format folder
            """
        ),
    )
    sub = parser.add_subparsers(
        dest="command",
        required=True,
        title="Команды",
        metavar="{list,download}",
        help="Доступные команды (подробнее: mldl <команда> -h)",
    )

    list_cmd = sub.add_parser(
        "list",
        formatter_class=_HelpFormatter,
        help="Показать список глав",
        description="Показывает главы с item_number для выбора перед скачиванием.",
        epilog='Пример: mldl list "https://mangalib.me/ru/manga/18743--slug?ui=78663" --json',
    )
    list_cmd.add_argument(
        "url",
        metavar="URL",
        help="Прямая ссылка на тайтл (mangalib.me/.../manga/... или web.usagi.one/{slug})",
    )
    list_cmd.add_argument("--json", action="store_true", help="Вывести результат в JSON")
    _add_request_options(list_cmd)

    dl_cmd = sub.add_parser(
        "download",
        formatter_class=_HelpFormatter,
        help="Скачать главы",
        description=(
            "Скачивает выбранные главы в folder/cbz/pdf/cbz-all-in-one. "
            "Промежуточные файлы сохраняются в cache/, успешные cbz переносятся в downloads/."
        ),
        epilog=dedent(
            """
            Примеры:
              mldl download "<URL>" --chapter 15
              mldl download "<URL>" --range 10-25 --format folder
              mldl download "<URL>" --all --format cbz pdf
              mldl download "<URL>" --all --format cbz-all-in-one
            """
        ),
    )
    dl_cmd.add_argument(
        "url",
        metavar="URL",
        help="Прямая ссылка на тайтл (mangalib.me/.../manga/... или web.usagi.one/{slug})",
    )
    mode = dl_cmd.add_mutually_exclusive_group(required=True)
    mode.add_argument("--chapter", type=int, metavar="N", help="Скачать одну главу по item_number")
    mode.add_argument(
        "--range",
        dest="range_expr",
        metavar="A-B",
        help="Скачать диапазон item_number (пример: 10-25)",
    )
    mode.add_argument("--all", action="store_true", help="Скачать все главы")

    dl_cmd.add_argument(
        "--format",
        dest="formats",
        nargs="+",
        choices=_SUPPORTED_FORMATS,
        default=["cbz"],
        metavar="FORMAT",
        help=(
            "Один или несколько форматов: folder, cbz, pdf, cbz-all-in-one "
            "(пример: --format cbz pdf)"
        ),
    )
    dl_cmd.add_argument(
        "--branch",
        choices=["first", "last"],
        default="first",
        help="Какую ветку перевода брать, если их несколько",
    )
    dl_cmd.add_argument(
        "--parallel-pages",
        type=int,
        default=3,
        metavar="N",
        help="Сколько страниц главы качать параллельно",
    )
    dl_cmd.add_argument(
        "--keep-pages",
        action="store_true",
        help="Не удалять исходные картинки после сборки cbz/pdf/cbz-all-in-one",
    )
    _add_request_options(dl_cmd)
    dl_cmd.add_argument(
        "--image-host",
        metavar="HOST",
        help="Принудительно использовать конкретный хост изображений (перекрывает constants)",
    )
    return parser


def _build_client(args: argparse.Namespace, site_id: int, referer_base: str) -> ApiClient:
    cfg = load_config()
    alt_api_base = f"{referer_base.rstrip('/')}/api"
    authorization = args.auth_token if args.auth_token else cfg.authorization
    return ApiClient(
        api_base=cfg.api_base,
        site_id=site_id,
        alt_api_base=alt_api_base,
        timeout_ms=args.timeout_ms if args.timeout_ms is not None else cfg.timeout_ms,
        max_retries=args.max_retries if args.max_retries is not None else cfg.max_retries,
        request_delay_ms=args.delay_ms if args.delay_ms is not None else cfg.request_delay_ms,
        user_agent=cfg.user_agent,
        cookies=cfg.cookies,
        authorization=authorization,
        referer_base=referer_base,
        use_cloudscraper=cfg.use_cloudscraper,
    )


def _format_list_output(manga, chapters) -> str:
    lines = [
        f"Манга: {manga.rus_name or manga.name} ({manga.slug_url})",
        f"Глав: {len(chapters)}",
    ]
    if not chapters:
        lines.append(
            "Примечание: API не вернуло список глав. "
            "Если на сайте главы есть, добавьте MANGALIB_COOKIES в .env и повторите."
        )
    lines.append("item_number | том | глава | название | веток")
    for ch in chapters:
        lines.append(
            f"{ch.item_number:>11} | {ch.volume:<3} | {ch.number:<6} | "
            f"{(ch.name or '-')} | {len(ch.branches)}"
        )
    return "\n".join(lines) + "\n"


def _run_list(args: argparse.Namespace) -> int:
    parsed = parse_manga_url(args.url)
    client = _build_client(args, parsed.site_id, parsed.referer_base)
    manga = client.get_manga(parsed.slug_url)
    chapters = client.get_chapters(parsed.slug_url, manga_id=manga.id)

    if args.json:
        data = {
            "manga": {
                "id": manga.id,
                "slug": manga.slug,
                "slug_url": manga.slug_url,
                "name": manga.name,
                "rus_name": manga.rus_name,
                "eng_name": manga.eng_name,
            },
            "chapters": [
                {
                    "id": ch.id,
                    "item_number": ch.item_number,
                    "volume": ch.volume,
                    "number": ch.number,
                    "name": ch.name,
                    "branches": [
                        {"id": br.id, "branch_id": br.branch_id} for br in ch.branches
                    ],
                }
                for ch in chapters
            ],
        }
        print(json.dumps(data, ensure_ascii=False, indent=2))
        return 0

    print(_format_list_output(manga, chapters), end="")
    return 0


def _run_download(args: argparse.Namespace) -> int:
    parsed = parse_manga_url(args.url)
    client = _build_client(args, parsed.site_id, parsed.referer_base)
    cfg = load_config()

    image_host = args.image_host if args.image_host else cfg.image_host_override
    downloader = MangaDownloader(
        client=client,
        output_dir=_CACHE_DIR,
        completed_dir=_DOWNLOADS_DIR,
        referer_base=parsed.referer_base,
        image_host_override=image_host,
        branch_strategy=args.branch,
        parallel_pages=args.parallel_pages,
    )

    manga, chapters = downloader.fetch_manga_and_chapters(parsed.slug_url)
    if not chapters:
        raise ChapterSelectionError(
            "API не вернуло список глав для этого тайтла. "
            "Если на сайте главы доступны, добавьте MANGALIB_COOKIES в .env и повторите."
        )
    selected = select_chapters(chapters, args.chapter, args.range_expr, args.all)

    print(f"Манга: {manga.rus_name or manga.name} ({manga.slug_url})")
    print(f"Выбрано глав: {len(selected)}")

    report = downloader.download(
        manga=manga,
        chapters=selected,
        output_formats=args.formats,
        keep_pages=args.keep_pages,
        source_url=args.url,
        total_chapters=len(chapters),
        list_output=_format_list_output(manga, chapters),
    )

    _print_download_report(report)
    return 0 if report.failed == 0 else 7


def _print_download_report(report: DownloadReport) -> None:
    def _failure_target(failure) -> str:
        if failure.chapter is None:
            return "Общая операция"
        chapter_ref = failure.chapter.number or str(failure.chapter.item_number)
        return f"Глава {chapter_ref}"

    print("Итоговый отчет:")
    print(f"- Запрошено глав: {report.total_requested}")
    print(f"- Успешно скачано: {report.downloaded_completed}")
    print(f"- Не удалось скачать: {report.downloaded_failed}")
    print(f"- Успешно преобразовано: {report.converted_completed}")
    print(f"- Ошибки преобразования: {report.converted_failed}")

    if report.download_failures:
        print("Не скачанные главы:")
        for failure in report.download_failures:
            print(f"- {_failure_target(failure)} — ({failure.reason})")

    if report.conversion_failures:
        print("Главы с ошибками преобразования:")
        for failure in report.conversion_failures:
            print(f"- {_failure_target(failure)} — ({failure.reason})")

    if report.retry_exhausted:
        print(f"Не скачаны после всех {CHAPTER_MAX_ATTEMPTS} попыток:")
        for failure in report.retry_exhausted:
            print(f"- {_failure_target(failure)} — ({failure.reason})")

    if report.created:
        print("Созданные файлы:")
        for item in report.created:
            print(f"- {item}")


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)

    try:
        if args.command == "list":
            return _run_list(args)
        if args.command == "download":
            return _run_download(args)
        parser.print_help()
        return 1
    except InvalidMangaUrlError as exc:
        print(f"Ошибка URL: {exc}", file=sys.stderr)
        return 2
    except ChapterSelectionError as exc:
        print(f"Ошибка выбора глав: {exc}", file=sys.stderr)
        return 3
    except BlockedByProtectionError as exc:
        print(f"Блокировка запросов: {exc}", file=sys.stderr)
        return 4
    except ApiError as exc:
        print(f"Ошибка API: {exc}", file=sys.stderr)
        return 5
    except MLDLError as exc:
        print(f"Ошибка: {exc}", file=sys.stderr)
        return 6
    except KeyboardInterrupt:
        print("Прервано пользователем.", file=sys.stderr)
        return 130


if __name__ == "__main__":
    raise SystemExit(main())

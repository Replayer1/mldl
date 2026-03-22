from __future__ import annotations

import argparse
from pathlib import Path
from typing import cast

from mldl import cli
from mldl.config import AppConfig
from mldl.downloader import ChapterFailure, DownloadReport
from mldl.models import ChapterItem


class _CapturingClient:
    def __init__(self, **kwargs) -> None:
        self.kwargs = kwargs


def test_build_client_uses_zero_timeout_override(monkeypatch) -> None:
    monkeypatch.setattr(
        cli,
        "load_config",
        lambda: AppConfig(
            api_base="https://api.example",
            cookies="",
            authorization="",
            image_host_override="",
            request_delay_ms=350,
            max_retries=4,
            timeout_ms=25000,
            user_agent="ua",
            use_cloudscraper=False,
        ),
    )
    monkeypatch.setattr(cli, "ApiClient", _CapturingClient)

    args = argparse.Namespace(timeout_ms=0, max_retries=None, delay_ms=None, auth_token=None)

    built = cast(_CapturingClient, cli._build_client(args, site_id=1, referer_base="https://mangalib.me/"))

    assert built.kwargs["timeout_ms"] == 0
    assert built.kwargs["authorization"] == ""


def test_print_download_report_uses_attempt_constant(monkeypatch, capsys) -> None:
    monkeypatch.setattr(cli, "CHAPTER_MAX_ATTEMPTS", 9)

    chapter = ChapterItem(
        id=1,
        item_number=1,
        volume="1",
        number="1",
        name="",
        branches=[],
    )
    report = DownloadReport(
        created=[Path("downloads/result.cbz")],
        total_requested=1,
        downloaded_completed=0,
        downloaded_failed=1,
        converted_completed=0,
        converted_failed=0,
        failed_chapters=[
            ChapterFailure(
                chapter=chapter,
                reason="network",
                stage="download",
                attempts=9,
                exhausted_retries=True,
            )
        ],
    )

    cli._print_download_report(report)
    captured = capsys.readouterr().out

    assert "9" in captured
    assert "4 попыток" not in captured

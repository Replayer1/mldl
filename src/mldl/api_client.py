from __future__ import annotations

import json
import random
import threading
import time
from pathlib import Path
from typing import Any

import requests

from .exceptions import ApiError, BlockedByProtectionError, NotFoundError
from .models import ChapterBranch, ChapterDetails, ChapterItem, MangaInfo, PageItem


class ApiClient:
    def __init__(
        self,
        api_base: str,
        site_id: int,
        timeout_ms: int,
        max_retries: int,
        request_delay_ms: int,
        user_agent: str,
        cookies: str = "",
    ) -> None:
        self.api_base = api_base.rstrip("/")
        self.site_id = site_id
        self.timeout = max(timeout_ms / 1000.0, 1.0)
        self.max_retries = max(max_retries, 0)
        self.min_delay = max(request_delay_ms / 1000.0, 0.0)

        self.session = requests.Session()
        self.session.headers.update(
            {
                "Site-Id": str(site_id),
                "Accept": "application/json",
                "User-Agent": user_agent,
            }
        )
        if cookies:
            self.session.headers["Cookie"] = cookies

        self._rate_lock = threading.Lock()
        self._last_request_ts = 0.0

    def _wait_rate_limit(self) -> None:
        if self.min_delay <= 0:
            return
        with self._rate_lock:
            now = time.monotonic()
            elapsed = now - self._last_request_ts
            sleep_for = self.min_delay - elapsed
            if sleep_for > 0:
                time.sleep(sleep_for)
            self._last_request_ts = time.monotonic()

    def _request_json(
        self,
        method: str,
        path: str,
        params: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        url = f"{self.api_base}{path}"
        attempt = 0
        last_error: Exception | None = None

        while attempt <= self.max_retries:
            try:
                self._wait_rate_limit()
                resp = self.session.request(method, url, params=params, timeout=self.timeout)
            except requests.RequestException as exc:
                last_error = exc
                if attempt == self.max_retries:
                    raise ApiError(f"Ошибка сети при запросе {url}: {exc}") from exc
                self._sleep_backoff(attempt)
                attempt += 1
                continue

            if resp.status_code == 404:
                raise NotFoundError(f"Ресурс не найден: {path}")
            if resp.status_code in (403, 1020):
                raise BlockedByProtectionError(
                    "Запрос заблокирован (403/1020). Попробуйте уменьшить скорость, "
                    "передать cookies и использовать корректный Referer/User-Agent."
                )
            if resp.status_code == 429 or resp.status_code >= 500:
                if attempt == self.max_retries:
                    raise ApiError(f"API вернул HTTP {resp.status_code} для {path}")
                self._sleep_backoff(attempt)
                attempt += 1
                continue
            if resp.status_code >= 400:
                body = resp.text[:300]
                raise ApiError(f"API вернул HTTP {resp.status_code} для {path}: {body}")

            try:
                payload = resp.json()
            except json.JSONDecodeError as exc:
                raise ApiError(f"Некорректный JSON в ответе {path}") from exc

            data = payload.get("data")
            if isinstance(data, dict) and "toast" in data:
                message = data.get("toast", {}).get("message", "Unknown API error")
                if str(message).lower() == "not found":
                    raise NotFoundError(f"Ресурс не найден: {path}")
                raise ApiError(f"API error: {message}")
            return payload

        raise ApiError(f"Не удалось выполнить запрос {path}: {last_error}")

    def _sleep_backoff(self, attempt: int) -> None:
        base = 0.7 * (2**attempt)
        jitter = random.uniform(0.0, 0.25)
        time.sleep(base + jitter)

    def get_manga(self, slug_url: str) -> MangaInfo:
        payload = self._request_json("GET", f"/manga/{slug_url}")
        data = payload.get("data") or {}
        return MangaInfo(
            id=int(data.get("id", 0)),
            slug=str(data.get("slug", "")),
            slug_url=str(data.get("slug_url", slug_url)),
            name=str(data.get("name", "")),
            rus_name=str(data.get("rus_name", "")),
            eng_name=str(data.get("eng_name", "")),
            site=int(data.get("site", self.site_id)),
        )

    def get_chapters(self, slug_url: str) -> list[ChapterItem]:
        payload = self._request_json("GET", f"/manga/{slug_url}/chapters")
        data = payload.get("data") or []
        chapters: list[ChapterItem] = self._map_chapters(data)
        if chapters:
            chapters.sort(key=lambda ch: ch.item_number)
            return chapters

        fallback = self._discover_chapters_from_details(slug_url)
        if fallback:
            return fallback

        return []

    def _map_chapters(self, data: list[dict[str, Any]]) -> list[ChapterItem]:
        chapters: list[ChapterItem] = []
        for item in data:
            raw_branches = item.get("branches") or []
            branches = [
                ChapterBranch(
                    id=int(branch.get("id", 0)),
                    branch_id=(
                        int(branch["branch_id"])
                        if branch.get("branch_id") is not None
                        else None
                    ),
                )
                for branch in raw_branches
            ]

            chapters.append(
                ChapterItem(
                    id=int(item.get("id", 0)),
                    item_number=int(item.get("item_number") or 0),
                    volume=str(item.get("volume", "")),
                    number=str(item.get("number", "")),
                    name=str(item.get("name", "")),
                    branches=branches,
                )
            )
        chapters.sort(key=lambda ch: ch.item_number)
        return chapters

    def _probe_chapter_details(
        self,
        slug_url: str,
        volume: str,
        number: str,
    ) -> ChapterDetails | None:
        try:
            return self.get_chapter(
                slug_url=slug_url,
                volume=volume,
                number=number,
                branch_id=None,
            )
        except NotFoundError:
            return None
        except ApiError as exc:
            if "not found" in str(exc).lower():
                return None
            raise

    def _discover_chapters_from_details(self, slug_url: str) -> list[ChapterItem]:
        discovered: list[ChapterDetails] = []
        known_keys: set[tuple[str, str]] = set()

        def add_if_present(details: ChapterDetails | None) -> bool:
            if details is None or not details.pages:
                return False
            key = (str(details.volume), str(details.number))
            if key in known_keys:
                return False
            known_keys.add(key)
            discovered.append(details)
            return True

        has_any = False
        has_any |= add_if_present(self._probe_chapter_details(slug_url, volume="1", number="1"))
        has_any |= add_if_present(self._probe_chapter_details(slug_url, volume="1", number="0"))
        if not has_any:
            return []

        misses = 0
        for number in range(2, 401):
            details = self._probe_chapter_details(slug_url, volume="1", number=str(number))
            if add_if_present(details):
                misses = 0
                continue

            misses += 1
            if misses >= 8:
                break

        def num_key(raw: str) -> tuple[int, float | str]:
            value = raw.strip()
            try:
                return (0, float(value))
            except ValueError:
                return (1, value)

        discovered.sort(
            key=lambda item: (num_key(str(item.volume)), num_key(str(item.number)), int(item.id))
        )

        chapters: list[ChapterItem] = []
        for index, details in enumerate(discovered, start=1):
            branch_value = None if details.branch_id is None else int(details.branch_id)
            branches = []
            if branch_value is not None:
                branches.append(ChapterBranch(id=branch_value, branch_id=branch_value))

            chapters.append(
                ChapterItem(
                    id=int(details.id),
                    item_number=index,
                    volume=str(details.volume),
                    number=str(details.number),
                    name=str(details.name or ""),
                    branches=branches,
                )
            )

        return chapters

    def get_chapter(
        self,
        slug_url: str,
        volume: str,
        number: str,
        branch_id: int | None,
    ) -> ChapterDetails:
        params: dict[str, Any] = {"volume": volume, "number": number}
        if branch_id is not None:
            params["branch_id"] = branch_id

        payload = self._request_json("GET", f"/manga/{slug_url}/chapter", params=params)
        data = payload.get("data") or {}
        pages = [
            PageItem(
                slug=int(page.get("slug", 0)),
                image=str(page.get("image", "")),
                url=str(page.get("url", "")),
            )
            for page in (data.get("pages") or [])
        ]
        pages.sort(key=lambda p: p.slug)

        return ChapterDetails(
            id=int(data.get("id", 0)),
            volume=str(data.get("volume", volume)),
            number=str(data.get("number", number)),
            name=str(data.get("name", "")),
            branch_id=(int(data["branch_id"]) if data.get("branch_id") is not None else None),
            pages=pages,
        )

    def get_download_server(self, site_id: int) -> str:
        payload = self._request_json("GET", "/constants", params={"fields[]": "imageServers"})
        servers = (payload.get("data") or {}).get("imageServers", [])
        for item in servers:
            ids = item.get("site_ids") or []
            if item.get("id") == "download" and site_id in ids and item.get("url"):
                return str(item["url"]).rstrip("/")
        raise ApiError("Не удалось получить image server (download) из /constants.")

    def download_file(
        self,
        url: str,
        output_path: Path,
        referer: str,
        extra_headers: dict[str, str] | None = None,
    ) -> None:
        headers = {"Referer": referer}
        if extra_headers:
            headers.update(extra_headers)

        attempt = 0
        while attempt <= self.max_retries:
            try:
                self._wait_rate_limit()
                resp = self.session.get(url, headers=headers, timeout=self.timeout, stream=True)
            except requests.RequestException as exc:
                if attempt == self.max_retries:
                    raise ApiError(f"Ошибка сети при скачивании {url}: {exc}") from exc
                self._sleep_backoff(attempt)
                attempt += 1
                continue

            if resp.status_code in (403, 1020):
                if attempt == self.max_retries:
                    raise BlockedByProtectionError(
                        "Скачивание страниц заблокировано (403/1020). "
                        "Проверьте cookies/referer и снизьте скорость."
                    )
                self._sleep_backoff(attempt)
                attempt += 1
                continue

            if resp.status_code == 429 or resp.status_code >= 500:
                if attempt == self.max_retries:
                    raise ApiError(f"Сервер вернул HTTP {resp.status_code} для {url}")
                self._sleep_backoff(attempt)
                attempt += 1
                continue

            if resp.status_code >= 400:
                raise ApiError(f"Ошибка HTTP {resp.status_code} при скачивании {url}")

            tmp_path = output_path.with_suffix(output_path.suffix + ".part")
            with tmp_path.open("wb") as fh:
                for chunk in resp.iter_content(chunk_size=64 * 1024):
                    if chunk:
                        fh.write(chunk)
            tmp_path.replace(output_path)
            return

        raise ApiError(f"Не удалось скачать файл: {url}")

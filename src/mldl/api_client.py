from __future__ import annotations

import json
import importlib
import logging
import random
import threading
import time
from pathlib import Path
from typing import Any

import requests

from .exceptions import ApiError, BlockedByProtectionError, NotFoundError
from .models import ChapterBranch, ChapterDetails, ChapterItem, MangaInfo, PageItem

_DISCOVERY_MAX_PROBES = 80
_DISCOVERY_MAX_NUMBER = 200
_DISCOVERY_MAX_MISSES = 8

_LOG = logging.getLogger(__name__)

try:  # pragma: no cover - optional runtime dependency
    cloudscraper = importlib.import_module("cloudscraper")
except Exception:  # pragma: no cover - optional runtime dependency
    cloudscraper = None


class ApiClient:
    def __init__(
        self,
        api_base: str,
        site_id: int,
        alt_api_base: str,
        timeout_ms: int,
        max_retries: int,
        request_delay_ms: int,
        user_agent: str,
        cookies: str = "",
        authorization: str = "",
        referer_base: str = "",
        use_cloudscraper: bool = True,
    ) -> None:
        self.api_base = api_base.rstrip("/")
        self.alt_api_base = alt_api_base.rstrip("/")
        self.site_id = site_id
        self.timeout = max(timeout_ms / 1000.0, 1.0)
        self.max_retries = max(max_retries, 0)
        self.min_delay = max(request_delay_ms / 1000.0, 0.0)
        self.referer_base = referer_base or ""
        self.authorization = authorization.strip()
        self.cookies = cookies.strip()
        self.use_cloudscraper = use_cloudscraper

        self.sessions = self._build_sessions(user_agent=user_agent)

        self._rate_lock = threading.Lock()
        self._last_request_ts = 0.0

    def _build_base_headers(self, user_agent: str) -> dict[str, str]:
        headers = {
            "Site-Id": str(self.site_id),
            "Accept": "application/json",
            "User-Agent": user_agent,
        }
        if self.referer_base:
            headers["Referer"] = self.referer_base
            headers["Origin"] = self.referer_base.rstrip("/")
        if self.cookies:
            headers["Cookie"] = self.cookies
        if self.authorization:
            headers["Authorization"] = self.authorization
        return headers

    def _create_requests_session(self, user_agent: str) -> requests.Session:
        session = requests.Session()
        session.headers.update(self._build_base_headers(user_agent))
        return session

    def _create_cloudscraper_session(self, user_agent: str) -> requests.Session | None:
        if cloudscraper is None:
            return None
        session = cloudscraper.create_scraper(browser={"browser": "chrome", "platform": "linux"})
        session.headers.update(self._build_base_headers(user_agent))
        return session

    def _build_sessions(self, user_agent: str) -> list[requests.Session]:
        sessions: list[requests.Session] = [self._create_requests_session(user_agent)]
        if self.use_cloudscraper:
            scraper_session = self._create_cloudscraper_session(user_agent)
            if scraper_session is not None:
                sessions.append(scraper_session)
            else:
                _LOG.info("cloudscraper is not installed; using requests only.")
        return sessions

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
        return self._request_json_for_base(self.api_base, method, path, params)

    def _request_json_for_base(
        self,
        api_base: str,
        method: str,
        path: str,
        params: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        url = f"{api_base}{path}"
        attempt = 0
        last_error: Exception | None = None
        last_status: int | None = None
        saw_block = False

        while attempt <= self.max_retries:
            for session in self.sessions:
                try:
                    self._wait_rate_limit()
                    resp = session.request(method, url, params=params, timeout=self.timeout)
                except requests.RequestException as exc:
                    last_error = exc
                    continue

                status = resp.status_code
                if status == 404:
                    resp.close()
                    raise NotFoundError(f"Ресурс не найден: {path}")

                if status in (403, 1020):
                    saw_block = True
                    last_status = status
                    resp.close()
                    continue

                if status == 429 or status >= 500:
                    last_status = status
                    resp.close()
                    continue

                if status >= 400:
                    body = resp.text[:300]
                    resp.close()
                    raise ApiError(f"API вернул HTTP {status} для {path}: {body}")

                try:
                    payload = resp.json()
                except json.JSONDecodeError as exc:
                    raise ApiError(f"Некорректный JSON в ответе {path}") from exc
                finally:
                    resp.close()

                data = payload.get("data")
                if isinstance(data, dict) and "toast" in data:
                    message = data.get("toast", {}).get("message", "Unknown API error")
                    if str(message).lower() == "not found":
                        raise NotFoundError(f"Ресурс не найден: {path}")
                    raise ApiError(f"API error: {message}")
                return payload

            if attempt == self.max_retries:
                if saw_block:
                    raise BlockedByProtectionError(
                        "Запрос заблокирован (403/1020). Проверьте актуальные cookies/token, "
                        "снизьте скорость и попробуйте другой IP/VPN."
                    )
                if last_status is not None:
                    raise ApiError(f"API вернул HTTP {last_status} для {path}")
                if last_error is not None:
                    raise ApiError(f"Ошибка сети при запросе {url}: {last_error}") from last_error
                raise ApiError(f"Не удалось выполнить запрос {path}")

            self._sleep_backoff(attempt)
            attempt += 1

        raise ApiError(f"Не удалось выполнить запрос {path}: {last_error}")

    def _try_request_json_for_base(
        self,
        api_base: str,
        method: str,
        path: str,
        params: dict[str, Any] | None = None,
    ) -> dict[str, Any] | None:
        try:
            return self._request_json_for_base(api_base, method, path, params)
        except (ApiError, NotFoundError, BlockedByProtectionError):
            return None

    def _candidate_bases(self) -> list[str]:
        bases = [self.api_base]
        if self.alt_api_base and self.alt_api_base not in bases:
            bases.append(self.alt_api_base)
        return bases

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

    def get_chapters(self, slug_url: str, manga_id: int | None = None) -> list[ChapterItem]:
        payload = self._request_json("GET", f"/manga/{slug_url}/chapters")
        data = payload.get("data") or []
        chapters: list[ChapterItem] = self._map_chapters(data)
        if chapters:
            chapters.sort(key=lambda ch: ch.item_number)
            return chapters

        _LOG.warning(
            "API returned empty chapters for slug '%s'; switching to fallback discovery.",
            slug_url,
        )

        candidate_paths = [
            f"/manga/{slug_url}/chapters",
            f"/api/manga/{slug_url}/chapters",
        ]
        if manga_id is not None:
            candidate_paths.extend(
                [
                    f"/manga/{manga_id}/chapters",
                    f"/api/manga/{manga_id}/chapters",
                ]
            )

        tried = {(self.api_base, f"/manga/{slug_url}/chapters")}
        for base in self._candidate_bases():
            for path in candidate_paths:
                key = (base, path)
                if key in tried:
                    continue
                tried.add(key)

                fallback_payload = self._try_request_json_for_base(base, "GET", path)
                if fallback_payload is None:
                    continue

                fallback_data = fallback_payload.get("data") or []
                fallback_chapters = self._map_chapters(fallback_data)
                if fallback_chapters:
                    fallback_chapters.sort(key=lambda ch: ch.item_number)
                    return fallback_chapters

        fallback = self._discover_chapters_from_details(slug_url, manga_id=manga_id)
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
        manga_id: int | None = None,
    ) -> ChapterDetails | None:
        try:
            return self.get_chapter(
                slug_url=slug_url,
                volume=volume,
                number=number,
                branch_id=None,
                manga_id=manga_id,
            )
        except NotFoundError:
            return None
        except ApiError as exc:
            if "not found" in str(exc).lower():
                return None
            raise

    def _discover_chapters_from_details(
        self,
        slug_url: str,
        manga_id: int | None = None,
    ) -> list[ChapterItem]:
        discovered: list[ChapterDetails] = []
        known_keys: set[tuple[str, str]] = set()
        probes = 0

        def add_if_present(details: ChapterDetails | None) -> bool:
            if details is None or not details.pages:
                return False
            key = (str(details.volume), str(details.number))
            if key in known_keys:
                return False
            known_keys.add(key)
            discovered.append(details)
            return True

        def probe(volume: str, number: str) -> ChapterDetails | None:
            nonlocal probes
            if probes >= _DISCOVERY_MAX_PROBES:
                return None
            probes += 1
            return self._probe_chapter_details(
                slug_url,
                volume=volume,
                number=number,
                manga_id=manga_id,
            )

        has_any = False
        has_any |= add_if_present(probe(volume="1", number="1"))
        has_any |= add_if_present(probe(volume="1", number="0"))
        if not has_any:
            return []

        misses = 0
        for number in range(2, _DISCOVERY_MAX_NUMBER + 1):
            details = probe(volume="1", number=str(number))
            if details is None and probes >= _DISCOVERY_MAX_PROBES:
                _LOG.warning(
                    "Chapter discovery probe limit reached (%s) for slug '%s'.",
                    _DISCOVERY_MAX_PROBES,
                    slug_url,
                )
                break
            if add_if_present(details):
                misses = 0
                continue

            misses += 1
            if misses >= _DISCOVERY_MAX_MISSES:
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

    def _map_chapter_details(
        self,
        data: dict[str, Any],
        volume: str,
        number: str,
    ) -> ChapterDetails:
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

    def get_chapter(
        self,
        slug_url: str,
        volume: str,
        number: str,
        branch_id: int | None,
        manga_id: int | None = None,
    ) -> ChapterDetails:
        params: dict[str, Any] = {"volume": volume, "number": number}
        if branch_id is not None:
            params["branch_id"] = branch_id

        primary_error: Exception | None = None
        try:
            payload = self._request_json("GET", f"/manga/{slug_url}/chapter", params=params)
            data = payload.get("data") or {}
            return self._map_chapter_details(data, volume, number)
        except NotFoundError as exc:
            primary_error = exc
        except ApiError as exc:
            if "not found" in str(exc).lower():
                primary_error = exc
            else:
                raise

        candidate_paths = [
            f"/manga/{slug_url}/chapter",
            f"/api/manga/{slug_url}/chapter",
        ]
        if manga_id is not None:
            candidate_paths.extend(
                [
                    f"/manga/{manga_id}/chapter",
                    f"/api/manga/{manga_id}/chapter",
                ]
            )

        tried = {(self.api_base, f"/manga/{slug_url}/chapter")}
        for base in self._candidate_bases():
            for path in candidate_paths:
                key = (base, path)
                if key in tried:
                    continue
                tried.add(key)

                fallback_payload = self._try_request_json_for_base(
                    base,
                    "GET",
                    path,
                    params=params,
                )
                if fallback_payload is None:
                    continue

                fallback_data = fallback_payload.get("data")
                if isinstance(fallback_data, dict):
                    return self._map_chapter_details(fallback_data, volume, number)

        if primary_error is not None:
            raise primary_error
        raise NotFoundError(f"Ресурс не найден: /manga/{slug_url}/chapter")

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
        headers = {"Referer": referer, "Accept": "image/avif,image/webp,image/apng,image/*,*/*;q=0.8"}
        if extra_headers:
            headers.update(extra_headers)

        attempt = 0
        last_error: Exception | None = None
        last_status: int | None = None
        saw_block = False
        while attempt <= self.max_retries:
            for session in self.sessions:
                try:
                    self._wait_rate_limit()
                    with session.get(url, headers=headers, timeout=self.timeout, stream=True) as resp:
                        status = resp.status_code
                        if status in (403, 1020):
                            saw_block = True
                            last_status = status
                            continue

                        if status == 429 or status >= 500:
                            last_status = status
                            continue

                        if status >= 400:
                            raise ApiError(f"Ошибка HTTP {status} при скачивании {url}")

                        tmp_path = output_path.with_suffix(output_path.suffix + ".part")
                        with tmp_path.open("wb") as fh:
                            for chunk in resp.iter_content(chunk_size=64 * 1024):
                                if chunk:
                                    fh.write(chunk)
                        tmp_path.replace(output_path)
                        return
                except requests.RequestException as exc:
                    last_error = exc
                    continue

            if attempt == self.max_retries:
                if saw_block:
                    raise BlockedByProtectionError(
                        "Скачивание страниц заблокировано (403/1020). "
                        "Проверьте cookies/token, referer и снизьте скорость."
                    )
                if last_status is not None:
                    raise ApiError(f"Сервер вернул HTTP {last_status} для {url}")
                if last_error is not None:
                    raise ApiError(f"Ошибка сети при скачивании {url}: {last_error}") from last_error
                raise ApiError(f"Не удалось скачать файл: {url}")

            self._sleep_backoff(attempt)
            attempt += 1

        raise ApiError(f"Не удалось скачать файл: {url}")

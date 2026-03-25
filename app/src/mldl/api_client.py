from __future__ import annotations

import json
import importlib
import html
import logging
import os
import random
import re
import threading
import time
import zlib
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl, urlencode, urljoin, urlparse, urlunparse

import requests

from .exceptions import ApiError, BlockedByProtectionError, NotFoundError
from .models import ChapterBranch, ChapterDetails, ChapterItem, MangaInfo, PageItem

_DISCOVERY_MAX_PROBES = 80
_DISCOVERY_MAX_NUMBER = 200
_DISCOVERY_MAX_MISSES = 8
_USAGI_SITE_ID = 12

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
        self._is_usagi = self.site_id == _USAGI_SITE_ID or "usagi.one" in self.referer_base
        self._usagi_chapter_links: dict[str, dict[str, str]] = {}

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

    def _request_text_url(self, url: str) -> str:
        attempt = 0
        last_error: Exception | None = None
        last_status: int | None = None
        saw_block = False

        while attempt <= self.max_retries:
            for session in self.sessions:
                try:
                    self._wait_rate_limit()
                    resp = session.get(url, timeout=self.timeout)
                except requests.RequestException as exc:
                    last_error = exc
                    continue

                status = resp.status_code
                if status == 404:
                    resp.close()
                    raise NotFoundError(f"Ресурс не найден: {url}")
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
                    raise ApiError(f"HTTP {status} для {url}: {body}")

                try:
                    return resp.text
                finally:
                    resp.close()

            if attempt == self.max_retries:
                if saw_block:
                    raise BlockedByProtectionError(
                        "Запрос к сайту заблокирован (403/1020). Проверьте IP/VPN и снизьте скорость."
                    )
                if last_status is not None:
                    raise ApiError(f"Сервер вернул HTTP {last_status} для {url}")
                if last_error is not None:
                    raise ApiError(f"Ошибка сети при запросе {url}: {last_error}") from last_error
                raise ApiError(f"Не удалось выполнить запрос {url}")

            self._sleep_backoff(attempt)
            attempt += 1

        raise ApiError(f"Не удалось выполнить запрос {url}")

    def _strip_tags(self, value: str) -> str:
        return re.sub(r"<[^>]+>", "", value)

    def _extract_named_values(self, raw: Any) -> tuple[str, ...]:
        values: list[str] = []

        def append_unique(value: str) -> None:
            text = value.strip()
            if text and text not in values:
                values.append(text)

        if isinstance(raw, str):
            append_unique(raw)
        elif isinstance(raw, dict):
            for key in ("name", "rus_name", "eng_name", "value", "title"):
                if key not in raw:
                    continue
                for value in self._extract_named_values(raw.get(key)):
                    append_unique(value)
        elif isinstance(raw, (list, tuple, set)):
            for item in raw:
                for value in self._extract_named_values(item):
                    append_unique(value)

        return tuple(values)

    def _collect_named_values(self, data: dict[str, Any], keys: tuple[str, ...]) -> tuple[str, ...]:
        values: list[str] = []
        for key in keys:
            if key not in data:
                continue
            for value in self._extract_named_values(data.get(key)):
                if value not in values:
                    values.append(value)
        return tuple(values)

    def _extract_usagi_title(self, page_html: str, slug_url: str) -> str:
        match = re.search(r"<h1[^>]*>(.*?)</h1>", page_html, flags=re.IGNORECASE | re.DOTALL)
        if not match:
            return slug_url.replace("_", " ").replace("-", " ").strip() or slug_url
        title = html.unescape(self._strip_tags(match.group(1))).strip()
        return title or slug_url

    def _extract_usagi_chapters(self, page_html: str) -> list[tuple[str, str]]:
        tables = re.findall(
            r"<table[^>]*class=\"[^\"]*table[^\"]*table-hover[^\"]*\"[^>]*>(.*?)</table>",
            page_html,
            flags=re.IGNORECASE | re.DOTALL,
        )
        scope = "\n".join(tables) if tables else page_html
        anchors = re.finditer(
            r"<a\b([^>]*?)href=\"([^\"]+)\"([^>]*)>(.*?)</a>",
            scope,
            flags=re.IGNORECASE | re.DOTALL,
        )

        chapters: list[tuple[str, str]] = []
        for anchor in anchors:
            attrs = f"{anchor.group(1)} {anchor.group(3)}"
            href = html.unescape(anchor.group(2)).strip()
            if not href or "/internal/" in href:
                continue
            if "btn" in attrs.lower():
                continue
            text = html.unescape(self._strip_tags(anchor.group(4))).strip()
            if not text:
                continue
            chapters.append((href, text))

        return chapters

    def _append_query_params(self, url: str, new_params: dict[str, str]) -> str:
        parsed = urlparse(url)
        params = dict(parse_qsl(parsed.query, keep_blank_values=True))
        params.update(new_params)
        return urlunparse(parsed._replace(query=urlencode(params)))

    def _extract_reader_script(self, page_html: str) -> str:
        scripts = re.findall(
            r"<script[^>]*>(.*?)</script>",
            page_html,
            flags=re.IGNORECASE | re.DOTALL,
        )
        for script in scripts:
            if "rm_h.readerInit" in script:
                return html.unescape(script)
        return ""

    def _extract_usagi_pages(self, script_text: str) -> list[PageItem]:
        if not script_text:
            return []

        pattern = re.compile(r"\['([^']+)'\s*,\s*'[^']*'\s*,\s*\"([^\"]+)\"")
        pages: list[PageItem] = []
        for index, (domain_raw, path_raw) in enumerate(pattern.findall(script_text), start=1):
            domain = domain_raw.replace("\\/", "/").strip()
            path = path_raw.replace("\\/", "/").strip()

            if domain.startswith("//"):
                domain = f"https:{domain}"
            elif not domain.startswith("http://") and not domain.startswith("https://"):
                domain = f"https://{domain.lstrip('/')}"

            if "one-way.work" in domain:
                path = path.split("?", 1)[0]

            if path.startswith("http://") or path.startswith("https://"):
                page_url = path
            elif path.startswith("/"):
                page_url = f"{domain.rstrip('/')}{path}"
            else:
                page_url = f"{domain.rstrip('/')}/{path}"

            image_name = os.path.basename(urlparse(page_url).path) or f"{index:04d}.jpg"
            pages.append(PageItem(slug=index, image=image_name, url=page_url))

        return pages

    def _usagi_manga_url(self, slug_url: str) -> str:
        return urljoin(self.referer_base, slug_url)

    def get_manga(self, slug_url: str) -> MangaInfo:
        if self._is_usagi:
            page_html = self._request_text_url(self._usagi_manga_url(slug_url))
            title = self._extract_usagi_title(page_html, slug_url)
            stable_id = zlib.crc32(slug_url.encode("utf-8"))
            return MangaInfo(
                id=int(stable_id),
                slug=slug_url,
                slug_url=slug_url,
                name=title,
                rus_name=title,
                eng_name="",
                site=_USAGI_SITE_ID,
            )

        try:
            payload = self._request_json(
                "GET",
                f"/manga/{slug_url}",
                params={"fields[]": ["authors", "artists"]},
            )
        except ApiError:
            payload = self._request_json("GET", f"/manga/{slug_url}")
        data = payload.get("data") or {}
        alt_names = self._collect_named_values(
            data,
            ("another_name", "alt_name", "alt_names", "alternative_names", "secondary_names"),
        )
        authors = self._collect_named_values(data, ("authors", "author", "author_name"))
        artists = self._collect_named_values(data, ("artists", "artist", "artist_name"))
        return MangaInfo(
            id=int(data.get("id", 0)),
            slug=str(data.get("slug") or ""),
            slug_url=str(data.get("slug_url") or slug_url),
            name=str(data.get("name") or ""),
            rus_name=str(data.get("rus_name") or ""),
            eng_name=str(data.get("eng_name") or ""),
            site=int(data.get("site", self.site_id)),
            alt_names=alt_names,
            authors=authors,
            artists=artists,
        )

    def get_chapters(self, slug_url: str, manga_id: int | None = None) -> list[ChapterItem]:
        if self._is_usagi:
            page_html = self._request_text_url(self._usagi_manga_url(slug_url))
            chapter_rows = self._extract_usagi_chapters(page_html)
            if not chapter_rows:
                return []

            chapter_rows.reverse()
            link_map: dict[str, str] = {}
            chapters: list[ChapterItem] = []
            for idx, (href, name) in enumerate(chapter_rows, start=1):
                chapter_url = urljoin(self.referer_base, href)
                number = str(idx)
                link_map[number] = chapter_url
                chapters.append(
                    ChapterItem(
                        id=idx,
                        item_number=idx,
                        volume="1",
                        number=number,
                        name=name,
                        branches=[],
                    )
                )

            self._usagi_chapter_links[slug_url] = link_map
            return chapters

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
                    volume=str(item.get("volume") or ""),
                    number=str(item.get("number") or ""),
                    name=str(item.get("name") or ""),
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
            volume=str(data.get("volume") or volume),
            number=str(data.get("number") or number),
            name=str(data.get("name") or ""),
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
        if self._is_usagi:
            link_map = self._usagi_chapter_links.get(slug_url)
            if not link_map:
                self.get_chapters(slug_url, manga_id=manga_id)
                link_map = self._usagi_chapter_links.get(slug_url)

            chapter_url = (link_map or {}).get(str(number))
            if not chapter_url:
                raise NotFoundError(f"Глава {number} не найдена для {slug_url}")

            page_html = self._request_text_url(chapter_url)
            hash_match = re.search(r"window\.user_hash\s*=\s*'([^']+)'", page_html)
            params = {"mtr": "true"}
            if hash_match:
                params["d"] = hash_match.group(1)

            reader_url = self._append_query_params(chapter_url, params)
            reader_html = self._request_text_url(reader_url)
            script_text = self._extract_reader_script(reader_html)
            pages = self._extract_usagi_pages(script_text)
            if not pages:
                script_text = self._extract_reader_script(page_html)
                pages = self._extract_usagi_pages(script_text)

            return ChapterDetails(
                id=int(number) if str(number).isdigit() else 0,
                volume=volume,
                number=number,
                name="",
                branch_id=None,
                pages=pages,
            )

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
        if self._is_usagi:
            return ""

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

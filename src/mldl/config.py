from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


def _to_int(name: str, default: int) -> int:
    raw = os.getenv(name)
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError:
        return default


def _to_bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default

    value = raw.strip().lower()
    if value in {"1", "true", "yes", "on"}:
        return True
    if value in {"0", "false", "no", "off"}:
        return False
    return default


def _normalize_authorization(value: str) -> str:
    token = value.strip()
    if not token:
        return ""
    if token.lower().startswith("bearer "):
        return token
    return f"Bearer {token}"


def _extract_access_token_from_cookies(cookies: str) -> str:
    raw = cookies.strip()
    if not raw:
        return ""
    for part in raw.split(";"):
        item = part.strip()
        if not item or "=" not in item:
            continue
        key, value = item.split("=", 1)
        if key.strip() == "access_token" and value.strip():
            return value.strip()
    return ""


def load_dotenv(path: str | Path = ".env") -> None:
    env_path = Path(path)
    if not env_path.exists():
        return

    for line in env_path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if "=" not in stripped:
            continue
        key, value = stripped.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        os.environ.setdefault(key, value)


@dataclass(frozen=True)
class AppConfig:
    api_base: str
    cookies: str
    authorization: str
    image_host_override: str
    request_delay_ms: int
    max_retries: int
    timeout_ms: int
    user_agent: str
    use_cloudscraper: bool


def load_config() -> AppConfig:
    load_dotenv()
    cookies = os.getenv("MANGALIB_COOKIES", "").strip()
    authorization = _normalize_authorization(os.getenv("MANGALIB_AUTHORIZATION", ""))
    if not authorization:
        inferred_token = _extract_access_token_from_cookies(cookies)
        authorization = _normalize_authorization(inferred_token)

    return AppConfig(
        api_base=os.getenv("API_BASE", "https://api.cdnlibs.org/api").rstrip("/"),
        cookies=cookies,
        authorization=authorization,
        image_host_override=os.getenv("IMAGE_HOST", "").strip(),
        request_delay_ms=_to_int("REQUEST_DELAY_MS", 350),
        max_retries=_to_int("MAX_RETRIES", 4),
        timeout_ms=_to_int("TIMEOUT_MS", 25000),
        user_agent=os.getenv(
            "USER_AGENT",
            "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
        ),
        use_cloudscraper=_to_bool("USE_CLOUDSCRAPER", True),
    )

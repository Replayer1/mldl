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
    image_host_override: str
    request_delay_ms: int
    max_retries: int
    timeout_ms: int
    user_agent: str


def load_config() -> AppConfig:
    load_dotenv()
    return AppConfig(
        api_base=os.getenv("API_BASE", "https://api.cdnlibs.org/api").rstrip("/"),
        cookies=os.getenv("MANGALIB_COOKIES", "").strip(),
        image_host_override=os.getenv("IMAGE_HOST", "").strip(),
        request_delay_ms=_to_int("REQUEST_DELAY_MS", 350),
        max_retries=_to_int("MAX_RETRIES", 4),
        timeout_ms=_to_int("TIMEOUT_MS", 25000),
        user_agent=os.getenv(
            "USER_AGENT",
            "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
        ),
    )

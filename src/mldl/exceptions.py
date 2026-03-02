class MLDLError(Exception):
    """Base exception for the downloader."""


class InvalidMangaUrlError(MLDLError):
    """Raised when a URL cannot be parsed as a manga page URL."""


class ApiError(MLDLError):
    """Raised when the API returns an unexpected response."""


class NotFoundError(ApiError):
    """Raised when a manga/chapter is missing."""


class BlockedByProtectionError(ApiError):
    """Raised when anti-bot protection blocks requests."""


class ChapterSelectionError(MLDLError):
    """Raised when chapter selection options are invalid."""


class ExportError(MLDLError):
    """Raised when exporting chapter files fails."""

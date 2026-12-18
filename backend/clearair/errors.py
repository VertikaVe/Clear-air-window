"""Application errors. Each carries a safe, user-facing message and HTTP status."""


class AppError(Exception):
    status = 500
    code = "internal_error"

    def __init__(self, message: str, *, retry_after: int | None = None):
        super().__init__(message)
        self.message = message
        self.retry_after = retry_after


class ValidationError(AppError):
    status, code = 400, "invalid_request"


class NotFoundError(AppError):
    status, code = 404, "not_found"


class ConflictError(AppError):
    status, code = 409, "conflict"


class RateLimitedError(AppError):
    status, code = 429, "rate_limited"


class ProviderError(AppError):
    status, code = 502, "provider_error"


class ProviderTimeoutError(ProviderError):
    status, code = 504, "provider_timeout"


class NotConfiguredError(AppError):
    status, code = 503, "not_configured"


class StorageError(AppError):
    status, code = 503, "storage_unavailable"

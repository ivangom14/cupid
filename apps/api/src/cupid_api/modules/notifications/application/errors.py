"""Expected failures of the notification use cases (problem+json with `code`)."""

from cupid_api.modules.notifications.presentation.schemas import NotificationErrorCode as C


class NotificationError(Exception):
    def __init__(
        self, status: int, code: C, detail: str, *, retry_after_seconds: int | None = None
    ) -> None:
        super().__init__(detail)
        self.status = status
        self.code = code
        self.detail = detail
        self.retry_after_seconds = retry_after_seconds


def notification_not_found() -> NotificationError:
    return NotificationError(404, C.NOTIFICATION_NOT_FOUND, "Not found.")


def device_not_found() -> NotificationError:
    return NotificationError(404, C.DEVICE_NOT_FOUND, "Not found.")


def invalid_token() -> NotificationError:
    return NotificationError(422, C.INVALID_TOKEN, "The push token is not valid.")


def invalid_time_zone() -> NotificationError:
    return NotificationError(422, C.INVALID_TIME_ZONE, "Unknown time zone.")


def invalid_cursor() -> NotificationError:
    return NotificationError(422, C.INVALID_CURSOR, "Invalid cursor.")


def version_conflict() -> NotificationError:
    return NotificationError(409, C.VERSION_CONFLICT, "The preferences changed; reload them.")


def rate_limited(retry_after: int) -> NotificationError:
    return NotificationError(
        429, C.RATE_LIMITED, "Too many requests.", retry_after_seconds=retry_after
    )

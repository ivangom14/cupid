"""Domain errors of the photos module, mapped to problem+json by `presentation/errors.py`."""

from dataclasses import dataclass

from cupid_api.modules.profiles.domain.catalog import ProfileErrorCode, ValidationCode


@dataclass(frozen=True, slots=True)
class FieldIssue:
    field: str
    code: ValidationCode


class PhotoError(Exception):
    """A client-visible failure. Never carries file paths, bodies or user data."""

    def __init__(
        self,
        status: int,
        code: ProfileErrorCode,
        detail: str,
        *,
        issues: tuple[FieldIssue, ...] = (),
        retry_after_seconds: int | None = None,
    ) -> None:
        super().__init__(detail)
        self.status = status
        self.code = code
        self.detail = detail
        self.issues = issues
        self.retry_after_seconds = retry_after_seconds


def not_found() -> PhotoError:
    return PhotoError(404, ProfileErrorCode.NOT_FOUND, "Photo not found.")


def invalid(field: str, code: ValidationCode, detail: str = "Validation failed.") -> PhotoError:
    return PhotoError(
        422, ProfileErrorCode.VALIDATION_FAILED, detail, issues=(FieldIssue(field, code),)
    )


class ImageRejected(Exception):
    """Raised by the image processor; the service turns it into a `PhotoError`."""

    def __init__(self, error: PhotoError, failure_code: str) -> None:
        super().__init__(failure_code)
        self.error = error
        self.failure_code = failure_code

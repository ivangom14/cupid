"""HTTP mapping of the profile domain errors to `application/problem+json` with `code`."""

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from cupid_api.core.errors import problem_response
from cupid_api.modules.profiles.domain.catalog import ProfileErrorCode
from cupid_api.modules.profiles.domain.errors import (
    ConsentRequiredError,
    DomainValidationError,
    ProfileNotFoundError,
    VersionConflictError,
)


async def _validation(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, DomainValidationError)  # noqa: S101
    return problem_response(
        422,
        "Profile validation failed.",
        instance=request.url.path,
        extra={
            "code": ProfileErrorCode.VALIDATION_FAILED.value,
            "errors": [{"field": e.field, "code": e.code.value} for e in exc.errors],
        },
    )


async def _conflict(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, VersionConflictError)  # noqa: S101
    return problem_response(
        409,
        "The resource was updated elsewhere. Reload and try again.",
        instance=request.url.path,
        extra={
            "code": ProfileErrorCode.VERSION_CONFLICT.value,
            "currentVersion": exc.current_version,
        },
    )


async def _consent(request: Request, exc: Exception) -> JSONResponse:
    return problem_response(
        403,
        "Consent to the processing of sensitive profile data is required.",
        instance=request.url.path,
        extra={"code": ProfileErrorCode.CONSENT_REQUIRED.value},
    )


async def _not_found(request: Request, exc: Exception) -> JSONResponse:
    return problem_response(
        404,
        "Not found.",
        instance=request.url.path,
        extra={"code": ProfileErrorCode.NOT_FOUND.value},
    )


def register_profile_exception_handlers(app: FastAPI) -> None:
    app.add_exception_handler(DomainValidationError, _validation)
    app.add_exception_handler(VersionConflictError, _conflict)
    app.add_exception_handler(ConsentRequiredError, _consent)
    app.add_exception_handler(ProfileNotFoundError, _not_found)

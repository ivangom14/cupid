"""Domain errors (no web framework involved)."""

from dataclasses import dataclass

from cupid_api.modules.profiles.domain.catalog import ValidationCode


@dataclass(frozen=True)
class FieldError:
    """A validation failure: `field` is a camelCase path such as `prompts[1].answer`."""

    field: str
    code: ValidationCode


class DomainValidationError(Exception):
    def __init__(self, errors: list[FieldError]) -> None:
        super().__init__("Profile validation failed.")
        self.errors = errors


class ProfileNotFoundError(Exception):
    def __init__(self) -> None:
        super().__init__("Profile not found.")


class VersionConflictError(Exception):
    """`expectedVersion` (or revision) does not match the stored one."""

    def __init__(self, current_version: int) -> None:
        super().__init__("Version conflict.")
        self.current_version = current_version


class ConsentRequiredError(Exception):
    """The `sensitive_profile_data` consent is needed (seeking, gender, preferences)."""

    def __init__(self) -> None:
        super().__init__("Consent to sensitive profile data is required.")

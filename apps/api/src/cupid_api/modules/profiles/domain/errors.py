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

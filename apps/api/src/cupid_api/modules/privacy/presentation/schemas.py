from datetime import datetime
from typing import Any, Literal

from pydantic import Field

from cupid_api.core.schemas import ApiModel


class DataExportRequest(ApiModel):
    password: str | None = Field(default=None, max_length=1024)
    """Required when the account has a password; otherwise a recent sign-in."""


class DataExport(ApiModel):
    """A download, not a screen contract: each section is documented in its `privacy_facts`."""

    generated_at: datetime
    format_version: Literal["export-1"] = "export-1"
    sections: dict[str, dict[str, Any]]

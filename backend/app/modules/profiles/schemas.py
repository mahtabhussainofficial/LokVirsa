from datetime import datetime
from urllib.parse import urlsplit
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.modules.profiles.models import PunjabiScript


class ProfileResponse(BaseModel):
    """Public representation of the authenticated user's profile."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    display_name: str
    avatar_url: str | None
    preferred_script: PunjabiScript
    created_at: datetime
    updated_at: datetime


class ProfileUpdateRequest(BaseModel):
    """Validated partial update payload for the authenticated user's profile."""

    model_config = ConfigDict(extra="forbid")

    display_name: str | None = Field(default=None, max_length=100)
    avatar_url: str | None = Field(default=None, max_length=512)
    preferred_script: PunjabiScript | None = None

    @field_validator("display_name")
    @classmethod
    def validate_display_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("display_name must not be blank.")
        return cleaned

    @field_validator("avatar_url")
    @classmethod
    def validate_avatar_url(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        parsed = urlsplit(cleaned)
        if (
            not cleaned
            or parsed.scheme not in {"http", "https"}
            or not parsed.netloc
            or not parsed.hostname
        ):
            raise ValueError("avatar_url must be a valid http or https URL.")
        return cleaned

    @model_validator(mode="after")
    def validate_updates_present(self) -> "ProfileUpdateRequest":
        if not self.model_fields_set:
            raise ValueError("At least one updatable field must be provided.")
        if "display_name" in self.model_fields_set and self.display_name is None:
            raise ValueError("display_name cannot be null.")
        if "preferred_script" in self.model_fields_set and self.preferred_script is None:
            raise ValueError("preferred_script cannot be null.")
        return self

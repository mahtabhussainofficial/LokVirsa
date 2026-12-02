from datetime import datetime
from enum import StrEnum
from uuid import UUID

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, String, text
from sqlalchemy.dialects.postgresql import ENUM as PG_ENUM
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from app.db.base import Base


class PunjabiScript(StrEnum):
    """Supported Punjabi writing scripts for user profile preferences."""

    SHAHMUKHI = "shahmukhi"
    GURMUKHI = "gurmukhi"
    ROMAN = "roman"


class Profile(Base):
    """Application-level user profile linked 1-to-1 with Supabase auth.users."""

    __tablename__ = "profiles"
    __table_args__ = (
        CheckConstraint(
            "char_length(btrim(display_name)) > 0",
            name="display_name_not_blank",
        ),
        CheckConstraint(
            "avatar_url IS NULL OR avatar_url ~ '^https?://'",
            name="avatar_url_http",
        ),
        Index("ix_profiles_preferred_script", "preferred_script"),
        {"schema": "public"},
    )

    id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("auth.users.id", ondelete="CASCADE"),
        primary_key=True,
    )
    display_name: Mapped[str] = mapped_column(String(100), nullable=False)
    avatar_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    preferred_script: Mapped[PunjabiScript] = mapped_column(
        PG_ENUM(
            PunjabiScript,
            name="punjabi_script",
            schema="public",
            values_callable=lambda enum_cls: [member.value for member in enum_cls],
            create_type=True,
        ),
        nullable=False,
        server_default=text("'shahmukhi'"),
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=text("timezone('utc', now())"),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=text("timezone('utc', now())"),
        onupdate=func.now(),
    )

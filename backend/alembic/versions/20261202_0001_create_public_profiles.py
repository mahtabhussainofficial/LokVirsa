"""Create public.profiles table with RLS policies.

Revision ID: 20261202_0001
Revises:
Create Date: 2026-12-02 20:36:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "20261202_0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_PUNJABI_SCRIPT_ENUM = postgresql.ENUM(
    "shahmukhi",
    "gurmukhi",
    "roman",
    name="punjabi_script",
    schema="public",
    create_type=False,
)


def upgrade() -> None:
    punjabi_script_create = postgresql.ENUM(
        "shahmukhi",
        "gurmukhi",
        "roman",
        name="punjabi_script",
        schema="public",
    )
    punjabi_script_create.create(op.get_bind(), checkfirst=True)

    op.create_table(
        "profiles",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("display_name", sa.String(length=100), nullable=False),
        sa.Column("avatar_url", sa.String(length=512), nullable=True),
        sa.Column(
            "preferred_script",
            _PUNJABI_SCRIPT_ENUM,
            server_default=sa.text("'shahmukhi'"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "char_length(btrim(display_name)) > 0",
            name="display_name_not_blank",
        ),
        sa.CheckConstraint(
            "avatar_url IS NULL OR avatar_url ~ '^https?://'",
            name="avatar_url_http",
        ),
        sa.ForeignKeyConstraint(
            ["id"],
            ["auth.users.id"],
            name="fk_profiles_id_users",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_profiles"),
        schema="public",
    )
    op.create_index(
        "ix_profiles_preferred_script",
        "profiles",
        ["preferred_script"],
        unique=False,
        schema="public",
    )

    op.execute(
        """
        CREATE OR REPLACE FUNCTION public.set_updated_at()
        RETURNS TRIGGER
        LANGUAGE plpgsql
        SET search_path = ''
        AS $$
        BEGIN
            NEW.updated_at = CURRENT_TIMESTAMP;
            RETURN NEW;
        END;
        $$;
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_profiles_set_updated_at
        BEFORE UPDATE ON public.profiles
        FOR EACH ROW
        EXECUTE FUNCTION public.set_updated_at();
        """
    )

    op.execute("ALTER TABLE public.profiles ENABLE ROW LEVEL SECURITY;")
    op.execute("REVOKE ALL ON TABLE public.profiles FROM PUBLIC;")
    op.execute("REVOKE ALL ON TABLE public.profiles FROM anon;")
    op.execute("GRANT SELECT, INSERT, UPDATE ON TABLE public.profiles TO authenticated;")

    op.execute(
        """
        CREATE POLICY profiles_select_own
        ON public.profiles
        FOR SELECT
        TO authenticated
        USING (auth.uid() = id);
        """
    )
    op.execute(
        """
        CREATE POLICY profiles_insert_own
        ON public.profiles
        FOR INSERT
        TO authenticated
        WITH CHECK (auth.uid() = id);
        """
    )
    op.execute(
        """
        CREATE POLICY profiles_update_own
        ON public.profiles
        FOR UPDATE
        TO authenticated
        USING (auth.uid() = id)
        WITH CHECK (auth.uid() = id);
        """
    )


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS profiles_update_own ON public.profiles;")
    op.execute("DROP POLICY IF EXISTS profiles_insert_own ON public.profiles;")
    op.execute("DROP POLICY IF EXISTS profiles_select_own ON public.profiles;")
    op.execute("REVOKE SELECT, INSERT, UPDATE ON TABLE public.profiles FROM authenticated;")
    op.execute("ALTER TABLE public.profiles DISABLE ROW LEVEL SECURITY;")

    op.execute("DROP TRIGGER IF EXISTS trg_profiles_set_updated_at ON public.profiles;")
    op.execute("DROP FUNCTION IF EXISTS public.set_updated_at();")

    op.drop_index("ix_profiles_preferred_script", table_name="profiles", schema="public")
    op.drop_table("profiles", schema="public")

    punjabi_script_drop = postgresql.ENUM(
        "shahmukhi",
        "gurmukhi",
        "roman",
        name="punjabi_script",
        schema="public",
    )
    punjabi_script_drop.drop(op.get_bind(), checkfirst=True)

# ruff: noqa: E501
"""Provision lokvirsa_publisher role, DB-enforced publishing routines, and RLS policies.

Revision ID: 20261205_0006
Revises: 20261205_0005
Create Date: 2026-12-05 02:32:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "20261205_0006"
down_revision: str | None = "20261205_0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_PARENT_TABLES: tuple[str, ...] = (
    "learning_categories",
    "alphabet_letters",
    "vocabulary_words",
    "example_sentences",
    "lessons",
)

_SCRIPT_TABLES: tuple[str, ...] = (
    "learning_category_scripts",
    "alphabet_letter_scripts",
    "vocabulary_word_scripts",
    "example_sentence_scripts",
    "lesson_scripts",
)

_ALL_PROTECTED_TABLES: tuple[str, ...] = (
    *_PARENT_TABLES,
    *_SCRIPT_TABLES,
    "lesson_steps",
    "editorial_audit_logs",
)

_INTERNAL_FUNCTIONS: tuple[str, ...] = (
    "public._editorial_record_audit(text, uuid, public.punjabi_script, text, text, text, text, text, text)",
    "public._editorial_validate_lesson_steps(uuid, public.punjabi_script)",
    "public._editorial_unpublish_parent_impl(text, uuid, text, boolean, text[])",
    "public._editorial_unpublish_script_impl(text, uuid, public.punjabi_script, text, boolean, boolean, text[])",
)

_PUBLIC_FUNCTIONS: tuple[str, ...] = (
    "public.editorial_transition_script_review(text, uuid, public.punjabi_script, public.review_status, text, text, boolean, boolean)",
    "public.editorial_publish_script(text, uuid, public.punjabi_script, text)",
    "public.editorial_publish_parent(text, uuid, text)",
    "public.editorial_unpublish_script(text, uuid, public.punjabi_script, text, boolean, boolean)",
    "public.editorial_unpublish_parent(text, uuid, text, boolean)",
)


def upgrade() -> None:
    # 1. Provision NOLOGIN role if absent; fail closed if an existing role is unsafe.
    op.execute(
        """
        DO $$
        DECLARE
            existing_unsafe boolean;
        BEGIN
            IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'lokvirsa_publisher') THEN
                CREATE ROLE lokvirsa_publisher
                    NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS NOINHERIT;
            ELSE
                SELECT (
                    r.rolsuper
                    OR r.rolbypassrls
                    OR r.rolcreaterole
                    OR r.rolcreatedb
                    OR EXISTS (
                        SELECT 1 FROM pg_roles AS g
                        WHERE (
                            g.rolsuper
                            OR g.rolbypassrls
                            OR g.rolname IN ('anon', 'authenticated', 'service_role')
                        )
                          AND pg_has_role(r.oid, g.oid, 'member')
                    )
                    OR EXISTS (
                        SELECT 1 FROM pg_class AS c
                        JOIN pg_namespace AS n ON n.oid = c.relnamespace
                        WHERE n.nspname = 'public'
                          AND c.relname = ANY(ARRAY[
                              'learning_categories', 'alphabet_letters', 'vocabulary_words',
                              'example_sentences', 'lessons',
                              'learning_category_scripts', 'alphabet_letter_scripts',
                              'vocabulary_word_scripts', 'example_sentence_scripts',
                              'lesson_scripts', 'lesson_steps', 'editorial_audit_logs'
                          ])
                          AND pg_has_role(r.oid, c.relowner, 'member')
                    )
                )
                INTO existing_unsafe
                FROM pg_roles AS r
                WHERE r.rolname = 'lokvirsa_publisher';

                IF existing_unsafe THEN
                    RAISE EXCEPTION
                        'Pre-existing lokvirsa_publisher role has unsafe attributes, '
                        'memberships, or table ownership.';
                END IF;
            END IF;
        END
        $$;
        """
    )

    # 2. Record database session identity in editorial_audit_logs and enforce immutability.
    op.add_column(
        "editorial_audit_logs",
        sa.Column(
            "db_session_user",
            sa.String(length=120),
            server_default=sa.text("session_user"),
            nullable=False,
        ),
        schema="public",
    )
    op.execute(
        """
        CREATE FUNCTION public.prevent_editorial_audit_log_mutation()
        RETURNS TRIGGER
        LANGUAGE plpgsql
        SET search_path = pg_catalog, public
        AS $$
        BEGIN
            RAISE EXCEPTION 'AUDIT_IMMUTABLE: editorial_audit_logs rows cannot be updated or deleted.';
        END;
        $$;
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_editorial_audit_logs_immutable
        BEFORE UPDATE OR DELETE ON public.editorial_audit_logs
        FOR EACH ROW
        EXECUTE FUNCTION public.prevent_editorial_audit_log_mutation();
        """
    )

    # 3. Read-only table grants and SELECT RLS policies for lokvirsa_publisher.
    # Direct UPDATE/INSERT/DELETE on content and audit tables is NEVER granted.
    op.execute("GRANT USAGE ON SCHEMA public TO lokvirsa_publisher;")
    for table in _ALL_PROTECTED_TABLES:
        op.execute(f"GRANT SELECT ON TABLE public.{table} TO lokvirsa_publisher;")
        op.execute(
            f"""
            CREATE POLICY {table}_publisher_select
            ON public.{table}
            FOR SELECT
            TO lokvirsa_publisher
            USING (true);
            """
        )

    # 4. Internal SECURITY DEFINER helpers (not executable by PUBLIC/anon/authenticated/publisher).
    op.execute(
        """
        CREATE FUNCTION public._editorial_record_audit(
            p_entity_type text,
            p_entity_id uuid,
            p_script public.punjabi_script,
            p_action text,
            p_field_name text,
            p_old_value text,
            p_new_value text,
            p_actor text,
            p_notes text
        )
        RETURNS void
        LANGUAGE plpgsql
        SECURITY DEFINER
        SET search_path = pg_catalog, public
        AS $$
        BEGIN
            INSERT INTO public.editorial_audit_logs (
                entity_type,
                entity_id,
                script,
                action,
                field_name,
                old_value,
                new_value,
                actor,
                db_session_user,
                notes
            )
            VALUES (
                p_entity_type,
                p_entity_id,
                p_script,
                p_action,
                p_field_name,
                p_old_value,
                p_new_value,
                p_actor,
                session_user,
                p_notes
            );
        END;
        $$;
        """
    )

    op.execute(
        """
        CREATE FUNCTION public._editorial_validate_lesson_steps(
            p_lesson_id uuid,
            p_script public.punjabi_script
        )
        RETURNS void
        LANGUAGE plpgsql
        SECURITY DEFINER
        SET search_path = pg_catalog, public
        AS $$
        DECLARE
            v_step RECORD;
            v_step_count integer := 0;
            v_parent_published boolean;
            v_script_status public.review_status;
            v_script_published boolean;
            v_target_label text;
        BEGIN
            FOR v_step IN
                SELECT step_order, step_type, letter_id, word_id, sentence_id
                FROM public.lesson_steps
                WHERE lesson_id = p_lesson_id
                ORDER BY step_order ASC
                FOR SHARE
            LOOP
                v_step_count := v_step_count + 1;

                IF v_step.step_type = 'letter_intro'::public.lesson_step_type THEN
                    v_target_label := 'letter ' || v_step.letter_id::text;
                    SELECT is_published INTO v_parent_published
                    FROM public.alphabet_letters
                    WHERE id = v_step.letter_id
                    FOR UPDATE;
                    IF NOT FOUND THEN
                        RAISE EXCEPTION 'PUBLISH_VALIDATION: % not found.', v_target_label;
                    END IF;
                    IF NOT v_parent_published THEN
                        RAISE EXCEPTION
                            'PUBLISH_VALIDATION: Lesson % step % references unpublished %.',
                            p_lesson_id, v_step.step_order, v_target_label;
                    END IF;

                    SELECT review_status, is_published
                    INTO v_script_status, v_script_published
                    FROM public.alphabet_letter_scripts
                    WHERE letter_id = v_step.letter_id AND script = p_script
                    FOR UPDATE;

                ELSIF v_step.step_type = 'word_card'::public.lesson_step_type THEN
                    v_target_label := 'word ' || v_step.word_id::text;
                    SELECT is_published INTO v_parent_published
                    FROM public.vocabulary_words
                    WHERE id = v_step.word_id
                    FOR UPDATE;
                    IF NOT FOUND THEN
                        RAISE EXCEPTION 'PUBLISH_VALIDATION: % not found.', v_target_label;
                    END IF;
                    IF NOT v_parent_published THEN
                        RAISE EXCEPTION
                            'PUBLISH_VALIDATION: Lesson % step % references unpublished %.',
                            p_lesson_id, v_step.step_order, v_target_label;
                    END IF;

                    SELECT review_status, is_published
                    INTO v_script_status, v_script_published
                    FROM public.vocabulary_word_scripts
                    WHERE word_id = v_step.word_id AND script = p_script
                    FOR UPDATE;

                ELSE
                    v_target_label := 'sentence ' || v_step.sentence_id::text;
                    SELECT is_published INTO v_parent_published
                    FROM public.example_sentences
                    WHERE id = v_step.sentence_id
                    FOR UPDATE;
                    IF NOT FOUND THEN
                        RAISE EXCEPTION 'PUBLISH_VALIDATION: % not found.', v_target_label;
                    END IF;
                    IF NOT v_parent_published THEN
                        RAISE EXCEPTION
                            'PUBLISH_VALIDATION: Lesson % step % references unpublished %.',
                            p_lesson_id, v_step.step_order, v_target_label;
                    END IF;

                    SELECT review_status, is_published
                    INTO v_script_status, v_script_published
                    FROM public.example_sentence_scripts
                    WHERE sentence_id = v_step.sentence_id AND script = p_script
                    FOR UPDATE;
                END IF;

                IF NOT FOUND THEN
                    RAISE EXCEPTION
                        'PUBLISH_VALIDATION: % has no translation for script ''%''.',
                        v_target_label, p_script;
                END IF;
                IF v_script_status <> 'approved'::public.review_status
                   OR NOT v_script_published THEN
                    RAISE EXCEPTION
                        'PUBLISH_VALIDATION: Lesson % script ''%'' requires approved and published '
                        '''%'' translation for % (step %).',
                        p_lesson_id, p_script, p_script, v_target_label, v_step.step_order;
                END IF;
            END LOOP;

            IF v_step_count = 0 THEN
                RAISE EXCEPTION
                    'PUBLISH_VALIDATION: Lesson % must contain at least one lesson step before publishing.',
                    p_lesson_id;
            END IF;
        END;
        $$;
        """
    )

    op.execute(
        """
        CREATE FUNCTION public._editorial_unpublish_parent_impl(
            p_entity_type text,
            p_entity_id uuid,
            p_actor text,
            p_cascade_dependents boolean DEFAULT false,
            p_stack text[] DEFAULT ARRAY[]::text[]
        )
        RETURNS TABLE (
            entity_type text,
            entity_id uuid,
            script public.punjabi_script,
            field_name text,
            old_value text,
            new_value text,
            reason text
        )
        LANGUAGE plpgsql
        SECURITY DEFINER
        SET search_path = pg_catalog, public
        AS $$
        DECLARE
            v_actor text;
            v_key text;
            v_is_published boolean;
            v_dep RECORD;
            v_blockers text[] := ARRAY[]::text[];
        BEGIN
            v_actor := pg_catalog.btrim(COALESCE(p_actor, ''));
            IF pg_catalog.char_length(v_actor) = 0 THEN
                RAISE EXCEPTION 'PUBLISH_VALIDATION: Actor identity must be non-empty.';
            END IF;

            v_key := p_entity_type || ':' || p_entity_id::text;
            IF v_key = ANY(p_stack) THEN
                RETURN;
            END IF;

            IF p_entity_type = 'category' THEN
                SELECT is_published INTO v_is_published
                FROM public.learning_categories WHERE id = p_entity_id FOR UPDATE;
            ELSIF p_entity_type = 'letter' THEN
                SELECT is_published INTO v_is_published
                FROM public.alphabet_letters WHERE id = p_entity_id FOR UPDATE;
            ELSIF p_entity_type = 'word' THEN
                SELECT is_published INTO v_is_published
                FROM public.vocabulary_words WHERE id = p_entity_id FOR UPDATE;
            ELSIF p_entity_type = 'sentence' THEN
                SELECT is_published INTO v_is_published
                FROM public.example_sentences WHERE id = p_entity_id FOR UPDATE;
            ELSIF p_entity_type = 'lesson' THEN
                SELECT is_published INTO v_is_published
                FROM public.lessons WHERE id = p_entity_id FOR UPDATE;
            ELSE
                RAISE EXCEPTION 'PUBLISH_VALIDATION: Unsupported entity_type ''%''.', p_entity_type;
            END IF;

            IF NOT FOUND THEN
                RAISE EXCEPTION 'PUBLISH_VALIDATION: % % not found.', p_entity_type, p_entity_id;
            END IF;
            IF NOT v_is_published THEN
                RETURN;
            END IF;

            IF p_entity_type = 'category' THEN
                FOR v_dep IN
                    SELECT id FROM public.lessons
                    WHERE category_id = p_entity_id AND is_published = true
                    ORDER BY id ASC FOR UPDATE
                LOOP
                    IF NOT p_cascade_dependents THEN
                        v_blockers := v_blockers || ('lesson(' || v_dep.id::text || ')');
                    ELSE
                        RETURN QUERY SELECT * FROM public._editorial_unpublish_parent_impl(
                            'lesson', v_dep.id, v_actor, true, p_stack || v_key
                        );
                    END IF;
                END LOOP;

                FOR v_dep IN
                    SELECT id FROM public.vocabulary_words
                    WHERE category_id = p_entity_id AND is_published = true
                    ORDER BY id ASC FOR UPDATE
                LOOP
                    IF NOT p_cascade_dependents THEN
                        v_blockers := v_blockers || ('word(' || v_dep.id::text || ')');
                    ELSE
                        RETURN QUERY SELECT * FROM public._editorial_unpublish_parent_impl(
                            'word', v_dep.id, v_actor, true, p_stack || v_key
                        );
                    END IF;
                END LOOP;

                FOR v_dep IN
                    SELECT id FROM public.alphabet_letters
                    WHERE category_id = p_entity_id AND is_published = true
                    ORDER BY id ASC FOR UPDATE
                LOOP
                    IF NOT p_cascade_dependents THEN
                        v_blockers := v_blockers || ('letter(' || v_dep.id::text || ')');
                    ELSE
                        RETURN QUERY SELECT * FROM public._editorial_unpublish_parent_impl(
                            'letter', v_dep.id, v_actor, true, p_stack || v_key
                        );
                    END IF;
                END LOOP;

            ELSIF p_entity_type = 'letter' THEN
                FOR v_dep IN
                    SELECT l.id
                    FROM public.lessons AS l
                    WHERE l.is_published = true
                      AND EXISTS (
                          SELECT 1
                          FROM public.lesson_steps AS ls
                          WHERE ls.lesson_id = l.id
                            AND ls.letter_id = p_entity_id
                      )
                    ORDER BY l.id ASC
                    FOR UPDATE OF l
                LOOP
                    IF NOT p_cascade_dependents THEN
                        v_blockers := v_blockers || ('lesson(' || v_dep.id::text || ')');
                    ELSE
                        RETURN QUERY SELECT * FROM public._editorial_unpublish_parent_impl(
                            'lesson', v_dep.id, v_actor, true, p_stack || v_key
                        );
                    END IF;
                END LOOP;

                FOR v_dep IN
                    SELECT w.id
                    FROM public.vocabulary_words AS w
                    WHERE w.is_published = true
                      AND EXISTS (
                          SELECT 1
                          FROM public.vocabulary_word_scripts AS ws
                          WHERE ws.word_id = w.id
                            AND ws.starting_letter_id = p_entity_id
                      )
                    ORDER BY w.id ASC
                    FOR UPDATE OF w
                LOOP
                    IF NOT p_cascade_dependents THEN
                        v_blockers := v_blockers || ('word(' || v_dep.id::text || ')');
                    ELSE
                        RETURN QUERY SELECT * FROM public._editorial_unpublish_parent_impl(
                            'word', v_dep.id, v_actor, true, p_stack || v_key
                        );
                    END IF;
                END LOOP;

            ELSIF p_entity_type = 'word' THEN
                FOR v_dep IN
                    SELECT l.id
                    FROM public.lessons AS l
                    WHERE l.is_published = true
                      AND EXISTS (
                          SELECT 1
                          FROM public.lesson_steps AS ls
                          WHERE ls.lesson_id = l.id
                            AND ls.word_id = p_entity_id
                      )
                    ORDER BY l.id ASC
                    FOR UPDATE OF l
                LOOP
                    IF NOT p_cascade_dependents THEN
                        v_blockers := v_blockers || ('lesson(' || v_dep.id::text || ')');
                    ELSE
                        RETURN QUERY SELECT * FROM public._editorial_unpublish_parent_impl(
                            'lesson', v_dep.id, v_actor, true, p_stack || v_key
                        );
                    END IF;
                END LOOP;

                FOR v_dep IN
                    SELECT id FROM public.example_sentences
                    WHERE word_id = p_entity_id AND is_published = true
                    ORDER BY id ASC FOR UPDATE
                LOOP
                    IF NOT p_cascade_dependents THEN
                        v_blockers := v_blockers || ('sentence(' || v_dep.id::text || ')');
                    ELSE
                        RETURN QUERY SELECT * FROM public._editorial_unpublish_parent_impl(
                            'sentence', v_dep.id, v_actor, true, p_stack || v_key
                        );
                    END IF;
                END LOOP;

            ELSIF p_entity_type = 'sentence' THEN
                FOR v_dep IN
                    SELECT l.id
                    FROM public.lessons AS l
                    WHERE l.is_published = true
                      AND EXISTS (
                          SELECT 1
                          FROM public.lesson_steps AS ls
                          WHERE ls.lesson_id = l.id
                            AND ls.sentence_id = p_entity_id
                      )
                    ORDER BY l.id ASC
                    FOR UPDATE OF l
                LOOP
                    IF NOT p_cascade_dependents THEN
                        v_blockers := v_blockers || ('lesson(' || v_dep.id::text || ')');
                    ELSE
                        RETURN QUERY SELECT * FROM public._editorial_unpublish_parent_impl(
                            'lesson', v_dep.id, v_actor, true, p_stack || v_key
                        );
                    END IF;
                END LOOP;
            END IF;

            IF pg_catalog.array_length(v_blockers, 1) IS NOT NULL THEN
                RAISE EXCEPTION
                    'UNPUBLISH_BLOCKED: Cannot unpublish % %; blocked by published dependents: %',
                    p_entity_type, p_entity_id, pg_catalog.array_to_string(v_blockers, ', ');
            END IF;

            IF p_entity_type = 'category' THEN
                UPDATE public.learning_categories
                SET is_published = false, updated_at = pg_catalog.clock_timestamp()
                WHERE id = p_entity_id AND is_published = true;
            ELSIF p_entity_type = 'letter' THEN
                UPDATE public.alphabet_letters
                SET is_published = false, updated_at = pg_catalog.clock_timestamp()
                WHERE id = p_entity_id AND is_published = true;
            ELSIF p_entity_type = 'word' THEN
                UPDATE public.vocabulary_words
                SET is_published = false, updated_at = pg_catalog.clock_timestamp()
                WHERE id = p_entity_id AND is_published = true;
            ELSIF p_entity_type = 'sentence' THEN
                UPDATE public.example_sentences
                SET is_published = false, updated_at = pg_catalog.clock_timestamp()
                WHERE id = p_entity_id AND is_published = true;
            ELSE
                UPDATE public.lessons
                SET is_published = false, updated_at = pg_catalog.clock_timestamp()
                WHERE id = p_entity_id AND is_published = true;
            END IF;

            IF FOUND THEN
                PERFORM public._editorial_record_audit(
                    p_entity_type,
                    p_entity_id,
                    NULL,
                    'unpublish_parent',
                    'is_published',
                    'True',
                    'False',
                    v_actor,
                    NULL
                );
                RETURN QUERY SELECT
                    p_entity_type,
                    p_entity_id,
                    NULL::public.punjabi_script,
                    'is_published'::text,
                    'True'::text,
                    'False'::text,
                    ('Unpublish ' || p_entity_type)::text;
            END IF;
        END;
        $$;
        """
    )

    op.execute(
        """
        CREATE FUNCTION public._editorial_unpublish_script_impl(
            p_entity_type text,
            p_entity_id uuid,
            p_script public.punjabi_script,
            p_actor text,
            p_force boolean DEFAULT false,
            p_cascade_dependents boolean DEFAULT false,
            p_stack text[] DEFAULT ARRAY[]::text[]
        )
        RETURNS TABLE (
            entity_type text,
            entity_id uuid,
            script public.punjabi_script,
            field_name text,
            old_value text,
            new_value text,
            reason text
        )
        LANGUAGE plpgsql
        SECURITY DEFINER
        SET search_path = pg_catalog, public
        AS $$
        DECLARE
            v_actor text;
            v_key text;
            v_parent_published boolean;
            v_script_published boolean;
            v_other_published_count integer := 0;
            v_dep RECORD;
            v_blockers text[] := ARRAY[]::text[];
        BEGIN
            v_actor := pg_catalog.btrim(COALESCE(p_actor, ''));
            IF pg_catalog.char_length(v_actor) = 0 THEN
                RAISE EXCEPTION 'PUBLISH_VALIDATION: Actor identity must be non-empty.';
            END IF;

            v_key := p_entity_type || '_script:' || p_entity_id::text || ':' || p_script::text;
            IF v_key = ANY(p_stack) THEN
                RETURN;
            END IF;

            -- Deterministic lock order: parent first, then script row.
            IF p_entity_type = 'category' THEN
                SELECT is_published INTO v_parent_published
                FROM public.learning_categories WHERE id = p_entity_id FOR UPDATE;
                IF NOT FOUND THEN
                    RAISE EXCEPTION 'PUBLISH_VALIDATION: % % not found.', p_entity_type, p_entity_id;
                END IF;
                SELECT s.is_published INTO v_script_published
                FROM public.learning_category_scripts AS s
                WHERE s.category_id = p_entity_id AND s.script = p_script FOR UPDATE;
            ELSIF p_entity_type = 'letter' THEN
                SELECT is_published INTO v_parent_published
                FROM public.alphabet_letters WHERE id = p_entity_id FOR UPDATE;
                IF NOT FOUND THEN
                    RAISE EXCEPTION 'PUBLISH_VALIDATION: % % not found.', p_entity_type, p_entity_id;
                END IF;
                SELECT s.is_published INTO v_script_published
                FROM public.alphabet_letter_scripts AS s
                WHERE s.letter_id = p_entity_id AND s.script = p_script FOR UPDATE;
            ELSIF p_entity_type = 'word' THEN
                SELECT is_published INTO v_parent_published
                FROM public.vocabulary_words WHERE id = p_entity_id FOR UPDATE;
                IF NOT FOUND THEN
                    RAISE EXCEPTION 'PUBLISH_VALIDATION: % % not found.', p_entity_type, p_entity_id;
                END IF;
                SELECT s.is_published INTO v_script_published
                FROM public.vocabulary_word_scripts AS s
                WHERE s.word_id = p_entity_id AND s.script = p_script FOR UPDATE;
            ELSIF p_entity_type = 'sentence' THEN
                SELECT is_published INTO v_parent_published
                FROM public.example_sentences WHERE id = p_entity_id FOR UPDATE;
                IF NOT FOUND THEN
                    RAISE EXCEPTION 'PUBLISH_VALIDATION: % % not found.', p_entity_type, p_entity_id;
                END IF;
                SELECT s.is_published INTO v_script_published
                FROM public.example_sentence_scripts AS s
                WHERE s.sentence_id = p_entity_id AND s.script = p_script FOR UPDATE;
            ELSIF p_entity_type = 'lesson' THEN
                SELECT is_published INTO v_parent_published
                FROM public.lessons WHERE id = p_entity_id FOR UPDATE;
                IF NOT FOUND THEN
                    RAISE EXCEPTION 'PUBLISH_VALIDATION: % % not found.', p_entity_type, p_entity_id;
                END IF;
                SELECT s.is_published INTO v_script_published
                FROM public.lesson_scripts AS s
                WHERE s.lesson_id = p_entity_id AND s.script = p_script FOR UPDATE;
            ELSE
                RAISE EXCEPTION 'PUBLISH_VALIDATION: Unsupported entity_type ''%''.', p_entity_type;
            END IF;

            IF NOT FOUND THEN
                RAISE EXCEPTION
                    'PUBLISH_VALIDATION: % % has no translation for script ''%''.',
                    p_entity_type, p_entity_id, p_script;
            END IF;
            IF NOT v_script_published THEN
                RETURN;
            END IF;

            IF p_entity_type = 'letter' THEN
                FOR v_dep IN
                    SELECT ls.lesson_id, ls.script
                    FROM public.lesson_scripts AS ls
                    WHERE ls.script = p_script
                      AND ls.is_published = true
                      AND EXISTS (
                          SELECT 1
                          FROM public.lesson_steps AS st
                          WHERE st.lesson_id = ls.lesson_id
                            AND st.letter_id = p_entity_id
                      )
                    ORDER BY ls.lesson_id ASC
                    FOR UPDATE OF ls
                LOOP
                    IF NOT p_cascade_dependents THEN
                        v_blockers := v_blockers || (
                            'lesson_script(' || v_dep.lesson_id::text || ', ' || v_dep.script::text || ')'
                        );
                    ELSE
                        RETURN QUERY SELECT * FROM public._editorial_unpublish_script_impl(
                            'lesson', v_dep.lesson_id, v_dep.script, v_actor, false, true, p_stack || v_key
                        );
                    END IF;
                END LOOP;

                FOR v_dep IN
                    SELECT ws.word_id, ws.script
                    FROM public.vocabulary_word_scripts AS ws
                    WHERE ws.starting_letter_id = p_entity_id
                      AND ws.script = p_script
                      AND ws.is_published = true
                    ORDER BY ws.word_id ASC
                    FOR UPDATE
                LOOP
                    IF NOT p_cascade_dependents THEN
                        v_blockers := v_blockers || (
                            'word_script(' || v_dep.word_id::text || ', ' || v_dep.script::text || ')'
                        );
                    ELSE
                        RETURN QUERY SELECT * FROM public._editorial_unpublish_script_impl(
                            'word', v_dep.word_id, v_dep.script, v_actor, false, true, p_stack || v_key
                        );
                    END IF;
                END LOOP;

            ELSIF p_entity_type = 'word' THEN
                FOR v_dep IN
                    SELECT ls.lesson_id, ls.script
                    FROM public.lesson_scripts AS ls
                    WHERE ls.script = p_script
                      AND ls.is_published = true
                      AND EXISTS (
                          SELECT 1
                          FROM public.lesson_steps AS st
                          WHERE st.lesson_id = ls.lesson_id
                            AND st.word_id = p_entity_id
                      )
                    ORDER BY ls.lesson_id ASC
                    FOR UPDATE OF ls
                LOOP
                    IF NOT p_cascade_dependents THEN
                        v_blockers := v_blockers || (
                            'lesson_script(' || v_dep.lesson_id::text || ', ' || v_dep.script::text || ')'
                        );
                    ELSE
                        RETURN QUERY SELECT * FROM public._editorial_unpublish_script_impl(
                            'lesson', v_dep.lesson_id, v_dep.script, v_actor, false, true, p_stack || v_key
                        );
                    END IF;
                END LOOP;

            ELSIF p_entity_type = 'sentence' THEN
                FOR v_dep IN
                    SELECT ls.lesson_id, ls.script
                    FROM public.lesson_scripts AS ls
                    WHERE ls.script = p_script
                      AND ls.is_published = true
                      AND EXISTS (
                          SELECT 1
                          FROM public.lesson_steps AS st
                          WHERE st.lesson_id = ls.lesson_id
                            AND st.sentence_id = p_entity_id
                      )
                    ORDER BY ls.lesson_id ASC
                    FOR UPDATE OF ls
                LOOP
                    IF NOT p_cascade_dependents THEN
                        v_blockers := v_blockers || (
                            'lesson_script(' || v_dep.lesson_id::text || ', ' || v_dep.script::text || ')'
                        );
                    ELSE
                        RETURN QUERY SELECT * FROM public._editorial_unpublish_script_impl(
                            'lesson', v_dep.lesson_id, v_dep.script, v_actor, false, true, p_stack || v_key
                        );
                    END IF;
                END LOOP;
            END IF;

            IF pg_catalog.array_length(v_blockers, 1) IS NOT NULL THEN
                RAISE EXCEPTION
                    'UNPUBLISH_BLOCKED: Cannot unpublish %_script (%, %); blocked by published dependents: %',
                    p_entity_type, p_entity_id, p_script, pg_catalog.array_to_string(v_blockers, ', ');
            END IF;

            IF p_entity_type = 'category' THEN
                SELECT count(*) INTO v_other_published_count
                FROM public.learning_category_scripts AS s
                WHERE s.category_id = p_entity_id
                  AND s.script <> p_script
                  AND s.is_published = true
                  AND s.review_status = 'approved'::public.review_status;
            ELSIF p_entity_type = 'letter' THEN
                SELECT count(*) INTO v_other_published_count
                FROM public.alphabet_letter_scripts AS s
                WHERE s.letter_id = p_entity_id
                  AND s.script <> p_script
                  AND s.is_published = true
                  AND s.review_status = 'approved'::public.review_status;
            ELSIF p_entity_type = 'word' THEN
                SELECT count(*) INTO v_other_published_count
                FROM public.vocabulary_word_scripts AS s
                WHERE s.word_id = p_entity_id
                  AND s.script <> p_script
                  AND s.is_published = true
                  AND s.review_status = 'approved'::public.review_status;
            ELSIF p_entity_type = 'sentence' THEN
                SELECT count(*) INTO v_other_published_count
                FROM public.example_sentence_scripts AS s
                WHERE s.sentence_id = p_entity_id
                  AND s.script <> p_script
                  AND s.is_published = true
                  AND s.review_status = 'approved'::public.review_status;
            ELSE
                SELECT count(*) INTO v_other_published_count
                FROM public.lesson_scripts AS s
                WHERE s.lesson_id = p_entity_id
                  AND s.script <> p_script
                  AND s.is_published = true
                  AND s.review_status = 'approved'::public.review_status;
            END IF;

            IF v_parent_published AND v_other_published_count = 0 THEN
                IF p_cascade_dependents AND NOT p_force THEN
                    RETURN QUERY SELECT * FROM public._editorial_unpublish_parent_impl(
                        p_entity_type, p_entity_id, v_actor, true, ARRAY[]::text[]
                    );
                ELSIF NOT p_force THEN
                    RAISE EXCEPTION
                        'UNPUBLISH_BLOCKED: Cannot unpublish last published script (%) on published % % without --force.',
                        p_script, p_entity_type, p_entity_id;
                END IF;
            END IF;

            IF p_entity_type = 'category' THEN
                UPDATE public.learning_category_scripts AS s
                SET is_published = false, updated_at = pg_catalog.clock_timestamp()
                WHERE s.category_id = p_entity_id AND s.script = p_script AND s.is_published = true;
            ELSIF p_entity_type = 'letter' THEN
                UPDATE public.alphabet_letter_scripts AS s
                SET is_published = false, updated_at = pg_catalog.clock_timestamp()
                WHERE s.letter_id = p_entity_id AND s.script = p_script AND s.is_published = true;
            ELSIF p_entity_type = 'word' THEN
                UPDATE public.vocabulary_word_scripts AS s
                SET is_published = false, updated_at = pg_catalog.clock_timestamp()
                WHERE s.word_id = p_entity_id AND s.script = p_script AND s.is_published = true;
            ELSIF p_entity_type = 'sentence' THEN
                UPDATE public.example_sentence_scripts AS s
                SET is_published = false, updated_at = pg_catalog.clock_timestamp()
                WHERE s.sentence_id = p_entity_id AND s.script = p_script AND s.is_published = true;
            ELSE
                UPDATE public.lesson_scripts AS s
                SET is_published = false, updated_at = pg_catalog.clock_timestamp()
                WHERE s.lesson_id = p_entity_id AND s.script = p_script AND s.is_published = true;
            END IF;

            IF FOUND THEN
                PERFORM public._editorial_record_audit(
                    p_entity_type || '_script',
                    p_entity_id,
                    p_script,
                    'unpublish_script',
                    'is_published',
                    'True',
                    'False',
                    v_actor,
                    NULL
                );
                RETURN QUERY SELECT
                    (p_entity_type || '_script')::text,
                    p_entity_id,
                    p_script,
                    'is_published'::text,
                    'True'::text,
                    'False'::text,
                    'Unpublish script translation'::text;
            END IF;
        END;
        $$;
        """
    )

    # 5. Public SECURITY DEFINER entrypoints callable only by lokvirsa_publisher.
    op.execute(
        """
        CREATE FUNCTION public.editorial_transition_script_review(
            p_entity_type text,
            p_entity_id uuid,
            p_script public.punjabi_script,
            p_to_status public.review_status,
            p_reviewer text,
            p_notes text DEFAULT NULL,
            p_force boolean DEFAULT false,
            p_cascade_dependents boolean DEFAULT false
        )
        RETURNS TABLE (
            entity_type text,
            entity_id uuid,
            script public.punjabi_script,
            field_name text,
            old_value text,
            new_value text,
            reason text
        )
        LANGUAGE plpgsql
        SECURITY DEFINER
        SET search_path = pg_catalog, public
        AS $$
        DECLARE
            v_reviewer text;
            v_notes_clean text;
            v_now timestamptz := pg_catalog.clock_timestamp();
            v_current public.review_status;
            v_is_published boolean;
            v_existing_notes text;
            v_new_notes text;
            v_entry text;
        BEGIN
            v_reviewer := pg_catalog.btrim(COALESCE(p_reviewer, ''));
            IF pg_catalog.char_length(v_reviewer) = 0 THEN
                RAISE EXCEPTION 'PUBLISH_VALIDATION: Reviewer identity must be non-empty.';
            END IF;

            IF p_entity_type = 'category' THEN
                PERFORM 1 FROM public.learning_categories WHERE id = p_entity_id FOR UPDATE;
                IF NOT FOUND THEN
                    RAISE EXCEPTION 'PUBLISH_VALIDATION: % % not found.', p_entity_type, p_entity_id;
                END IF;
                SELECT s.review_status, s.is_published, s.review_notes
                INTO v_current, v_is_published, v_existing_notes
                FROM public.learning_category_scripts AS s
                WHERE s.category_id = p_entity_id AND s.script = p_script FOR UPDATE;
            ELSIF p_entity_type = 'letter' THEN
                PERFORM 1 FROM public.alphabet_letters WHERE id = p_entity_id FOR UPDATE;
                IF NOT FOUND THEN
                    RAISE EXCEPTION 'PUBLISH_VALIDATION: % % not found.', p_entity_type, p_entity_id;
                END IF;
                SELECT s.review_status, s.is_published, s.review_notes
                INTO v_current, v_is_published, v_existing_notes
                FROM public.alphabet_letter_scripts AS s
                WHERE s.letter_id = p_entity_id AND s.script = p_script FOR UPDATE;
            ELSIF p_entity_type = 'word' THEN
                PERFORM 1 FROM public.vocabulary_words WHERE id = p_entity_id FOR UPDATE;
                IF NOT FOUND THEN
                    RAISE EXCEPTION 'PUBLISH_VALIDATION: % % not found.', p_entity_type, p_entity_id;
                END IF;
                SELECT s.review_status, s.is_published, s.review_notes
                INTO v_current, v_is_published, v_existing_notes
                FROM public.vocabulary_word_scripts AS s
                WHERE s.word_id = p_entity_id AND s.script = p_script FOR UPDATE;
            ELSIF p_entity_type = 'sentence' THEN
                PERFORM 1 FROM public.example_sentences WHERE id = p_entity_id FOR UPDATE;
                IF NOT FOUND THEN
                    RAISE EXCEPTION 'PUBLISH_VALIDATION: % % not found.', p_entity_type, p_entity_id;
                END IF;
                SELECT s.review_status, s.is_published, s.review_notes
                INTO v_current, v_is_published, v_existing_notes
                FROM public.example_sentence_scripts AS s
                WHERE s.sentence_id = p_entity_id AND s.script = p_script FOR UPDATE;
            ELSIF p_entity_type = 'lesson' THEN
                PERFORM 1 FROM public.lessons WHERE id = p_entity_id FOR UPDATE;
                IF NOT FOUND THEN
                    RAISE EXCEPTION 'PUBLISH_VALIDATION: % % not found.', p_entity_type, p_entity_id;
                END IF;
                SELECT s.review_status, s.is_published, s.review_notes
                INTO v_current, v_is_published, v_existing_notes
                FROM public.lesson_scripts AS s
                WHERE s.lesson_id = p_entity_id AND s.script = p_script FOR UPDATE;
            ELSE
                RAISE EXCEPTION 'PUBLISH_VALIDATION: Unsupported entity_type ''%''.', p_entity_type;
            END IF;

            IF NOT FOUND THEN
                RAISE EXCEPTION
                    'PUBLISH_VALIDATION: % % has no translation for script ''%''.',
                    p_entity_type, p_entity_id, p_script;
            END IF;

            IF NOT (
                (v_current = 'draft'::public.review_status AND p_to_status = 'in_review'::public.review_status)
                OR (v_current = 'in_review'::public.review_status AND p_to_status IN ('approved'::public.review_status, 'draft'::public.review_status))
                OR (v_current = 'approved'::public.review_status AND p_to_status = 'draft'::public.review_status)
            ) THEN
                RAISE EXCEPTION
                    'INVALID_REVIEW_TRANSITION: Transition ''%'' -> ''%'' is not allowed on %_scripts (%, %).',
                    v_current, p_to_status, p_entity_type, p_entity_id, p_script;
            END IF;

            IF v_current = 'approved'::public.review_status
               AND p_to_status = 'draft'::public.review_status
               AND v_is_published THEN
                RETURN QUERY SELECT * FROM public._editorial_unpublish_script_impl(
                    p_entity_type, p_entity_id, p_script, v_reviewer, p_force, p_cascade_dependents, ARRAY[]::text[]
                );
            END IF;

            v_notes_clean := pg_catalog.btrim(COALESCE(p_notes, ''));
            IF pg_catalog.char_length(v_notes_clean) > 0 THEN
                v_entry := '[' || pg_catalog.to_char(v_now AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS.US"+00:00"')
                    || '] ' || v_reviewer || ': ' || v_notes_clean;
                IF v_existing_notes IS NOT NULL AND pg_catalog.char_length(v_existing_notes) > 0 THEN
                    v_new_notes := v_existing_notes || E'\n' || v_entry;
                ELSE
                    v_new_notes := v_entry;
                END IF;
            ELSE
                v_notes_clean := NULL;
                v_new_notes := v_existing_notes;
            END IF;

            IF p_entity_type = 'category' THEN
                UPDATE public.learning_category_scripts AS s
                SET review_status = p_to_status, reviewed_by = v_reviewer, reviewed_at = v_now,
                    review_notes = v_new_notes, updated_at = v_now
                WHERE s.category_id = p_entity_id AND s.script = p_script;
            ELSIF p_entity_type = 'letter' THEN
                UPDATE public.alphabet_letter_scripts AS s
                SET review_status = p_to_status, reviewed_by = v_reviewer, reviewed_at = v_now,
                    review_notes = v_new_notes, updated_at = v_now
                WHERE s.letter_id = p_entity_id AND s.script = p_script;
            ELSIF p_entity_type = 'word' THEN
                UPDATE public.vocabulary_word_scripts AS s
                SET review_status = p_to_status, reviewed_by = v_reviewer, reviewed_at = v_now,
                    review_notes = v_new_notes, updated_at = v_now
                WHERE s.word_id = p_entity_id AND s.script = p_script;
            ELSIF p_entity_type = 'sentence' THEN
                UPDATE public.example_sentence_scripts AS s
                SET review_status = p_to_status, reviewed_by = v_reviewer, reviewed_at = v_now,
                    review_notes = v_new_notes, updated_at = v_now
                WHERE s.sentence_id = p_entity_id AND s.script = p_script;
            ELSE
                UPDATE public.lesson_scripts AS s
                SET review_status = p_to_status, reviewed_by = v_reviewer, reviewed_at = v_now,
                    review_notes = v_new_notes, updated_at = v_now
                WHERE s.lesson_id = p_entity_id AND s.script = p_script;
            END IF;

            PERFORM public._editorial_record_audit(
                p_entity_type || '_script',
                p_entity_id,
                p_script,
                'review_transition',
                'review_status',
                v_current::text,
                p_to_status::text,
                v_reviewer,
                v_notes_clean
            );
            RETURN QUERY SELECT
                (p_entity_type || '_script')::text,
                p_entity_id,
                p_script,
                'review_status'::text,
                v_current::text,
                p_to_status::text,
                ('Review transition by ' || v_reviewer)::text;
        END;
        $$;
        """
    )

    op.execute(
        """
        CREATE FUNCTION public.editorial_publish_script(
            p_entity_type text,
            p_entity_id uuid,
            p_script public.punjabi_script,
            p_actor text
        )
        RETURNS TABLE (
            entity_type text,
            entity_id uuid,
            script public.punjabi_script,
            field_name text,
            old_value text,
            new_value text,
            reason text
        )
        LANGUAGE plpgsql
        SECURITY DEFINER
        SET search_path = pg_catalog, public
        AS $$
        DECLARE
            v_actor text;
            v_status public.review_status;
            v_reviewed_by text;
            v_is_published boolean;
            v_starting_letter_id uuid;
            v_letter_published boolean;
            v_letter_script_status public.review_status;
            v_letter_script_published boolean;
        BEGIN
            v_actor := pg_catalog.btrim(COALESCE(p_actor, ''));
            IF pg_catalog.char_length(v_actor) = 0 THEN
                RAISE EXCEPTION 'PUBLISH_VALIDATION: Actor identity must be non-empty.';
            END IF;

            IF p_entity_type = 'category' THEN
                PERFORM 1 FROM public.learning_categories WHERE id = p_entity_id FOR UPDATE;
                IF NOT FOUND THEN
                    RAISE EXCEPTION 'PUBLISH_VALIDATION: % % not found.', p_entity_type, p_entity_id;
                END IF;
                SELECT s.review_status, s.reviewed_by, s.is_published
                INTO v_status, v_reviewed_by, v_is_published
                FROM public.learning_category_scripts AS s
                WHERE s.category_id = p_entity_id AND s.script = p_script FOR UPDATE;
            ELSIF p_entity_type = 'letter' THEN
                PERFORM 1 FROM public.alphabet_letters WHERE id = p_entity_id FOR UPDATE;
                IF NOT FOUND THEN
                    RAISE EXCEPTION 'PUBLISH_VALIDATION: % % not found.', p_entity_type, p_entity_id;
                END IF;
                SELECT s.review_status, s.reviewed_by, s.is_published
                INTO v_status, v_reviewed_by, v_is_published
                FROM public.alphabet_letter_scripts AS s
                WHERE s.letter_id = p_entity_id AND s.script = p_script FOR UPDATE;
            ELSIF p_entity_type = 'word' THEN
                PERFORM 1 FROM public.vocabulary_words WHERE id = p_entity_id FOR UPDATE;
                IF NOT FOUND THEN
                    RAISE EXCEPTION 'PUBLISH_VALIDATION: % % not found.', p_entity_type, p_entity_id;
                END IF;
                SELECT s.review_status, s.reviewed_by, s.is_published, s.starting_letter_id
                INTO v_status, v_reviewed_by, v_is_published, v_starting_letter_id
                FROM public.vocabulary_word_scripts AS s
                WHERE s.word_id = p_entity_id AND s.script = p_script FOR UPDATE;
            ELSIF p_entity_type = 'sentence' THEN
                PERFORM 1 FROM public.example_sentences WHERE id = p_entity_id FOR UPDATE;
                IF NOT FOUND THEN
                    RAISE EXCEPTION 'PUBLISH_VALIDATION: % % not found.', p_entity_type, p_entity_id;
                END IF;
                SELECT s.review_status, s.reviewed_by, s.is_published
                INTO v_status, v_reviewed_by, v_is_published
                FROM public.example_sentence_scripts AS s
                WHERE s.sentence_id = p_entity_id AND s.script = p_script FOR UPDATE;
            ELSIF p_entity_type = 'lesson' THEN
                PERFORM 1 FROM public.lessons WHERE id = p_entity_id FOR UPDATE;
                IF NOT FOUND THEN
                    RAISE EXCEPTION 'PUBLISH_VALIDATION: % % not found.', p_entity_type, p_entity_id;
                END IF;
                SELECT s.review_status, s.reviewed_by, s.is_published
                INTO v_status, v_reviewed_by, v_is_published
                FROM public.lesson_scripts AS s
                WHERE s.lesson_id = p_entity_id AND s.script = p_script FOR UPDATE;
            ELSE
                RAISE EXCEPTION 'PUBLISH_VALIDATION: Unsupported entity_type ''%''.', p_entity_type;
            END IF;

            IF NOT FOUND THEN
                RAISE EXCEPTION
                    'PUBLISH_VALIDATION: % % has no translation for script ''%''.',
                    p_entity_type, p_entity_id, p_script;
            END IF;

            IF v_status <> 'approved'::public.review_status THEN
                RAISE EXCEPTION
                    'PUBLISH_VALIDATION: Cannot publish %_script (%, %): review_status is ''%'', expected ''approved''.',
                    p_entity_type, p_entity_id, p_script, v_status;
            END IF;
            IF pg_catalog.char_length(pg_catalog.btrim(COALESCE(v_reviewed_by, ''))) = 0 THEN
                RAISE EXCEPTION
                    'PUBLISH_VALIDATION: Cannot publish %_script (%, %): approved script is missing reviewer identity.',
                    p_entity_type, p_entity_id, p_script;
            END IF;

            IF p_entity_type = 'word' AND v_starting_letter_id IS NOT NULL THEN
                SELECT is_published INTO v_letter_published
                FROM public.alphabet_letters WHERE id = v_starting_letter_id FOR UPDATE;
                IF NOT FOUND THEN
                    RAISE EXCEPTION 'PUBLISH_VALIDATION: letter % not found.', v_starting_letter_id;
                END IF;
                IF NOT v_letter_published THEN
                    RAISE EXCEPTION
                        'PUBLISH_VALIDATION: Word % (%) references unpublished starting_letter_id %.',
                        p_entity_id, p_script, v_starting_letter_id;
                END IF;
                SELECT s.review_status, s.is_published
                INTO v_letter_script_status, v_letter_script_published
                FROM public.alphabet_letter_scripts AS s
                WHERE s.letter_id = v_starting_letter_id AND s.script = p_script FOR UPDATE;
                IF NOT FOUND OR v_letter_script_status <> 'approved'::public.review_status OR NOT v_letter_script_published THEN
                    RAISE EXCEPTION
                        'PUBLISH_VALIDATION: Word % (%) starting_letter_id % is not approved and published in ''%''.',
                        p_entity_id, p_script, v_starting_letter_id, p_script;
                END IF;
            END IF;

            IF p_entity_type = 'lesson' THEN
                PERFORM public._editorial_validate_lesson_steps(p_entity_id, p_script);
            END IF;

            IF v_is_published THEN
                RETURN;
            END IF;

            IF p_entity_type = 'category' THEN
                UPDATE public.learning_category_scripts AS s
                SET is_published = true, updated_at = pg_catalog.clock_timestamp()
                WHERE s.category_id = p_entity_id AND s.script = p_script;
            ELSIF p_entity_type = 'letter' THEN
                UPDATE public.alphabet_letter_scripts AS s
                SET is_published = true, updated_at = pg_catalog.clock_timestamp()
                WHERE s.letter_id = p_entity_id AND s.script = p_script;
            ELSIF p_entity_type = 'word' THEN
                UPDATE public.vocabulary_word_scripts AS s
                SET is_published = true, updated_at = pg_catalog.clock_timestamp()
                WHERE s.word_id = p_entity_id AND s.script = p_script;
            ELSIF p_entity_type = 'sentence' THEN
                UPDATE public.example_sentence_scripts AS s
                SET is_published = true, updated_at = pg_catalog.clock_timestamp()
                WHERE s.sentence_id = p_entity_id AND s.script = p_script;
            ELSE
                UPDATE public.lesson_scripts AS s
                SET is_published = true, updated_at = pg_catalog.clock_timestamp()
                WHERE s.lesson_id = p_entity_id AND s.script = p_script;
            END IF;

            PERFORM public._editorial_record_audit(
                p_entity_type || '_script',
                p_entity_id,
                p_script,
                'publish_script',
                'is_published',
                'False',
                'True',
                v_actor,
                NULL
            );
            RETURN QUERY SELECT
                (p_entity_type || '_script')::text,
                p_entity_id,
                p_script,
                'is_published'::text,
                'False'::text,
                'True'::text,
                'Publish approved script translation'::text;
        END;
        $$;
        """
    )

    op.execute(
        """
        CREATE FUNCTION public.editorial_publish_parent(
            p_entity_type text,
            p_entity_id uuid,
            p_actor text
        )
        RETURNS TABLE (
            entity_type text,
            entity_id uuid,
            script public.punjabi_script,
            field_name text,
            old_value text,
            new_value text,
            reason text
        )
        LANGUAGE plpgsql
        SECURITY DEFINER
        SET search_path = pg_catalog, public
        AS $$
        DECLARE
            v_actor text;
            v_is_published boolean;
            v_category_id uuid;
            v_word_id uuid;
            v_dep_published boolean;
            v_pub_count integer := 0;
            v_native_count integer := 0;
            v_ws RECORD;
            v_ls RECORD;
        BEGIN
            v_actor := pg_catalog.btrim(COALESCE(p_actor, ''));
            IF pg_catalog.char_length(v_actor) = 0 THEN
                RAISE EXCEPTION 'PUBLISH_VALIDATION: Actor identity must be non-empty.';
            END IF;

            IF p_entity_type = 'category' THEN
                SELECT is_published INTO v_is_published
                FROM public.learning_categories WHERE id = p_entity_id FOR UPDATE;
                IF NOT FOUND THEN
                    RAISE EXCEPTION 'PUBLISH_VALIDATION: category % not found.', p_entity_id;
                END IF;
                SELECT count(*) INTO v_pub_count
                FROM public.learning_category_scripts
                WHERE category_id = p_entity_id
                  AND is_published = true AND review_status = 'approved'::public.review_status;
                IF v_pub_count = 0 THEN
                    RAISE EXCEPTION
                        'PUBLISH_VALIDATION: Category % requires at least one approved and published script.',
                        p_entity_id;
                END IF;

            ELSIF p_entity_type = 'letter' THEN
                SELECT is_published, category_id INTO v_is_published, v_category_id
                FROM public.alphabet_letters WHERE id = p_entity_id FOR UPDATE;
                IF NOT FOUND THEN
                    RAISE EXCEPTION 'PUBLISH_VALIDATION: letter % not found.', p_entity_id;
                END IF;
                SELECT is_published INTO v_dep_published
                FROM public.learning_categories WHERE id = v_category_id FOR UPDATE;
                IF NOT v_dep_published THEN
                    RAISE EXCEPTION
                        'PUBLISH_VALIDATION: Letter % cannot be published while category % is unpublished.',
                        p_entity_id, v_category_id;
                END IF;
                SELECT count(*) INTO v_native_count
                FROM public.alphabet_letter_scripts AS s
                WHERE s.letter_id = p_entity_id
                  AND s.is_published = true
                  AND s.review_status = 'approved'::public.review_status
                  AND s.script IN ('shahmukhi'::public.punjabi_script, 'gurmukhi'::public.punjabi_script);
                IF v_native_count = 0 THEN
                    RAISE EXCEPTION
                        'PUBLISH_VALIDATION: Letter % requires at least one approved and published native script (shahmukhi or gurmukhi).',
                        p_entity_id;
                END IF;

            ELSIF p_entity_type = 'word' THEN
                SELECT is_published, category_id INTO v_is_published, v_category_id
                FROM public.vocabulary_words WHERE id = p_entity_id FOR UPDATE;
                IF NOT FOUND THEN
                    RAISE EXCEPTION 'PUBLISH_VALIDATION: word % not found.', p_entity_id;
                END IF;
                SELECT is_published INTO v_dep_published
                FROM public.learning_categories WHERE id = v_category_id FOR UPDATE;
                IF NOT v_dep_published THEN
                    RAISE EXCEPTION
                        'PUBLISH_VALIDATION: Word % cannot be published while category % is unpublished.',
                        p_entity_id, v_category_id;
                END IF;
                FOR v_ws IN
                    SELECT ws.script, ws.starting_letter_id
                    FROM public.vocabulary_word_scripts AS ws
                    WHERE ws.word_id = p_entity_id
                      AND ws.is_published = true AND ws.review_status = 'approved'::public.review_status
                    ORDER BY ws.script ASC
                    FOR UPDATE
                LOOP
                    v_pub_count := v_pub_count + 1;
                    IF v_ws.starting_letter_id IS NOT NULL THEN
                        SELECT is_published INTO v_dep_published
                        FROM public.alphabet_letters WHERE id = v_ws.starting_letter_id FOR UPDATE;
                        IF NOT FOUND OR NOT v_dep_published THEN
                            RAISE EXCEPTION
                                'PUBLISH_VALIDATION: Word % (%) references unpublished starting_letter_id %.',
                                p_entity_id, v_ws.script, v_ws.starting_letter_id;
                        END IF;
                    END IF;
                END LOOP;
                IF v_pub_count = 0 THEN
                    RAISE EXCEPTION
                        'PUBLISH_VALIDATION: Word % requires at least one approved and published script.',
                        p_entity_id;
                END IF;

            ELSIF p_entity_type = 'sentence' THEN
                SELECT is_published, word_id INTO v_is_published, v_word_id
                FROM public.example_sentences WHERE id = p_entity_id FOR UPDATE;
                IF NOT FOUND THEN
                    RAISE EXCEPTION 'PUBLISH_VALIDATION: sentence % not found.', p_entity_id;
                END IF;
                SELECT is_published INTO v_dep_published
                FROM public.vocabulary_words WHERE id = v_word_id FOR UPDATE;
                IF NOT v_dep_published THEN
                    RAISE EXCEPTION
                        'PUBLISH_VALIDATION: Sentence % cannot be published while word % is unpublished.',
                        p_entity_id, v_word_id;
                END IF;
                SELECT count(*) INTO v_pub_count
                FROM public.example_sentence_scripts
                WHERE sentence_id = p_entity_id
                  AND is_published = true AND review_status = 'approved'::public.review_status;
                IF v_pub_count = 0 THEN
                    RAISE EXCEPTION
                        'PUBLISH_VALIDATION: Sentence % requires at least one approved and published script.',
                        p_entity_id;
                END IF;

            ELSIF p_entity_type = 'lesson' THEN
                SELECT is_published, category_id INTO v_is_published, v_category_id
                FROM public.lessons WHERE id = p_entity_id FOR UPDATE;
                IF NOT FOUND THEN
                    RAISE EXCEPTION 'PUBLISH_VALIDATION: lesson % not found.', p_entity_id;
                END IF;
                SELECT is_published INTO v_dep_published
                FROM public.learning_categories WHERE id = v_category_id FOR UPDATE;
                IF NOT v_dep_published THEN
                    RAISE EXCEPTION
                        'PUBLISH_VALIDATION: Lesson % cannot be published while category % is unpublished.',
                        p_entity_id, v_category_id;
                END IF;
                FOR v_ls IN
                    SELECT ls.script
                    FROM public.lesson_scripts AS ls
                    WHERE ls.lesson_id = p_entity_id
                      AND ls.is_published = true AND ls.review_status = 'approved'::public.review_status
                    ORDER BY ls.script ASC
                    FOR UPDATE
                LOOP
                    v_pub_count := v_pub_count + 1;
                    PERFORM public._editorial_validate_lesson_steps(p_entity_id, v_ls.script);
                END LOOP;
                IF v_pub_count = 0 THEN
                    RAISE EXCEPTION
                        'PUBLISH_VALIDATION: Lesson % requires at least one approved and published lesson script.',
                        p_entity_id;
                END IF;

            ELSE
                RAISE EXCEPTION 'PUBLISH_VALIDATION: Unsupported entity_type ''%''.', p_entity_type;
            END IF;

            IF v_is_published THEN
                RETURN;
            END IF;

            IF p_entity_type = 'category' THEN
                UPDATE public.learning_categories
                SET is_published = true, updated_at = pg_catalog.clock_timestamp()
                WHERE id = p_entity_id;
            ELSIF p_entity_type = 'letter' THEN
                UPDATE public.alphabet_letters
                SET is_published = true, updated_at = pg_catalog.clock_timestamp()
                WHERE id = p_entity_id;
            ELSIF p_entity_type = 'word' THEN
                UPDATE public.vocabulary_words
                SET is_published = true, updated_at = pg_catalog.clock_timestamp()
                WHERE id = p_entity_id;
            ELSIF p_entity_type = 'sentence' THEN
                UPDATE public.example_sentences
                SET is_published = true, updated_at = pg_catalog.clock_timestamp()
                WHERE id = p_entity_id;
            ELSE
                UPDATE public.lessons
                SET is_published = true, updated_at = pg_catalog.clock_timestamp()
                WHERE id = p_entity_id;
            END IF;

            PERFORM public._editorial_record_audit(
                p_entity_type,
                p_entity_id,
                NULL,
                'publish_parent',
                'is_published',
                'False',
                'True',
                v_actor,
                NULL
            );
            RETURN QUERY SELECT
                p_entity_type,
                p_entity_id,
                NULL::public.punjabi_script,
                'is_published'::text,
                'False'::text,
                'True'::text,
                ('Publish ' || p_entity_type)::text;
        END;
        $$;
        """
    )

    op.execute(
        """
        CREATE FUNCTION public.editorial_unpublish_script(
            p_entity_type text,
            p_entity_id uuid,
            p_script public.punjabi_script,
            p_actor text,
            p_force boolean DEFAULT false,
            p_cascade_dependents boolean DEFAULT false
        )
        RETURNS TABLE (
            entity_type text,
            entity_id uuid,
            script public.punjabi_script,
            field_name text,
            old_value text,
            new_value text,
            reason text
        )
        LANGUAGE plpgsql
        SECURITY DEFINER
        SET search_path = pg_catalog, public
        AS $$
        BEGIN
            RETURN QUERY SELECT * FROM public._editorial_unpublish_script_impl(
                p_entity_type, p_entity_id, p_script, p_actor, p_force, p_cascade_dependents, ARRAY[]::text[]
            );
        END;
        $$;
        """
    )

    op.execute(
        """
        CREATE FUNCTION public.editorial_unpublish_parent(
            p_entity_type text,
            p_entity_id uuid,
            p_actor text,
            p_cascade_dependents boolean DEFAULT false
        )
        RETURNS TABLE (
            entity_type text,
            entity_id uuid,
            script public.punjabi_script,
            field_name text,
            old_value text,
            new_value text,
            reason text
        )
        LANGUAGE plpgsql
        SECURITY DEFINER
        SET search_path = pg_catalog, public
        AS $$
        BEGIN
            RETURN QUERY SELECT * FROM public._editorial_unpublish_parent_impl(
                p_entity_type, p_entity_id, p_actor, p_cascade_dependents, ARRAY[]::text[]
            );
        END;
        $$;
        """
    )

    # 6. Lock down EXECUTE privileges on all functions.
    op.execute(
        "REVOKE ALL ON FUNCTION public.prevent_editorial_audit_log_mutation() "
        "FROM PUBLIC, anon, authenticated, lokvirsa_publisher;"
    )
    for fn_sig in _INTERNAL_FUNCTIONS:
        op.execute(
            f"REVOKE ALL ON FUNCTION {fn_sig} "
            "FROM PUBLIC, anon, authenticated, lokvirsa_publisher;"
        )
    for fn_sig in _PUBLIC_FUNCTIONS:
        op.execute(f"REVOKE ALL ON FUNCTION {fn_sig} FROM PUBLIC;")
        op.execute(f"REVOKE ALL ON FUNCTION {fn_sig} FROM anon, authenticated;")
        op.execute(f"GRANT EXECUTE ON FUNCTION {fn_sig} TO lokvirsa_publisher;")


def downgrade() -> None:
    for fn_sig in reversed(_PUBLIC_FUNCTIONS):
        op.execute(f"REVOKE EXECUTE ON FUNCTION {fn_sig} FROM lokvirsa_publisher;")
        op.execute(f"DROP FUNCTION IF EXISTS {fn_sig};")

    for fn_sig in reversed(_INTERNAL_FUNCTIONS):
        op.execute(f"DROP FUNCTION IF EXISTS {fn_sig};")

    for table in reversed(_ALL_PROTECTED_TABLES):
        op.execute(f"DROP POLICY IF EXISTS {table}_publisher_select ON public.{table};")
        op.execute(f"REVOKE SELECT ON TABLE public.{table} FROM lokvirsa_publisher;")

    op.execute("REVOKE USAGE ON SCHEMA public FROM lokvirsa_publisher;")

    op.execute(
        "DROP TRIGGER IF EXISTS trg_editorial_audit_logs_immutable ON public.editorial_audit_logs;"
    )
    op.execute("DROP FUNCTION IF EXISTS public.prevent_editorial_audit_log_mutation();")
    op.drop_column("editorial_audit_logs", "db_session_user", schema="public")
    # Intentionally preserve lokvirsa_publisher role on downgrade so pre-existing
    # or operator-managed role accounts are never dropped automatically.

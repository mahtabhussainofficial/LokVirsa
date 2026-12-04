# LokVirsa — Editorial Publishing Security & Least-Privilege Role Proposal

> **Status:** Reviewed Security Proposal (Not Applied Automatically)  
> **Aligned With:** [AGENTS.md](../AGENTS.md) and Phase 6E-4 (`app/modules/learning/publishing/`)

---

## 1. Credential Separation

| Process | Environment Variable | Purpose |
| :--- | :--- | :--- |
| **FastAPI Public/User Runtime** | `DATABASE_URL` | Runs `SET LOCAL ROLE anon` (`get_public_db_session`) or `SET LOCAL ROLE authenticated` (`get_authenticated_db_session`). Never used by the publishing CLI. |
| **Publishing CLI** | `PUBLISH_DATABASE_URL` | Required by `app.modules.learning.publishing.cli`. Never falls back to `DATABASE_URL`, never exposed to Next.js or HTTP routes. |
| **Seed CLI (`seed.cli`)** | `DATABASE_URL` *(existing)* | Preserved for backwards compatibility in Phase 6E-3; future hardening can switch `seed.cli --apply` to `PUBLISH_DATABASE_URL` once operators provision the editorial role. |
| **Alembic Migrations** | `MIGRATION_DATABASE_URL` / owner | Schema owner used only during deployments. |

---

## 2. Least-Privilege Editorial Role (`lokvirsa_publisher`) — Migration `20261205_0006`

Migration `20261205_0006_provision_lokvirsa_publisher_rls.py` provisions the non-superuser, non-`BYPASSRLS`, non-table-owner role `lokvirsa_publisher` (`NOLOGIN` by default so no password is stored in version control) with only the privileges genuinely needed:
- `SELECT, UPDATE` on the 10 parent and script tables (`learning_categories`, `learning_category_scripts`, `alphabet_letters`, `alphabet_letter_scripts`, `vocabulary_words`, `vocabulary_word_scripts`, `example_sentences`, `example_sentence_scripts`, `lessons`, `lesson_scripts`)
- `SELECT` only on `public.lesson_steps`
- `SELECT, INSERT` only on `public.editorial_audit_logs` (append-only audit trail)
- No `DELETE`, no `DDL`, and no access to `auth.*` or `public.profiles`.

After reviewing and applying `20261205_0006`, an operator enables login and sets a strong secret out-of-band in Supabase:

```sql
ALTER ROLE lokvirsa_publisher LOGIN PASSWORD '<strong-secret>';
```

```sql
-- Proposal only — review before applying in Supabase SQL Editor / migration.
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'lokvirsa_publisher') THEN
        CREATE ROLE lokvirsa_publisher LOGIN PASSWORD '<strong-secret>' NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT;
    END IF;
END
$$;

GRANT USAGE ON SCHEMA public TO lokvirsa_publisher;

GRANT SELECT, UPDATE ON TABLE
    public.learning_categories,
    public.learning_category_scripts,
    public.alphabet_letters,
    public.alphabet_letter_scripts,
    public.vocabulary_words,
    public.vocabulary_word_scripts,
    public.example_sentences,
    public.example_sentence_scripts,
    public.lessons,
    public.lesson_scripts
TO lokvirsa_publisher;

GRANT SELECT ON TABLE public.lesson_steps TO lokvirsa_publisher;
GRANT SELECT, INSERT ON TABLE public.editorial_audit_logs TO lokvirsa_publisher;
```

### Explicit Editorial RLS Policies (No `FOR ALL`)

Because RLS is enabled on all 12 tables above, `lokvirsa_publisher` requires explicit per-operation RLS policies matching its exact grants (while `anon` and `authenticated` remain `SELECT`-only on published rows and have zero access to `editorial_audit_logs`):

```sql
-- Repeat explicit SELECT + UPDATE policies for each of the 10 parent/script tables:
CREATE POLICY lessons_editorial_select
ON public.lessons
FOR SELECT
TO lokvirsa_publisher
USING (true);

CREATE POLICY lessons_editorial_update
ON public.lessons
FOR UPDATE
TO lokvirsa_publisher
USING (true)
WITH CHECK (true);

-- Read-only step inspection for lesson validation:
CREATE POLICY lesson_steps_editorial_select
ON public.lesson_steps
FOR SELECT
TO lokvirsa_publisher
USING (true);

-- Append-only editorial audit trail:
CREATE POLICY editorial_audit_logs_editorial_select
ON public.editorial_audit_logs
FOR SELECT
TO lokvirsa_publisher
USING (true);

CREATE POLICY editorial_audit_logs_editorial_insert
ON public.editorial_audit_logs
FOR INSERT
TO lokvirsa_publisher
WITH CHECK (true);
```

---

## 3. Pre-Write Role Validation in CLI

Before executing any review, publish, or unpublish statement, `validate_publisher_role()` checks:
1. `current_user NOT IN ('anon', 'authenticated')`
2. `NOT pg_has_role(current_user, 'anon', 'member')` and `NOT pg_has_role(current_user, 'authenticated', 'member')`
3. `has_table_privilege(current_user, ...)` for `SELECT, UPDATE` on all 10 parent/script tables, `SELECT` on `public.lesson_steps`, and `SELECT, INSERT` on `public.editorial_audit_logs`.

If any check fails, the CLI aborts before issuing writes and rolls back the transaction.

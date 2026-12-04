# LokVirsa — Editorial Publishing Security & Least-Privilege Role

> **Status:** Reviewed Security Architecture & Migration `20261205_0006`  
> **Aligned With:** [AGENTS.md](../AGENTS.md) and Phase 6E-4/D1 (`app/modules/learning/publishing/`)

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

Migration `20261205_0006_provision_lokvirsa_publisher_rls.py` provisions `lokvirsa_publisher` (`NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS NOINHERIT`, failing closed if a pre-existing `lokvirsa_publisher` role has unsafe attributes):

- **Parent tables** (`learning_categories`, `alphabet_letters`, `vocabulary_words`, `example_sentences`, `lessons`):
  - `GRANT SELECT ON TABLE ...`
  - `GRANT UPDATE (is_published, updated_at) ON TABLE ...` (content columns such as `slug`, `english_meaning`, `english_translation`, `category_id` are **not** updatable).
- **Script translation tables** (`learning_category_scripts`, `alphabet_letter_scripts`, `vocabulary_word_scripts`, `example_sentence_scripts`, `lesson_scripts`):
  - `GRANT SELECT ON TABLE ...`
  - `GRANT UPDATE (review_status, is_published, review_notes, reviewed_by, reviewed_at, updated_at) ON TABLE ...` (translation text columns such as `title`, `character`, `word_text`, `sentence_text` are **not** updatable).
- **`lesson_steps`:** `GRANT SELECT` only.
- **`editorial_audit_logs`:** `GRANT SELECT, INSERT` only (no `UPDATE`, no `DELETE`, no `TRUNCATE`).
- **Explicit RLS policies (23 total, no `FOR ALL`, no `DELETE`):**
  - `<table>_publisher_select` (`FOR SELECT`) and `<table>_publisher_update` (`FOR UPDATE`) on each of the 10 parent/script tables.
  - `lesson_steps_publisher_select` (`FOR SELECT`) on `lesson_steps`.
  - `editorial_audit_logs_publisher_select` (`FOR SELECT`) and `editorial_audit_logs_publisher_insert` (`FOR INSERT`) on `editorial_audit_logs`.

### Safe Provisioning & Downgrade Cleanup
After reviewing and applying `20261205_0006`, an operator enables login and sets a strong secret out-of-band in Supabase:

```sql
ALTER ROLE lokvirsa_publisher LOGIN PASSWORD '<strong-secret>';
```

On `downgrade()`, `20261205_0006` drops the 23 `*_publisher_*` RLS policies and revokes all migration-owned column/table/schema grants, **preserving** the `lokvirsa_publisher` role itself so pre-existing or operator-managed role accounts are never dropped automatically. If complete role removal is desired after downgrade, an administrator may run `DROP ROLE IF EXISTS lokvirsa_publisher;` manually once all sessions/dependencies are cleared.

---

## 3. Audit Log Integrity & Trust Model

- `lokvirsa_publisher` has `SELECT` and `INSERT` only on `public.editorial_audit_logs`; `UPDATE` and `DELETE` are never granted, and `anon`/`authenticated` have zero privileges.
- **Trust limitation:** The `--actor` and `--reviewer` values recorded by the internal CLI are **operator-asserted identifiers** for accountability within a trusted operator environment. They are **not** cryptographically authenticated (until Phase 6F+ introduces role-gated admin JWT authentication).

---

## 4. Pre-Write Role Validation in CLI

Before executing any review, publish, or unpublish statement, `validate_publisher_role()` verifies:
1. `current_user` is not `anon`, `authenticated`, or `service_role`, and has no inherited membership in `anon`, `authenticated`, `service_role`, or any `SUPERUSER`/`BYPASSRLS` role.
2. `rolsuper`, `rolbypassrls`, `rolcreaterole`, and `rolcreatedb` are all `false`.
3. `current_user` does not own any of the 12 protected tables.
4. `current_user` has `SELECT` on all 12 tables, `INSERT` on `editorial_audit_logs`, workflow-column `UPDATE` on the 10 parent/script tables, and **no** `UPDATE` on forbidden content columns or `lesson_steps`, and **no** `DELETE` privileges.
5. `pg_policies` contains the exact 23 expected `PERMISSIVE` policies targeting only `current_user` with expected `USING` / `WITH CHECK` expressions, and zero unexpected or weakened policies.

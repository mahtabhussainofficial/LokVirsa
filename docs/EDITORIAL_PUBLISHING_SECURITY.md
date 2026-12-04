# LokVirsa — Editorial Publishing Security & Least-Privilege Role

> **Status:** Remediated Security Architecture & Migration `20261205_0006`  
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

## 2. Database-Enforced Publishing Boundary (`20261205_0006`)

All editorial state transitions, dependency checks, parent/child cascades, `FOR UPDATE` row locking, and audit log insertions are enforced **inside PostgreSQL `SECURITY DEFINER` routines** owned by the schema owner (`SET search_path = pg_catalog, public`, static SQL only, deterministic lock order):

- `public.editorial_transition_script_review(...)`
- `public.editorial_publish_script(...)`
- `public.editorial_publish_parent(...)`
- `public.editorial_unpublish_script(...)`
- `public.editorial_unpublish_parent(...)`

Internal helpers (`_editorial_record_audit`, `_editorial_validate_lesson_steps`, `_editorial_unpublish_parent_impl`, `_editorial_unpublish_script_impl`, `prevent_editorial_audit_log_mutation`) have `EXECUTE` revoked from `PUBLIC`, `anon`, `authenticated`, and `lokvirsa_publisher`.

### Publisher Privilege Allowlist (`lokvirsa_publisher`)
`20261205_0006` provisions `lokvirsa_publisher` (`NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS NOINHERIT`, failing closed if a pre-existing `lokvirsa_publisher` role has unsafe attributes, memberships, or table ownership):

- **Schema:** `USAGE` on `public` only (no `CREATE`).
- **Protected tables (12 total):** `SELECT` only on `learning_categories`, `alphabet_letters`, `vocabulary_words`, `example_sentences`, `lessons`, `learning_category_scripts`, `alphabet_letter_scripts`, `vocabulary_word_scripts`, `example_sentence_scripts`, `lesson_scripts`, `lesson_steps`, and `editorial_audit_logs`.
- **Direct writes:** **Zero** `INSERT`, `UPDATE`, `DELETE`, `TRUNCATE`, `REFERENCES`, or `TRIGGER` privileges on any protected or unrelated application table. Direct SQL cannot bypass workflow validation or fabricate audit rows.
- **Functions:** `EXECUTE` only on the 5 public `editorial_*` functions (`REVOKE ALL` from `PUBLIC`, `anon`, `authenticated`).

### RLS & `FORCE ROW LEVEL SECURITY` Evaluation
- All 12 protected tables have `ENABLE ROW LEVEL SECURITY` (`relrowsecurity = true`).
- `FORCE ROW LEVEL SECURITY` is intentionally **not** enabled on the protected tables so that the table-owner `SECURITY DEFINER` publishing functions can perform validated workflow updates and audit inserts atomically without granting broad `FOR UPDATE` / `FOR INSERT` RLS policies to `lokvirsa_publisher`.
- Because `lokvirsa_publisher`, `anon`, and `authenticated` are verified not to own any protected table and not to have `SUPERUSER`/`BYPASSRLS` or owner-role membership, RLS is strictly enforced on all runtime and publisher sessions.

---

## 3. Audit Log Integrity & Trust Model

- `lokvirsa_publisher` has `SELECT` only on `public.editorial_audit_logs` (zero `INSERT`, `UPDATE`, `DELETE`, or `TRUNCATE` privileges), and `anon`/`authenticated` have zero privileges.
- `trg_editorial_audit_logs_immutable` (`BEFORE UPDATE OR DELETE`) enforces append-only immutability at the database level.
- Every audit row is inserted solely by `public._editorial_record_audit(...)` from locked old/new state and records both `actor` (operator-asserted accountability label) and `db_session_user` (`session_user`).
- **Trust limitation:** The `--actor` and `--reviewer` values recorded by the internal CLI are **operator-asserted labels** for accountability within a trusted operator environment. They are **not** cryptographically authenticated (until Phase 6F+ introduces role-gated admin JWT authentication).

---

## 4. Safe Migration Downgrade Guarantees

- **`20261205_0004.downgrade()`:** Fails closed before any DDL if any of the 5 script tables is non-empty, preventing restoration of parent-only visibility over unreviewed scripts.
- **`20261205_0005.downgrade()`:** Fails closed before any DDL if `editorial_audit_logs` is non-empty or if any script table has `review_status = 'approved'`, `reviewed_by`, or `reviewed_at`, preventing audit loss and broken re-upgrades.
- **`20261205_0006.downgrade()`:** Drops the publishing functions, `*_publisher_select` policies, immutability trigger, and `db_session_user` column, and revokes `SELECT` on the 12 tables and `USAGE` on `public`, while **preserving** the `lokvirsa_publisher` role so pre-existing or operator-managed accounts are never dropped automatically.

---

## 5. Pre-Write Role & Policy Validation in CLI

Before executing any publishing routine, `validate_publisher_role()` verifies:
1. `current_user` is not `anon`, `authenticated`, or `service_role`, has `NOINHERIT`, and has zero direct or indirect memberships in any other role.
2. `rolsuper`, `rolbypassrls`, `rolcreaterole`, and `rolcreatedb` are all `false`.
3. `current_user` does not own any protected table, non-system schema, or publishing function.
4. `current_user` and `PUBLIC` have no `CREATE` on application schemas, no unexpected `pg_default_acl` grants, and `current_user` has no privileges on unrelated application tables (such as `profiles`).
5. All 12 protected tables have RLS enabled (`relrowsecurity = true`), `SELECT` only for `current_user` (zero `INSERT`/`UPDATE`/`DELETE`/`TRUNCATE`/`REFERENCES`/`TRIGGER`), and zero privileges for `PUBLIC`.
6. `current_user` has `EXECUTE` on the 5 public `editorial_*` functions (and `PUBLIC`/`anon`/`authenticated` do not), and nobody has `EXECUTE` on the internal helpers.
7. `pg_policies` on all 12 protected tables contains only the exact 12 `*_publisher_select` policies and 11 `*_select_published` policies (zero `PUBLIC`-targeted, `RESTRICTIVE`, `FOR ALL`, or weakened policies).

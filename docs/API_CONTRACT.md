# LokVirsa — API Contract (Conventions & Guidelines)

> **Status:** Preliminary Contract Guidelines (Planning)  
> **Aligned With:** [AGENTS.md](../AGENTS.md), [ARCHITECTURE.md](./ARCHITECTURE.md), and [DATABASE_SCHEMA.md](./DATABASE_SCHEMA.md)

This document defines how the **Next.js (TypeScript)** frontend communicates with the **Python (FastAPI)** backend, establishing shared conventions for versioning, authentication, validation, response structure, and error handling.

> **Important:** Endpoint examples in this document are **illustrative patterns only**. Complete endpoints and detailed schemas will be designed and verified as each implementation phase begins.

---

## 1. Communication Overview

- **Protocol:** HTTPS REST API exchanging `application/json` payloads.
- **Boundary:** The Next.js frontend treats the FastAPI backend as the single source of truth for application business logic, authorization, and protected data operations.
- **Typing & Schema Alignment:**
  - FastAPI generates an OpenAPI specification automatically from Python type hints and Pydantic models.
  - The Next.js frontend uses strict TypeScript interfaces matching the backend's OpenAPI contract.

---

## 2. API Versioning & Maintainability

- **URL Path Versioning:** All API endpoints live under a versioned prefix (e.g., `/api/v1/...`).
- **Additive Evolution:** Prefer backward-compatible changes (optional fields, new endpoints) within `/api/v1`. Introduce `/api/v2` only when breaking structural changes are unavoidable.
- **Domain Grouping:** Routes are organized by backend module (e.g., health, profiles, categories, content, lessons, games, progress) to match the modular monolith structure.

---

## 3. General Request & Response Conventions

### 3.1 Naming & HTTP Methods
- Use plural, lowercase, hyphen-separated resource nouns (e.g., `/api/v1/learning-content`).
- Use standard HTTP semantics:
  - `GET` — Retrieve resources (safe, idempotent).
  - `POST` — Create resources or trigger non-idempotent actions.
  - `PUT` / `PATCH` — Update existing resources.
  - `DELETE` — Remove resources.

### 3.2 JSON Formatting
- Use consistent field casing across the contract (e.g., `snake_case` in Python/JSON or a mutually agreed JSON convention—to be finalized before Phase 3).
- Dates and timestamps use **ISO 8601 UTC** strings (e.g., `2026-11-28T00:00:00Z`).
- Multi-script Punjabi fields or script query parameters should explicitly distinguish between `shahmukhi`, `gurmukhi`, and `roman` (exact structure to be finalized alongside schema design).

### 3.3 Response Envelope (Conceptual)

Use predictable, consistent JSON shapes for single items, collections, and errors so the frontend can parse all responses uniformly.

**Illustrative Success Response (Single Item or Collection):**
```json
{
  "data": { ... },
  "meta": {
    "request_id": "..."
  }
}
```

For paginated lists, `meta` (or a dedicated `pagination` block) can carry `page`, `page_size`, `total`, etc., rather than returning inconsistent ad-hoc shapes per endpoint.

---

## 4. Input Validation

- **Server-Side Validation First:** Never trust client-side validation alone. All query parameters, path parameters, headers, and JSON request bodies must be strictly validated by FastAPI using **Pydantic**.
- **Reject Unknown/Invalid Data:** Enforce field types, string lengths, enum values (such as valid Punjabi script identifiers), and required fields at the API boundary.
- **Validation Failures:** Return HTTP `422 Unprocessable Entity` (or `400 Bad Request` where appropriate) with clear, safe field-level messages that do not leak internal implementation details.

---

## 5. Error Handling

All API errors should return a consistent JSON structure with a machine-readable error code, a human-safe message, and optional field details.

**Illustrative Error Response:**
```json
{
  "error": {
    "code": "RESOURCE_NOT_FOUND",
    "message": "The requested lesson could not be found.",
    "details": []
  }
}
```

### Standard Status Codes
- `200 OK` / `201 Created` / `204 No Content` — Successful requests.
- `400 Bad Request` — Malformed request or domain rule violation.
- `401 Unauthorized` — Missing, expired, or invalid authentication token.
- `403 Forbidden` — Authenticated user lacks permission for the action.
- `404 Not Found` — Requested resource does not exist (or is inaccessible).
- `422 Unprocessable Entity` — Request payload failed schema validation.
- `429 Too Many Requests` — Rate limit exceeded (when enabled).
- `500 Internal Server Error` — Unexpected server failure (never expose stack traces or secrets in production responses).

---

## 6. Authentication & Authorization

- **Authentication Provider:** Users authenticate via **Supabase Auth**.
- **Token Transport:** For protected endpoints, the frontend sends the Supabase JWT in the HTTP `Authorization` header:
  ```http
  Authorization: Bearer <supabase_access_token>
  ```
- **Server-Side Verification:** FastAPI verifies the JWT signature, expiration, and claims before trusting user identity.
- **Role & Ownership Checks:** Authorization (e.g., whether a user can update a specific learner's progress or publish content) is enforced in backend services and backed by Supabase RLS.
- **No Secrets on Client:** Backend API keys, database credentials, and Supabase service-role keys are never sent to or stored in the Next.js browser bundle.

---

## 7. Illustrative Endpoint Patterns (Non-Final)

The following examples illustrate naming and structural conventions only and do **not** represent a finalized endpoint list:

- **System Health:** `GET /api/v1/health` — Basic readiness check for deployment monitoring.
- **User Profile:** `GET /api/v1/profiles/me` — Retrieve current authenticated user's profile and script preference.
- **Categories:** `GET /api/v1/learning/categories` — List published learning categories (`script`, `difficulty_level`, `limit`, `offset`).
- **Alphabets & Vocabulary:** `GET /api/v1/learning/alphabets`, `GET /api/v1/learning/words`, `GET /api/v1/learning/words/{word_id}` — Browse published alphabet letters, vocabulary words, and published example sentences.
- **Lessons (Phase 6D-B):** `GET /api/v1/learning/lessons` and `GET /api/v1/learning/lessons/{lesson_id}` — Browse published structured lessons and ordered steps.
- **Progress:** `POST /api/v1/progress` — Record completion or milestone for a lesson or game (planned).

### 7.1 Public Read-Only Lesson Endpoints (Phase 6D-B)

- **`GET /api/v1/learning/lessons`**
  - **Query Parameters:**
    - `script` (`shahmukhi` | `gurmukhi` | `roman`, default `shahmukhi`)
    - `category_id` (optional `UUID`)
    - `difficulty_level` (optional `beginner` | `intermediate` | `advanced`)
    - `limit` (integer `1..100`, default `20`), `offset` (integer `>= 0`, default `0`)
  - **Behavior:** Returns `ApiResponse[list[LessonSummaryResponse]]` with `meta.pagination` (`limit`, `offset`, `total`), ordered deterministically by `(category_id, sort_order, id)`. Returns `is_published = true` lessons only; if the requested `lesson_scripts` translation is missing, `content` is `null`.

- **`GET /api/v1/learning/lessons/{lesson_id}`**
  - **Path / Query Parameters:** `lesson_id` (`UUID`), `script` (`shahmukhi` | `gurmukhi` | `roman`, default `shahmukhi`)
  - **Behavior:** Returns `ApiResponse[LessonDetailResponse]` containing lesson metadata, localized `content` (or `null`), and `steps` ordered by `(step_order, id)`. Each step includes `letter` (`letter_intro`), `word` (`word_card`), or `sentence` (`sentence_practice`) with localized `content` (or `null` if unavailable). Steps referencing unpublished targets are excluded, and draft or non-existent lessons return `404` (`LESSON_NOT_FOUND`).

- **Security & RLS Assumptions:** Both endpoints use `get_public_db_session` (`SET LOCAL ROLE anon` inside a transaction), enforce PostgreSQL `SELECT`-only RLS policies on `lessons`, `lesson_scripts`, and `lesson_steps` (requiring `is_published = true` and `review_status = 'approved'` on script rows), never expose `review_status` or `review_notes`, and expose no public `POST`, `PUT`, `PATCH`, or `DELETE` routes. Editorial review and publishing are internal CLI-only operations (`PUBLISH_DATABASE_URL`).

---

## 8. Open Decisions for Future Discussion

1. **JSON Field Casing:** Standardize on `snake_case` across JSON payloads (natural for Python/FastAPI) vs. `camelCase` (common in TypeScript/Next.js).
2. **Response Envelope vs. Direct Payloads:** Whether all endpoints wrap responses in `{ "data": ..., "meta": ... }` or return resource objects directly with HTTP status codes.
3. **Pagination Style:** Offset/limit pagination vs. cursor-based pagination for content feeds.
4. **Media Upload Mechanism:** Whether authorized uploads go directly to Supabase Storage via backend-issued signed URLs or through FastAPI endpoints.
5. **Public vs. Authenticated Endpoints:** Which browsing endpoints remain publicly accessible (for unauthenticated visitors) vs. requiring a session token.

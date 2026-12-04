# LokVirsa — Development Roadmap

> **Status:** Planning Roadmap  
> **Aligned With:** [AGENTS.md](../AGENTS.md) and [PROJECT_BRIEF.md](./PROJECT_BRIEF.md)

This document defines the phased, iterative development plan for **LokVirsa**. In accordance with [AGENTS.md](../AGENTS.md), phases are developed **one at a time**—planning first, implementing only the assigned phase/task, and verifying before moving forward.

---

## Iterative Development Principles

- **One Phase at a Time:** Never implement multiple phases simultaneously.
- **Plan Before Code:** Review architecture, schema, and API impacts before building each phase.
- **Vertical & Testable Progress:** Each phase must produce a verified, clean, working foundation before the next begins.
- **Avoid Premature Expansion:** Keep the focus on the children's Punjabi learning experience first while maintaining clean modular boundaries for future growth.

---

## Phase 1: Project Foundation and Configuration

**Goal:** Establish the repository structure, environment configuration, tooling, and baseline developer workflow without application bloat.

- Finalize repository layout (frontend and backend separation).
- Configure environment variable templates (`.env.example`) without committing secrets.
- Establish linting, formatting, and type-checking standards for TypeScript and Python.
- Confirm local development workflows for both frontend and backend.

---

## Phase 2: Initial Frontend Foundation

**Goal:** Set up the clean, minimal Next.js frontend shell aligned with [DESIGN_SYSTEM.md](./DESIGN_SYSTEM.md).

- Initialize Next.js with TypeScript, Tailwind CSS, and shadcn/ui.
- Configure core design tokens (`#A3FF0F`, white, black, neutral greys) and flat, accessible styling rules.
- Set up base responsive layouts, navigation shell, and multi-script typography/direction (`Shahmukhi` RTL, `Gurmukhi` LTR, `Roman Punjabi` LTR) foundations.
- Create typed API client scaffolding without embedding business logic in UI components.

---

## Phase 3: Backend Foundation

**Goal:** Establish the FastAPI modular monolith skeleton ready to host domain modules cleanly.

- Initialize Python + FastAPI project structure with modular layers (API routers, services, data access, core config).
- Set up Pydantic validation, centralized error handling, logging, and health-check endpoint (`/api/v1/health`).
- Configure CORS and security headers for safe frontend-backend communication.
- Set up the backend test runner (`pytest`) and initial baseline tests.

---

## Phase 4: Database and Authentication

**Goal:** Connect Supabase PostgreSQL, Supabase Auth, and Supabase Storage securely.

- Finalize the initial schema entities and relationships based on [DATABASE_SCHEMA.md](./DATABASE_SCHEMA.md).
- Apply initial PostgreSQL tables, indexes, and strict Row Level Security (RLS) policies in Supabase.
- Integrate Supabase Auth in the frontend and JWT verification in the FastAPI backend.
- Configure Supabase Storage buckets and access policies for learning media assets.

---

## Phase 5: User Profiles & Children's Learning Foundation

**Goal:** Deliver authenticated user profile management and prepare the core Kids Zone learning experience.

- **Completed Backend Foundation:** Implemented `public.profiles` (`auth.users.id` FK, `preferred_script`, RLS policies) and `GET`/`PATCH /api/v1/profiles/me` endpoints with Supabase JWKS verification.
- **Completed Phase 6A & 6B (Learning Foundation & Public Read-Only API):**
  - Implemented Kids Zone learning schema and models for `learning_categories`, `alphabet_letters`, `vocabulary_words`, `example_sentences`, and multi-script `*_scripts` tables reusing `public.punjabi_script` (**Shahmukhi**, **Gurmukhi**, **Roman Punjabi**), with script-specific `letter_order`, `pronunciation_note`, and `starting_letter_id`.
  - Exposed read-only learning catalog endpoints under `/api/v1/learning/*` with `SET LOCAL ROLE anon` / `is_published = true` RLS enforcement and `limit`/`offset` pagination (default `limit=20`, max `100`).
- **Completed Phase 6C (Learning Seed Data & Draft Loader):**
  - Added validated draft-only seed datasets (`categories.json`, `alphabets.json`, `vocabulary.json`) and idempotent UUIDv5 loader (`backend/app/modules/learning/seed/`), inserting all records with `is_published = false` via `INSERT ... ON CONFLICT DO NOTHING`.
  - **Seed commands (run from `backend/`):**
    - Dry-run validation (no DB writes): `.\.venv\Scripts\python.exe -m app.modules.learning.seed.cli --dry-run`
    - Apply drafts transactionally: `.\.venv\Scripts\python.exe -m app.modules.learning.seed.cli --apply`
- **Phase 6D (Structured Lessons Foundation):**
  - **Completed Part 6D-A:** Added `Lesson`, `LessonScript`, `LessonStep`, `LessonStepType`, and Alembic migration `20261204_0003` with `SELECT`-only RLS enforcing published lessons and published step targets.
  - **Completed Part 6D-B:** Exposed read-only public endpoints `GET /api/v1/learning/lessons` and `GET /api/v1/learning/lessons/{lesson_id}` using `get_public_db_session` (`SET LOCAL ROLE anon`), batched step loading (no N+1 queries), and published-target filtering.
- **Phase 6E (Lesson Content, Script Review & Publishing Workflow):**
  - **Completed 6E-1 & 6E-2:** Added `review_status`, `is_published`, `review_notes`, content-edit invalidation triggers, and updated script-level RLS (`20261205_0004`), and aligned public repository queries.
  - **Completed 6E-3:** Added `lessons.json` draft dataset and extended `seed/validator.py`, `seed/loader.py`, and `seed/cli.py` with lesson/step validation, `ON CONFLICT DO NOTHING` draft-only loading, and dry-run lesson counts.
  - **Completed 6E-4:** Added internal editorial review and publishing service/CLI (`app/modules/learning/publishing/`) requiring `PUBLISH_DATABASE_URL` (never falling back to `DATABASE_URL`), explicit review transitions, fail-closed dependency & same-script lesson checks, safe unpublish/`--cascade-dependents`/`--force`, and [EDITORIAL_PUBLISHING_SECURITY.md](./EDITORIAL_PUBLISHING_SECURITY.md).
  - **Next (6E-5):** Live PostgreSQL verification for script-level RLS, edit invalidation triggers, cascade rollback, and seed preservation.

---

## Phase 6: Content Management and Educational Games

**Goal:** Expand the learning experience with interactive educational games and structured content management.

- Build initial interactive educational games and learning activities for children.
- Implement secure, role-restricted content management workflows for creating, organizing, and publishing lessons, stories, media, and games.
- Optimize media loading (images, audio, video) for smooth performance across devices.

---

## Phase 7: Testing, Security, and Optimization

**Goal:** Harden the platform for reliability, safety, accessibility, and speed before public release.

- Expand automated unit and integration test coverage across backend services, authorization boundaries, and critical frontend flows.
- Audit input validation, authentication, authorization, and Supabase RLS policies.
- Audit accessibility (WCAG contrast, keyboard navigation, screen readers, RTL/LTR behavior) and responsive layouts.
- Optimize database queries, asset sizes, caching, and page load times.

---

## Phase 8: Deployment and Future Expansion

**Goal:** Launch the initial platform cleanly and prepare for gradual ecosystem growth.

- Deploy the Next.js frontend to **Vercel** and the FastAPI backend to suitable Python hosting with production environment variables.
- Verify production monitoring, health checks, backups, and error logging.
- Gather real user feedback from the children's learning platform to guide future iterations.
- Plan future modules only as real needs emerge—such as Punjabi Academy, Digital Library, Media & Entertainment, Culture & Heritage, Community, and AI-powered Punjabi tools.

---

## Open Decisions Before Starting Implementation

1. **Phase 4 Account Model:** Finalize parent-managed child profiles vs. individual accounts and anonymous browsing behavior before designing migrations and RLS policies.
2. **Phase 5 Initial Content Scope:** Confirm the exact first set of lessons, video/cartoon formats, and how the three scripts are presented to children.
3. **Phase 6 Authoring Scope:** Confirm whether initial content is seeded/managed via Supabase/scripts or requires a dedicated admin UI in Phase 6.

*(Note: The Phase 1 repository layout decision has been resolved as a single monorepo containing separate `frontend/`, `backend/`, `supabase/`, `docs/`, and `scripts/` directories; see [ARCHITECTURE.md](./ARCHITECTURE.md).)*

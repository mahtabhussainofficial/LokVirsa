# LokVirsa

**A Punjabi learning platform, built to help the next generation connect with their language and heritage.**

LokVirsa is a digital Punjabi ecosystem whose first product is a child-friendly learning experience. It is being built to make Punjabi learning accessible in **Shahmukhi, Gurmukhi, and Roman Punjabi**—with a focused foundation for learning categories, alphabets, vocabulary, and structured lessons.

> **Project status:** Active development. The repository contains a working Next.js learning interface and a FastAPI API foundation. Published learning content, database connectivity, and some integrations require a configured PostgreSQL/Supabase environment. Stories, cartoons, games, and other ecosystem ideas are part of the longer-term vision, not a claim about features currently shipped.

---

## What’s in the project

- **Learning interface:** Browse learning categories, alphabet letters, vocabulary, and word details.
- **Three Punjabi scripts:** Shahmukhi (RTL), Gurmukhi (LTR), and Roman Punjabi (LTR).
- **Versioned API:** FastAPI endpoints for health, profiles, and public read-only learning content, including lessons.
- **Content safeguards:** PostgreSQL migrations, Row Level Security (RLS), draft seed data, and an internal editorial review and publishing workflow.
- **Product and engineering docs:** Product vision, architecture, design direction, schema, API conventions, roadmap, and publishing security.

## Technology

| Area | Technology |
| --- | --- |
| Web application | Next.js App Router, React, TypeScript, Tailwind CSS |
| API | Python 3.12+, FastAPI, Pydantic |
| Data access | PostgreSQL, SQLAlchemy async, asyncpg, Alembic |
| Authentication foundation | Supabase JWT verification |
| Database platform | Supabase-compatible PostgreSQL with RLS |
| Quality tools | ESLint, TypeScript, pytest, Ruff |

Supabase Storage and a complete frontend sign-in experience are not represented as finished features in this repository. See the [roadmap](./docs/DEVELOPMENT_ROADMAP.md) for implementation status and planned work.

---

## Repository layout

```text
LokVirsa/
├── README.md
├── AGENTS.md                         # Permanent project rules
├── .env.example                      # Environment-variable template; contains placeholders
├── docs/                             # Product and engineering documentation
├── frontend/
│   ├── src/app/                      # Next.js routes and layouts
│   ├── src/components/               # Shared UI components
│   ├── src/features/learning/        # Learning UI, API helpers, hooks, and types
│   └── src/lib/                      # API client and shared utilities
└── backend/
    ├── app/api/v1/                   # Versioned API router and health endpoint
    ├── app/core/                     # Configuration, security, middleware, and errors
    ├── app/db/                       # Database session management
    ├── app/modules/                  # Auth, profiles, and learning modules
    ├── alembic/versions/             # Versioned PostgreSQL migrations
    └── tests/                        # Unit and integration tests
```

## Getting started

### Requirements

- Node.js and npm
- Python 3.12 or newer
- PostgreSQL/Supabase credentials when using database-backed API features

### 1. Configure environment variables

Start from the root template, and keep real credentials out of Git. If you already have a `.env`, do not overwrite it; merge only the settings you need:

```bash
# macOS / Linux
cp .env.example .env

# Windows PowerShell
Copy-Item .env.example .env
```

The backend reads `.env` from the repository root or `backend/`. Configure the database and Supabase values there when needed. For the frontend, create `frontend/.env.local` with the public settings:

```dotenv
NEXT_PUBLIC_APP_NAME=LokVirsa
NEXT_PUBLIC_API_BASE_URL=http://localhost:8000/api/v1
```

Only use `NEXT_PUBLIC_*` variables for values that are safe to expose in the browser. **Never put database credentials, JWT secrets, or Supabase service-role keys in `frontend/.env.local`.** The `.env.example` file is a template; replace placeholder values with your own local configuration.

### 2. Run the frontend

```bash
cd frontend
npm install
npm run dev
```

Open [http://localhost:3000](http://localhost:3000).

Useful frontend checks:

```bash
npm run lint
npm run typecheck
npm run build
```

### 3. Run the backend

In a second terminal:

```bash
cd backend
python -m venv .venv
```

Activate the virtual environment and install the project:

```bash
# Windows PowerShell
.venv\Scripts\Activate.ps1

# macOS / Linux
source .venv/bin/activate

pip install -e ".[dev]"
```

Start the API:

```bash
uvicorn app.main:app --reload
```

The API is available at [http://localhost:8000](http://localhost:8000). In development, interactive API documentation is at [http://localhost:8000/docs](http://localhost:8000/docs), and the health endpoint is `GET /api/v1/health`.

Database-backed learning and profile endpoints need a configured database and the applicable migrations. The backend can start without a database URL, but that does not make database-backed features available.

Useful backend checks (run inside `backend/` with the virtual environment active):

```bash
pytest
ruff check .
ruff format --check .
```

---

## Current API surface

All routes use the `/api/v1` prefix by default.

- `GET /api/v1/health` — API health check.
- `GET /api/v1/profiles/me` and `PATCH /api/v1/profiles/me` — authenticated profile operations.
- `GET /api/v1/learning/categories` — published learning categories.
- `GET /api/v1/learning/alphabets` — published alphabet letters.
- `GET /api/v1/learning/words` and `GET /api/v1/learning/words/{word_id}` — published vocabulary and word details.
- `GET /api/v1/learning/lessons` and `GET /api/v1/learning/lessons/{lesson_id}` — published structured lessons.

Public learning endpoints are read-only and return published content. They support script selection and pagination; exact parameters and behavior are documented in the [API contract](./docs/API_CONTRACT.md). Protected profile routes require a valid Supabase access token.

## Documentation

| Document | What you’ll find |
| --- | --- |
| [Project brief](./docs/PROJECT_BRIEF.md) | Vision, initial audience, product scope, and supported scripts |
| [Architecture](./docs/ARCHITECTURE.md) | Application boundaries, responsibilities, and architectural decisions |
| [Design system](./docs/DESIGN_SYSTEM.md) | Cultural design direction, accessibility, and multi-script typography considerations |
| [Database schema](./docs/DATABASE_SCHEMA.md) | Data model, implemented foundations, RLS principles, and open decisions |
| [API contract](./docs/API_CONTRACT.md) | API conventions, authentication, validation, and endpoint behavior |
| [Development roadmap](./docs/DEVELOPMENT_ROADMAP.md) | Phases, completed work, upcoming verification, and future plans |
| [Editorial publishing security](./docs/EDITORIAL_PUBLISHING_SECURITY.md) | Publishing credentials, PostgreSQL roles, audit trail, and least-privilege controls |
| [AGENTS.md](./AGENTS.md) | Permanent design, development, security, and workflow rules |

## Content seed and publishing tools

The backend includes draft-only learning-content seed data and an internal editorial publishing CLI. These are operator tools, not public API endpoints. Follow the [development roadmap](./docs/DEVELOPMENT_ROADMAP.md) for seed commands and the [publishing security guide](./docs/EDITORIAL_PUBLISHING_SECURITY.md) before configuring editorial credentials or publishing content.

## Product principles

LokVirsa is being built as a culturally grounded, accessible learning experience—not a generic dashboard. The interface should support Punjabi script direction correctly, keep reading comfortable, and use the lime brand accent (`#A3FF0F`) with restraint. The project's detailed visual requirements and pending decisions are in the [design system](./docs/DESIGN_SYSTEM.md).

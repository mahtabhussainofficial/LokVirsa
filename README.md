# LokVirsa

**LokVirsa** is a long-term digital Punjabi ecosystem designed to preserve, promote, teach, and make Punjabi language and culture accessible through modern technology. The initial product focuses on helping children learn Punjabi through stories, cartoons, short lessons, and educational games across **Shahmukhi**, **Gurmukhi**, and **Roman Punjabi**.

---

## Technology Stack

- **Frontend:** Next.js (App Router), TypeScript (strict), Tailwind CSS, shadcn/ui-compatible setup (deployed on Vercel)
- **Backend:** Python, FastAPI — modular monolith, Ruff, pytest (deployed on Python hosting)
- **Database, Auth & Storage:** PostgreSQL via Supabase, Supabase Auth, Supabase Storage (planned for Phase 4; not yet connected)

---

## Repository Structure

LokVirsa uses a **single monorepo** containing separate frontend, backend, database migration, and documentation directories:

```text
lokvirsa/
├── AGENTS.md                 # Permanent engineering, design, and security rules
├── README.md                 # Project overview, setup, and run instructions
├── .env.example              # Environment variable template (no real secrets)
├── docs/                     # Product, architecture, design, schema, API, and roadmap docs
├── frontend/                 # Next.js + TypeScript web application
│   └── src/
│       ├── app/              # App Router routes, layout, and global styles
│       ├── components/       # Reusable UI primitives (ui/) and shared components (shared/)
│       ├── features/         # Feature-based modules (e.g., learning/)
│       ├── hooks/            # Shared React hooks
│       ├── lib/              # API client, environment config, and shared utilities
│       └── types/            # Shared TypeScript types
├── backend/                  # Python + FastAPI modular monolith
│   ├── pyproject.toml        # Python dependencies, pytest, and Ruff configuration
│   ├── app/
│   │   ├── main.py           # FastAPI app factory, CORS, request ID, error handlers
│   │   ├── api/v1/           # Versioned HTTP route handlers (thin layer)
│   │   ├── core/             # Config, health service, logging, responses, exceptions
│   │   ├── db/               # Database foundation (to be wired in Phase 4)
│   │   └── modules/          # Domain modules (auth, content, learning, progress, games)
│   └── tests/                # Unit and integration test suites
├── supabase/                 # Database migrations and seed scripts (separate from app code)
│   ├── migrations/
│   └── seed/
└── scripts/                  # Repository maintenance and developer utility scripts
```

---

## Local Setup & Running

### 1. Environment Variables

Copy the environment template values into local `.env` files as needed (never commit `.env` files or real secrets):

- Frontend: `frontend/.env.local` (using the `NEXT_PUBLIC_*` keys from `.env.example`)
- Backend: `backend/.env` (or root `.env`, using the backend keys from `.env.example`)

### 2. Frontend (`frontend/`)

Install dependencies:

```bash
cd frontend
npm install
```

Run the development server (default `http://localhost:3000`):

```bash
npm run dev
```

Frontend checks:

```bash
npm run lint
npm run typecheck
npm run build
```

### 3. Backend (`backend/`)

Create and activate a virtual environment, then install the backend and dev dependencies:

```bash
cd backend
python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
# macOS / Linux:
# source .venv/bin/activate

pip install -e ".[dev]"
```

Run the FastAPI development server (default `http://localhost:8000`, health check at `GET /api/v1/health`):

```bash
uvicorn app.main:app --reload
```

Backend checks:

```bash
pytest
ruff check .
ruff format --check .
```

---

## Continuous Integration

GitHub Actions runs CI for pull requests targeting `main` and pushes to `main`. The backend job runs Ruff and the complete pytest suite; live PostgreSQL tests are reported as skipped when isolated database credentials are unavailable. The frontend job runs `npm ci`, TypeScript checks, lint, and a production build from `frontend/`.

All CI checks must pass before a pull request is merged. CI does not use production or Supabase credentials and does not merge pull requests automatically.

---

## Engineering & Scalability Priorities

- **Security First:** Server-side input validation, strict separation of secrets via environment variables, and (starting in Phase 4) JWT verification and Supabase Row Level Security (RLS).
- **Clean Separation:** Frontend and backend applications remain decoupled; API route handlers stay thin while business logic lives inside backend services.
- **Long-Term Scale:** The platform is designed with a long-term ambition to support up to 1 million concurrent users. The current foundation keeps services stateless and modular, while infrastructure, caching, database optimization, load testing, and monitoring will be addressed through measured performance engineering in later phases.

---

## Documentation

- [AGENTS.md](./AGENTS.md) — Permanent development rules
- [Project Brief](./docs/PROJECT_BRIEF.md) — Product vision, audience, and script support
- [Architecture](./docs/ARCHITECTURE.md) — System architecture and monorepo folder responsibilities
- [Design System](./docs/DESIGN_SYSTEM.md) — Visual rules (`#A3FF0F`, white, black, neutral greys) and accessibility
- [Database Schema](./docs/DATABASE_SCHEMA.md) — Preliminary entities and RLS security principles
- [API Contract](./docs/API_CONTRACT.md) — Frontend–backend communication conventions
- [Development Roadmap](./docs/DEVELOPMENT_ROADMAP.md) — Phased iterative roadmap

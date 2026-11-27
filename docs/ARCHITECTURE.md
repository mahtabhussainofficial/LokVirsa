# LokVirsa — System Architecture

> **Status:** Foundation Architecture (Planning)  
> **Aligned With:** [AGENTS.md](../AGENTS.md) and [PROJECT_BRIEF.md](./PROJECT_BRIEF.md)

This document defines the high-level technical architecture of **LokVirsa**, layer responsibilities, inter-service communication, and how the system stays modular for long-term expansion without premature complexity.

---

## 1. Architectural Overview

LokVirsa follows a **modular monolithic architecture** with a clear separation between frontend and backend:

- **Frontend:** Next.js with TypeScript, Tailwind CSS, and shadcn/ui.
- **Backend:** Python with FastAPI structured as a modular monolith.
- **Database:** PostgreSQL managed through Supabase.
- **Authentication:** Supabase Auth.
- **Storage:** Supabase Storage for media assets (images, audio, video, and learning materials).
- **Deployment Targets:** Vercel for the Next.js frontend; suitable Python hosting for the FastAPI backend.

```text
+-------------------------------------------------------------------+
|                        Client / Browser                           |
|             (Next.js UI — TypeScript, Tailwind, shadcn/ui)        |
+---------------------------------+---------------------------------+
                                  |
          Auth (Supabase Auth)    |   HTTPS / JSON (Versioned REST API)
          & Media (CDN/Storage)   |
                                  v
+-------------------------------------------------------------------+
|                   FastAPI Backend (Modular Monolith)              |
|                                                                   |
|  [ API / Routers ] -> [ Domain Modules / Services ] -> [ Data ]   |
|  (Validation, Auth)   (Business Logic & Rules)         (Queries)  |
+---------------------------------+---------------------------------+
                                  |
                                  v
+-------------------------------------------------------------------+
|                       Supabase Platform                           |
|   PostgreSQL (with RLS)  |  Supabase Auth  |  Supabase Storage    |
+-------------------------------------------------------------------+
```

---

## 2. Core Architectural Principles

1. **Strict Separation of Frontend and Backend:** The Next.js application handles presentation, navigation, and user interaction. All core business rules, validation, authorization enforcement, and orchestration live in the FastAPI backend.
2. **Modular Monolith over Microservices:** The backend runs as a single deployable FastAPI service organized internally into clean, decoupled domain modules. This avoids distributed-system overhead early on while keeping module boundaries clean.
3. **Business Logic Out of UI Components:** React/Next.js components remain focused on rendering and interaction state. Data fetching, API communication, and state management are isolated in dedicated frontend services/utilities.
4. **Security by Default:** Secrets stay in environment variables on the server side. Authentication tokens and authorization checks are always verified server-side alongside PostgreSQL Row Level Security (RLS).
5. **Expandability Without Rewrites:** New LokVirsa capabilities (such as Punjabi Academy, Digital Library, Media, or AI tools) can be added later as new modules within the existing architecture.

---

## 3. Layer Responsibilities

### 3.1 Frontend Layer (Next.js + TypeScript)

- **Pages & Routing:** App navigation, responsive layouts, and accessible views using Next.js App Router conventions (to be finalized in Phase 1/2).
- **UI Components:** Reusable, minimal components built with Tailwind CSS and shadcn/ui following [DESIGN_SYSTEM.md](./DESIGN_SYSTEM.md).
- **Multi-Script Presentation:** Supports rendering Punjabi content across **Shahmukhi**, **Gurmukhi**, and **Roman Punjabi**, including directional handling (RTL for Shahmukhi, LTR for Gurmukhi and Roman Punjabi).
- **API Client Layer:** Typed TypeScript modules responsible for communicating with the FastAPI backend and handling loading/error states cleanly.
- **Auth Integration:** Interacts with Supabase Auth for sign-in/session handling, forwarding access tokens to the backend when authenticated requests are required.

### 3.2 Backend Layer (Python + FastAPI Modular Monolith)

Internally, the backend is separated into clear layers and feature modules:

- **API / Router Layer:**
  - Exposes versioned HTTP endpoints (see [API_CONTRACT.md](./API_CONTRACT.md)).
  - Parses and validates incoming payloads using Pydantic schemas.
  - Verifies authentication context and delegates work to services.
- **Service / Domain Layer:**
  - Encapsulates business logic, authorization rules, and module workflows (e.g., learning content delivery, progress tracking, game logic).
  - Keeps domain modules decoupled so each area can evolve independently.
- **Data Access / Repository Layer:**
  - Executes efficient, parameterized PostgreSQL queries.
  - Abstracts database and Supabase Storage interactions away from routers and business services.
- **Shared Core Layer:**
  - Configuration management (environment variables), logging, security/auth verification utilities, and shared error/response models.

### 3.3 Data, Auth, and Storage Layer (Supabase)

- **PostgreSQL:** Primary relational data store with Row Level Security (RLS) enabled to protect user and content data.
- **Supabase Auth:** Manages user identity, authentication flows, and JWT issuance.
- **Supabase Storage:** Stores static and learning media (cartoons/videos, audio clips, illustrations) with controlled access policies and optimized delivery.

---

## 4. Communication Between Layers

- **Frontend <-> Backend:**
  - Communicates over HTTPS using JSON payloads against versioned FastAPI endpoints.
  - Authenticated requests include the user's Supabase Auth JWT in the `Authorization` header; the backend validates the token before executing protected logic.
- **Backend <-> PostgreSQL (Supabase):**
  - The backend accesses PostgreSQL cleanly through the data access layer.
  - User-scoped operations respect authorization rules and RLS policies; privileged operations remain strictly server-side and never expose service keys to the frontend.
- **Frontend/Backend <-> Supabase Storage:**
  - Public learning assets (e.g., approved lesson visuals or videos) can be served efficiently via optimized URLs, while protected or upload operations are mediated with proper authorization (exact upload flow to be decided before implementation).
- **Module-to-Module Communication (Inside Backend):**
  - Backend modules communicate via clean Python service interfaces rather than bypassing boundaries or reaching directly into another module's internal queries.

---

## 5. Monorepo Structure & Folder Responsibilities

LokVirsa uses a **single monorepo** that keeps the frontend application, backend modular monolith, database migrations, and documentation cleanly separated inside one repository.

```text
lokvirsa/
├── AGENTS.md                   # Permanent engineering, design, and security rules
├── README.md                   # Project and repository overview
├── .gitignore                  # Git ignore rules for Node, Python, Supabase, and env files
├── .env.example                # Shared environment variable template (no real secrets)
├── docs/                       # Product, architecture, design, schema, API, and roadmap docs
├── frontend/
│   └── src/
│       ├── app/                # Next.js App Router pages, layouts, and route segments
│       ├── components/
│       │   ├── ui/             # Base design-system primitives (shadcn/ui + Tailwind)
│       │   └── shared/         # Reusable cross-feature UI components
│       ├── features/
│       │   └── learning/       # Domain feature module (components, hooks, lib, types)
│       ├── hooks/              # App-wide custom React hooks
│       ├── lib/                # Shared API client, Supabase Auth client, script utilities
│       └── types/              # Shared TypeScript interfaces and domain types
├── backend/
│   ├── app/
│   │   ├── api/
│   │   │   └── v1/             # Thin versioned HTTP route handlers delegating to services
│   │   ├── core/               # Configuration, security/JWT verification, logging, errors
│   │   ├── db/                 # PostgreSQL connection management and base data utilities
│   │   └── modules/            # Isolated domain modules (auth, content, learning, progress, games)
│   └── tests/
│       ├── unit/               # Fast, isolated unit tests for services and domain logic
│       └── integration/        # End-to-end API, DB, and authorization integration tests
├── supabase/
│   ├── migrations/             # Versioned SQL migrations and RLS policies (separate from app code)
│   └── seed/                   # Controlled development/initial seed data scripts
└── scripts/                    # Repository automation and developer utility scripts
```

### Folder Responsibility Rules

- **`frontend/` vs `backend/`:** Completely independent applications with separate dependencies, build pipelines, and deployment targets.
- **`frontend/src/features/`:** Feature-based isolation (starting with `learning/`). Domain UI, hooks, feature helpers, and feature types live together, while generic primitives stay in `components/ui/`, `components/shared/`, `hooks/`, `lib/`, and `types/`.
- **`backend/app/api/v1/`:** Thin HTTP interface layer only—validates requests, extracts auth context, and calls module services. **No business logic belongs in route handlers.**
- **`backend/app/modules/*`:** Each domain module (`auth`, `content`, `learning`, `progress`, `games`) encapsulates its own routes/wiring, Pydantic schemas, business services, and repositories/data-access logic.
- **`supabase/`:** Keeps database schema migrations and RLS policies version-controlled independently from Python/TypeScript application code.

---

## 6. Supporting Future Expansion & Scalability

To support LokVirsa's long-term vision (Punjabi Academy, Digital Library, Media & Entertainment, Culture & Heritage, Community, AI-powered tools) without introducing microservices:

- **Domain Isolation:** New features are introduced as self-contained backend modules under `backend/app/modules/` and corresponding frontend feature folders under `frontend/src/features/`.
- **Shared Platform Foundations:** Core concerns—such as authentication, multi-script language support, media handling, and design primitives—are built as reusable shared services/components rather than coupled to a single feature.
- **Horizontal Scaling Path:** LokVirsa's long-term ambition includes supporting up to **1 million concurrent users**. Keeping the frontend stateless on Vercel, the FastAPI backend stateless across horizontal replicas, and business boundaries modular prepares the codebase for growth. The folder structure alone does not provide that scale—infrastructure sizing, caching layers, database indexing/pooling, CDN optimization, load testing, and observability will be designed and verified in later phases.
- **Gradual Extraction Option:** If a specific workload (e.g., heavy media processing or AI tools) eventually demands independent scaling, its clean module boundary allows extraction later without rewriting the entire platform.

---

## 7. Open Decisions for Future Discussion

The following architectural details are intentionally left open until the relevant planning/implementation phase:

1. **Backend Hosting Provider:** Exact Python hosting target for FastAPI (e.g., Render, Railway, Fly.io, Cloud Run, etc.).
2. **Database Client Strategy in FastAPI:** Choice between direct async PostgreSQL driver (e.g., `asyncpg` / SQLAlchemy) vs. Supabase Python client, and how user JWT context is forwarded for RLS.
3. **Media Delivery & Upload Flow:** Exact strategy for video/cartoon hosting, CDN optimization, and direct-to-storage signed URLs vs. backend-proxied uploads.
4. **Next.js Rendering Strategy:** Balance between Server Components/SSR and Client Components for public learning content vs. authenticated interactive views.

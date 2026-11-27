# LokVirsa — Database Schema (Preliminary)

> **Status:** Preliminary Conceptual Design (Subject to Refinement)  
> **Aligned With:** [AGENTS.md](../AGENTS.md), [PROJECT_BRIEF.md](./PROJECT_BRIEF.md), and [ARCHITECTURE.md](./ARCHITECTURE.md)

This document outlines the database design principles, preliminary conceptual entities, relationships, and security foundations for **LokVirsa** using **PostgreSQL via Supabase**.

> **Important:** All entities and relationships described here are **preliminary**. No final table definitions, column lists, or migrations should be assumed until requirements for the relevant implementation phase are reviewed and confirmed.

---

## 1. Database Design Principles

1. **Managed PostgreSQL (Supabase):** All relational data resides in Supabase PostgreSQL, leveraging standard SQL constraints, foreign keys, and indexes.
2. **Simplicity Over Premature Complexity:** Start with only the entities needed for the initial children's learning platform; avoid creating speculative tables for distant future modules (such as Community or AI tools).
3. **Multi-Script Readiness:** Design content structures so Punjabi text can cleanly support **Shahmukhi**, **Gurmukhi**, and **Roman Punjabi** without duplicating core structural records unnecessarily.
4. **Clear Ownership & Auditability:** Include clear ownership references and standard timestamps (e.g., created/updated tracking) where appropriate.
5. **Efficient Querying:** Index frequently queried foreign keys, lookup slugs, and filter attributes to support fast page loads.
6. **Media Separation:** Store binary media files (videos, cartoons, audio, images) in **Supabase Storage**, keeping only references/metadata in PostgreSQL.

---

## 2. Preliminary Core Entities

At a conceptual level, the initial platform centers around the following potential entities:

### 2.1 Users (Identity)
- **Purpose:** Represents authenticated user accounts managed by **Supabase Auth** (`auth.users`).
- **Scope:** Handles credentials, authentication state, and core user identity rather than duplicating auth logic in custom tables.

### 2.2 Profiles
- **Purpose:** Stores application-level user information linked to an authenticated user (e.g., display name, role, preferred Punjabi script such as Shahmukhi/Gurmukhi/Roman Punjabi).
- **Note:** Depending on final product decisions, this may also need to support learner/child profiles under a parent or guardian account.

### 2.3 Categories
- **Purpose:** Organizes learning materials into clear, child-friendly topics or age/skill groupings (e.g., Alphabet, Numbers, Stories, Cartoons, Vocabulary, Games).
- **Multi-Script Consideration:** Category labels/titles should support multiple Punjabi scripts.

### 2.4 Learning Content
- **Purpose:** Represents core educational media and materials—such as cartoons, animated videos, illustrated stories, and audio/visual resources.
- **Attributes (Conceptual):** Title/descriptions across supported scripts, content type, publication status, age/level indicator, and references to media assets in Supabase Storage.

### 2.5 Lessons
- **Purpose:** Represents structured, step-by-step learning units or short interactive lessons designed for children.
- **Relationship to Learning Content:** Lessons may reference or group learning content items (text, audio, visuals, exercises) in a defined order.

### 2.6 Games
- **Purpose:** Represents interactive educational games tied to Punjabi learning (e.g., matching, vocabulary, letter recognition).
- **Attributes (Conceptual):** Game type/identifier, difficulty or target category, script support, and configuration metadata needed by the frontend/backend.

### 2.7 Progress
- **Purpose:** Tracks a learner's completion, milestones, and activity across lessons, learning content, and games.
- **Purpose in UX:** Enables children/parents to resume activities and see learning progress without over-complicating analytics early on.

---

## 3. Conceptual Relationships

```text
[ Auth Users (Supabase Auth) ]
              |
              | 1-to-1 or 1-to-many (TBD)
              v
         [ Profiles ]
              |
              | 1-to-many
              v
         [ Progress ] ------> references ------> [ Lessons / Learning Content / Games ]

[ Categories ]
      |
      | 1-to-many (or many-to-many if needed)
      +---> [ Learning Content ]
      +---> [ Lessons ]
      +---> [ Games ]
```

- **Users & Profiles:** Each authenticated account maps to application profile data. (Whether one parent account can have multiple child profiles is an open decision.)
- **Categories -> Content / Lessons / Games:** Categories group educational items so children can browse cleanly by topic.
- **Lessons & Learning Content:** Lessons organize educational steps and may link to media/story items in Learning Content.
- **Profiles -> Progress -> Learning Items:** Progress links a learner profile to completed or in-progress lessons, content items, or games.

---

## 4. Security & Row Level Security (RLS) Principles

Per [AGENTS.md](../AGENTS.md), database security is enforced at multiple layers:

1. **RLS Enabled by Default:** Every application table in PostgreSQL must have Row Level Security (`ENABLE ROW LEVEL SECURITY`) turned on.
2. **Default-Deny Posture:** With RLS enabled and no permissive policy matching, access is denied by default.
3. **User-Scoped Data Protection:**
   - Users may only read and update their own `profile` and `progress` records (verified via `auth.uid()` or backend-enforced authorization).
   - No user can access or modify another user's private progress or account data.
4. **Public vs. Restricted Content:**
   - Published learning content, categories, lessons, and games can be readable based on clear visibility rules (e.g., published status).
   - Draft/unpublished content and content-management mutations must be restricted strictly to authorized roles (e.g., admins/content editors) and enforced server-side.
5. **Backend Authority:**
   - Never rely on frontend checks alone for authorization.
   - Service-role keys must remain strictly on the backend and never be exposed to client code.

---

## 5. Open Decisions for Future Discussion

1. **Account & Learner Model:** Will children have individual accounts, or will parents/guardians manage one or more child profiles under a single account? (Impacts `users` <-> `profiles` <-> `progress` and COPPA/child-privacy considerations.)
2. **Multi-Script Storage Strategy:** Should Shahmukhi, Gurmukhi, and Roman Punjabi variants be stored in a dedicated translation/localization table or structured JSON/columns per entity?
3. **Anonymous vs. Authenticated Learning:** Can children browse and play initial lessons/games without signing in, and how does progress sync if they sign in later?
4. **Content Ordering & Lesson Structure:** Exact granularity of lessons (e.g., whether lessons contain sub-steps/blocks in a separate entity or structured content).
5. **Admin & Content Moderation Roles:** How content creators/administrators are represented and authorized for publishing cartoons, stories, lessons, and games.

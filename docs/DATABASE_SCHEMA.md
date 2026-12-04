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

### 2.2 Profiles (`public.profiles` — Implemented)
- **Purpose:** Stores application-level user information linked 1-to-1 to `auth.users(id)` (`ON DELETE CASCADE`) without duplicating passwords, credentials, or JWTs.
- **Key Columns:** `id` (UUID PK/FK), `display_name`, `avatar_url`, `preferred_script` (`public.punjabi_script`: `shahmukhi`, `gurmukhi`, `roman`), `created_at`, `updated_at`.

### 2.3 Kids Zone Learning Module Foundation (Proposed)

To support multi-script Punjabi learning (**Shahmukhi**, **Gurmukhi**, **Roman Punjabi**) without duplicating core structural records or coupling content to user progress, all `*_scripts` child tables **reuse the existing `public.punjabi_script` PostgreSQL enum** (created in migration `20261202_0001` for `public.profiles`; never recreated).

- **`public.learning_categories` + `public.learning_category_scripts`:**
  - Organizes Kids Zone topics (e.g., Alphabets, Animals, Fruits, Numbers, Colors) with `slug`, `difficulty_level` (`beginner`, `intermediate`, `advanced`), `sort_order`, `icon_path` (Supabase Storage reference), `is_published`, and timestamps.
  - Child `learning_category_scripts` stores `(category_id, script, title, description)` with `UNIQUE (category_id, script)`.
- **`public.alphabet_letters` + `public.alphabet_letter_scripts`:**
  - Core `alphabet_letters` stores script-neutral metadata only: `category_id`, `ipa` (nullable script-neutral phonetic notation), `difficulty_level`, optional `audio_path` / `image_path`, `is_published`, and timestamps.
  - Child `alphabet_letter_scripts` stores `(letter_id, script, character, letter_name, letter_order, pronunciation_note)` with `UNIQUE (letter_id, script)` and an index on `(script, letter_order)`. Keeping `letter_order` and `pronunciation_note` in the script table accounts for differing alphabetical sequences (Shahmukhi Abjad vs. Gurmukhi Varnamala) and script-specific pronunciation guidance.
- **`public.vocabulary_words` + `public.vocabulary_word_scripts`:**
  - Core `vocabulary_words` stores script-neutral metadata: `category_id`, `difficulty_level`, `part_of_speech`, `english_meaning`, `ipa` (nullable), optional `audio_path` / `image_path`, `is_published`, and timestamps.
  - Child `vocabulary_word_scripts` stores `(word_id, script, word_text, starting_letter_id, pronunciation_note)` with `UNIQUE (word_id, script)`, where `starting_letter_id` is a nullable FK to `alphabet_letters(id)` (`ON DELETE SET NULL`, indexed). Placing `starting_letter_id` on `vocabulary_word_scripts` rather than a single `primary_letter_id` on `vocabulary_words` avoids cross-script mismatch when a word's initial letter differs orthographically between Shahmukhi, Gurmukhi, and Roman, without requiring a separate M:N join table in the MVP.
- **`public.example_sentences` + `public.example_sentence_scripts`:**
  - Core `example_sentences` links to `vocabulary_words(id)` (`ON DELETE CASCADE`) with `difficulty_level`, `sort_order`, `english_translation`, optional `audio_path`, `is_published`, and timestamps.
  - Child `example_sentence_scripts` stores `(sentence_id, script, sentence_text, pronunciation_note)` with `UNIQUE (sentence_id, script)`.
- **`public.lessons` + `public.lesson_scripts` + `public.lesson_steps` (Phase 6D-A):**
  - Core `lessons` groups ordered learning steps under `learning_categories(id)` (`ON DELETE RESTRICT`) with `slug` (unique), `difficulty_level` (`public.difficulty_level` reused), `sort_order`, `estimated_minutes`, `is_published` (`false` default), and timestamps.
  - Child `lesson_scripts` stores `(lesson_id, script, title, summary)` with `UNIQUE (lesson_id, script)` reusing `public.punjabi_script`.
  - Child `lesson_steps` stores `(lesson_id, step_order, step_type, letter_id, word_id, sentence_id)` with `UNIQUE (lesson_id, step_order)` and a `CHECK` constraint enforcing that `step_type` (`letter_intro`, `word_card`, `sentence_practice`) matches the single non-null content FK.

### 2.4 Future Learning Entities (Deferred)
- **Stories, Quizzes, Games, and Progress:** Future tables for animated stories, interactive games, and user-scoped `progress` (referencing `lessons.id`) will build on these foundations while keeping learning content strictly separate from user activity.

---

## 3. Conceptual Relationships

```text
[ Auth Users (auth.users) ]
          | 1-to-1 (ON DELETE CASCADE)
          v
[ Profiles (public.profiles) ]   <-- user-scoped (auth.uid() = id)

[ learning_categories ] --1:N--> [ learning_category_scripts ]
          |
          +---1:N---> [ alphabet_letters ] --1:N--> [ alphabet_letter_scripts ]
          |                                                   ^
          |                                                   | (nullable starting_letter_id)
          +---1:N---> [ vocabulary_words ] --1:N--> [ vocabulary_word_scripts ]
                                |
                                +---1:N---> [ example_sentences ] --1:N--> [ example_sentence_scripts ]
```

- **Users & Profiles:** Each authenticated account in `auth.users` maps 1-to-1 to `public.profiles`.
- **Categories -> Alphabets & Vocabulary:** Categories group Kids Zone learning items by topic and difficulty.
- **Alphabets -> Vocabulary -> Example Sentences:** Each script variant in `vocabulary_word_scripts` can optionally reference `starting_letter_id` (`alphabet_letters.id`), and each word can have ordered example sentences.
- **Multi-Script Child Tables:** Each core learning table pairs with a `*_scripts` table keyed by `(parent_id, script)` reusing `public.punjabi_script` (`shahmukhi`, `gurmukhi`, `roman`).

---

## 4. Security & Row Level Security (RLS) Principles

Per [AGENTS.md](../AGENTS.md), database security is enforced at multiple layers:

1. **RLS Enabled by Default:** Every application table in PostgreSQL must have Row Level Security (`ENABLE ROW LEVEL SECURITY`) turned on.
2. **Default-Deny Posture:** With RLS enabled and no permissive policy matching, access is denied by default.
3. **User-Scoped Data Protection:**
   - Users may only read and update their own `profile` and `progress` records (verified via `auth.uid()` or backend-enforced authorization).
   - No user can access or modify another user's private progress or account data.
4. **Public vs. Restricted Content (Kids Zone Learning & Lessons Tables):**
   - Published learning content (`is_published = true`) in `learning_categories`, `alphabet_letters`, `vocabulary_words`, `example_sentences`, and `lessons` is readable (`SELECT`) by `anon` and `authenticated`.
   - Child `*_scripts` tables enforce `SELECT` visibility via `EXISTS` checks against their parent's `is_published = true` flag; `lesson_steps` enforces `EXISTS` checks on **both** `lessons.is_published = true` and the referenced target (`alphabet_letters`, `vocabulary_words`, or `example_sentences`) `is_published = true`.
   - Draft/unpublished content (`is_published = false`) and all write mutations (`INSERT`, `UPDATE`, `DELETE`) have no permissive policies or grants for `anon` or `authenticated`.
5. **Backend Authority & Role Switching:**
   - Never rely on frontend checks alone for authorization.
   - Service-role keys must remain strictly on the backend and never be exposed to client code.
   - Because PostgreSQL table owners (`postgres`) and `BYPASSRLS` roles bypass RLS by default, FastAPI database sessions must switch roles inside an explicit transaction: `SET LOCAL ROLE authenticated` (with verified JWT claims) for user-scoped endpoints, and `SET LOCAL ROLE anon` for public unauthenticated learning endpoints so `is_published = true` policies are always enforced by PostgreSQL.

---

## 5. Open Decisions for Future Discussion

1. **Account & Learner Model:** Will children have individual accounts, or will parents/guardians manage one or more child profiles under a single account? (Impacts `users` <-> `profiles` <-> `progress` and COPPA/child-privacy considerations.)
2. **Anonymous vs. Authenticated Learning:** Can children browse and play initial lessons/games without signing in, and how does progress sync if they sign in later?
3. **Content Ordering & Lesson Structure:** Exact granularity of lessons (e.g., whether lessons contain sub-steps/blocks in a separate entity or structured content).
4. **Admin & Content Moderation Roles:** How content creators/administrators are represented and authorized for publishing cartoons, stories, lessons, and games.

*(Note: Multi-script storage is resolved via dedicated `*_scripts` child tables reusing `public.punjabi_script`.)*

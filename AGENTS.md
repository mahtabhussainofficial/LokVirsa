# LokVirsa — Permanent Development Rules

This document defines the permanent engineering, design, architecture, security, performance, and workflow rules for **LokVirsa**. Every agent and contributor must follow these rules across all phases of the project.

---

## 1. Project Philosophy

- Build a simple, clean, and minimal product.
- Prioritize functionality, performance, security, and maintainability.
- Avoid unnecessary complexity.
- Treat this as a long-term expandable platform, not a one-time website.

---

## 2. Technology Stack

- **Frontend:** Next.js, TypeScript, Tailwind CSS, and shadcn/ui.
- **Backend:** Python and FastAPI.
- **Database:** PostgreSQL using Supabase.
- **Authentication:** Supabase Auth.
- **Storage:** Supabase Storage.
- **Deployment:** Vercel for frontend and suitable Python hosting for backend.

---

## 3. Design Rules

- **Primary brand color:** `#A3FF0F` (use with restraint as a purposeful accent paired with black `#000000` text/icons, never as noisy full-screen backgrounds).
- Use white, black, and neutral grey as supporting colors.
- **Cultural Heritage Aesthetic:** Maintain a culturally rooted Punjabi literary and heritage identity (visually grounded in calm editorial restraint, inspired by [folkpunjab.org](https://folkpunjab.org/) without copying its assets or content). Avoid generic SaaS dashboards, startup templates, or heavily rounded, shadow-heavy card UIs.
- **Multi-Script Typography & Directionality:** Support **Shahmukhi** (`dir="rtl"`, Nastaliq-style reading typography with generous line-height), **Gurmukhi** (`dir="ltr"`), and **Roman Punjabi** (`dir="ltr"`). Never assume or introduce fonts without verifying Unicode Punjabi glyph coverage, licensing (e.g., SIL OFL), and cross-browser rendering.
- No gradients.
- No excessive animations.
- No unnecessary decorative elements; use traditional literary and cultural details thoughtfully.
- Maintain consistent spacing and typography with comfortable, uncluttered reading layouts.
- Design must be responsive and accessible.

---

## 4. Architecture

- Keep frontend and backend separate.
- Use modular monolithic architecture.
- Build reusable components and services.
- Keep business logic out of UI components.
- Maintain clear separation of responsibilities.
- Design the system to support future modules.

---

## 5. Development Rules

- Work only on the specifically assigned task.
- Never implement multiple phases at once.
- Inspect existing code before modifying it.
- Never unnecessarily overwrite working files.
- Use proper TypeScript types and Python type hints.
- Follow clean coding practices.
- Write tests for important functionality.
- Update documentation when architecture changes.
- Report created, modified, and deleted files after each task.

---

## 6. Security Rules

- Never expose secrets or API keys.
- Use environment variables.
- Validate all incoming data.
- Implement proper authorization.
- Use Supabase Row Level Security.
- Never trust frontend-only security checks.
- Follow secure coding practices.

---

## 7. Performance Rules

- Optimize images and media.
- Avoid unnecessary dependencies.
- Use efficient database queries.
- Avoid unnecessary API calls.
- Prioritize fast page loading.

---

## 8. Project Workflow

- Planning first, implementation second.
- Ask before making major architectural changes.
- Do not invent missing requirements.
- Report test results honestly.
- Do not claim completion without verification.

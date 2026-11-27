# LokVirsa — Design System

> **Status:** Updated Cultural Design Direction (Planning — Pending Visual Approval)  
> **Aligned With:** [AGENTS.md](../AGENTS.md), [PROJECT_BRIEF.md](./PROJECT_BRIEF.md), and [ARCHITECTURE.md](./ARCHITECTURE.md)  
> **Primary Visual & Typography Reference:** [Folk Punjab](https://folkpunjab.org/) *(studied for cultural presentation; no assets or content may be copied)*

This document defines the cultural aesthetic, visual language, multi-script typography direction, color principles, accessibility standards, and unresolved visual decisions for **LokVirsa**. It guides a child-friendly Punjabi learning platform today (alphabets, vocabulary, stories, folk tales, cartoons, riddles, proverbs, and interactive games) while establishing a literary heritage foundation capable of growing into Punjabi literature, digital archives, and culture.

---

## 1. Core Product Design Direction

- **Culturally Rooted Punjabi Heritage Aesthetic:** LokVirsa must feel like an authentic Punjabi literary, cultural, and educational space—NOT a generic modern SaaS product, startup dashboard, or template-driven edtech app.
- **Calm, Editorial, Book-Like Structure:** Prioritize calm reading surfaces, clear typographic hierarchy, literary line spacing, and uncluttered single-column or restrained grid layouts over flashy badges, floating widgets, or excessive rounded SaaS cards.
- **Child-Friendly Without Visual Noise:** Children engage through clear stories, folk tales, riddles, proverbs, cartoons, and clean interactive activities—supported by generous whitespace, large touch targets, and obvious navigation rather than visual overcrowding.
- **Own Recognizable Identity:** Folk Punjab provides our primary benchmark for script sensitivity and literary restraint, while LokVirsa establishes its own distinct identity built around `#A3FF0F`, white, black, and neutral greys.
- **Strict Visual Restraint:**
  - **No gradients.**
  - **No excessive animations.** Motion is limited to subtle, purposeful state feedback and respects `prefers-reduced-motion`.
  - **No unnecessary decorative elements.** Cultural details must serve readability, storytelling, or navigation.

---

## 2. Confirmed Observations vs. Proposed Design Decisions

To prevent guessing or inventing undocumented details, this section separates **directly observed facts** from **proposed design decisions**.

### 2.1 Confirmed Observations from Folk Punjab (`https://folkpunjab.org/`)

Observed directly from Folk Punjab's rendered pages and loaded stylesheets (`/style.css`, `/style-shahmukhi.css`):

1. **Overall Cultural Atmosphere:** Presents a calm, bookish literary-archive aesthetic (*"the Rekhta of Punjabi poetry"*) with generous margins (`max-width: 1000px` centered layout, `60px` vertical spacing between sections), serif headings, classical poet portraits, and minimal UI chrome.
2. **Color Usage on Folk Punjab:** Uses warm parchment/paper backgrounds (`#fcfbf7`) with warm sand bands (`#f1ece3`), charcoal body text (`#212529`), deep plum-brown headings (`#432B3A`), warm taupe hairlines/borders (`#DED7CB`), terracotta accent links/underlines (`#A64B35`), and muted olive script-switch buttons (`#65705A`). No gradients or glossy SaaS cards are used.
3. **Cards & Framing on Folk Punjab:**
   - Poet and proverb/riddle grids use flat muted-background cards (`border-radius: 5px`, zero drop shadows) or simple horizontal rows separated by `1px solid #DED7CB` bottom borders.
   - Submission/editorial callouts use a traditional `5px double #DED7CB` double border.
   - Active navigation uses a crisp `4px` bottom underline rather than heavy pill buttons.
4. **Script & Typography Handling on Folk Punjab:**
   - **Shahmukhi (`lang="pa-PK"`, `direction: rtl`):** Body and poetry use Google Fonts `Noto Nastaliq Urdu` at `1.4rem` (14px on a `62.5%` root) with generous `line-height: 2.4`, `word-spacing: 3px`, and `2em` paragraph spacing. Headings, navigation, and footer switch to `Vazirmatn` so compact UI text stays crisp and aligned in RTL.
   - **Gurmukhi (`lang="pa-IN"`, LTR):** Uses `1.6rem` (16px) and `line-height: 1.7` (`1.5em` paragraph spacing), relying on system Gurmukhi fonts rather than a dedicated webfont.
   - **Roman Punjabi (LTR):** Uses `Google Sans Flex` (`1.6rem`, `line-height: 1.7`) for body text and `Shafarik` for headings (`line-height: 1.2`).
   - **Literary Verse Formatting:** Gurmukhi and Shahmukhi poetry pages center a narrow verse column (`max-width: fit-content; margin: auto; text-align-last: justify`) and wrap words for interactive dictionary lookup.

### 2.2 Confirmed LokVirsa Constraints (From `AGENTS.md` & `PROJECT_BRIEF.md`)

- **Color Palette:** Primary brand accent `#A3FF0F` supported by white, black, and neutral greys; no gradients.
- **Scripts:** Equal first-class support for **Shahmukhi (RTL)**, **Gurmukhi (LTR)**, and **Roman Punjabi (LTR)**.
- **Initial Scope & Future Growth:** Children's learning platform first (alphabets, vocabulary, stories, folk tales, cartoons, riddles, proverbs, games), expanding long-term into literature, digital archives, and cultural modules.
- **Stack:** Next.js, TypeScript, Tailwind CSS, shadcn/ui (no new packages/fonts installed until approved).

### 2.3 Proposed Design Decisions (Pending Visual Approval)

- **Adopt Folk Punjab's editorial restraint** (calm reading columns, hairline dividers, flat cards, double-ruled literary callouts for proverbs/riddles/folk quotes, underline-driven active navigation) rather than SaaS card grids.
- **Reassess `#A3FF0F` placement** so it acts as a disciplined cultural-modern signature accent rather than overwhelming the heritage atmosphere (details in Section 3).
- **Provide dedicated, verified Unicode webfonts for all three scripts**—including Gurmukhi (improving on system-font fallback so cross-OS rendering is consistent) and a Naskh companion alongside Nastaliq for compact Shahmukhi UI controls.
- **Keep existing frontend components untouched** until font, palette, and visual mockups are approved.

---

## 3. Color Principles & Reassessment of `#A3FF0F`

LokVirsa retains `#A3FF0F` as its signature brand color alongside white, black, and neutral greys, while adapting **how** `#A3FF0F` is applied to preserve a calm cultural heritage aesthetic:

### 3.1 Role of Each Color

- **White (`#FFFFFF`) — Primary Reading Canvas:** Keeps stories, lessons, Shahmukhi Nastaliq calligraphy, and Gurmukhi glyphs crisp, high-contrast, and book-like.
- **Black (`#000000`) — Primary Ink & Structural Anchors:** High-contrast headings, primary body text, crisp borders, and required foreground text/icons over `#A3FF0F`.
- **Neutral Greys — Editorial Surfaces & Dividers:** Subtle flat surfaces for story/proverb/riddle panels, `1px` row dividers, muted metadata/captions, and secondary borders (no drop shadows, no gradients).
- **Primary Brand Accent (`#A3FF0F`) — Disciplined Focal Accent:**
  - **Do:** Use sparingly for small brand mark details, active navigation or script-tab highlights, primary call-to-action buttons (always with `#000000` text/icons), active learning-step indicators, and focus highlights.
  - **Do Not:** Flood large page sections, hero backgrounds, or long-form reading surfaces with `#A3FF0F`, and **never** place white or light grey text/icons on `#A3FF0F`.

### 3.2 Cultural Palette Discipline

- Maintain a **calm paper-and-ink ratio** (predominantly white and neutral grey reading space with black typography and measured `#A3FF0F` accents) so `#A3FF0F` feels like a crisp modern marker highlighting heritage content rather than a neon gaming or SaaS interface.
- Semantic states (validation errors, completion feedback) must rely on clear text and icons alongside minimal neutral/high-contrast styling—never unapproved gradients or rainbow badges.

---

## 4. Multi-Script Typography, Directionality & Font Candidates

> **Important:** No font may be adopted in code until its **Unicode Punjabi glyph coverage**, **SIL Open Font License (or compatible open-source license)**, **cross-browser rendering**, and **visual appearance** are verified.

### 4.1 Directionality & HTML Semantics

Every text block and interactive control must declare accurate script direction and language attributes:

| Script | Direction | Recommended `lang` Tag | Layout & Alignment Rules |
| :--- | :--- | :--- | :--- |
| **Shahmukhi** | `dir="rtl"` | `pa-Arab` (or `pa-PK`) | Right-aligned prose; flipped horizontal navigation/arrows when full-page mode is RTL; logical CSS properties (`ms-*`, `me-*`, `ps-*`, `pe-*`, `text-start`) so layouts mirror cleanly. |
| **Gurmukhi** | `dir="ltr"` | `pa-Guru` (or `pa-IN`) | Left-aligned prose; generous top/bottom padding so upper vowel signs (*bindi*, *tippi*, *addak*, *matras*) and subscript letters never clip. |
| **Roman Punjabi** | `dir="ltr"` | `pa-Latn` | Left-aligned prose; clean diacritic rendering if transliteration marks are used. |

### 4.2 Proposed Font Candidates (Require Verification Before Implementation)

#### A. Shahmukhi (Perso-Arabic — RTL)

Shahmukhi requires **two distinct roles** (as confirmed on Folk Punjab): a **Nastaliq reading font** for authentic literary/story/poetry/children's reading blocks, and optionally a **clean Naskh UI companion** for compact navigation, buttons, and metadata where Nastaliq's tall sloping ligatures overflow small containers.

| Candidate | Role | License | Notes & Required Verification |
| :--- | :--- | :--- | :--- |
| **Noto Nastaliq Urdu** | Reading / Literary / Headlines | **SIL OFL 1.1** (Google Fonts) | Used by Folk Punjab; widely supported on web via OpenType. **Must verify:** rendering of Punjabi-specific Shahmukhi retroflex characters (`ݨ` `U+0768`, `ࣇ` `U+08C7`, `ݪ` `U+076A`), diacritic positioning, and legibility for children at `16px–24px`. |
| **Gulzar** | Reading / Sustained Body Text | **SIL OFL 1.1** (Google Fonts) | Contemporary Nastaliq explicitly engineered for smaller text sizes and sustained screen reading, with an accompanying Latin design. **Must verify:** Punjabi extended glyph coverage (`U+0768`, `U+08C7`) and visual suitability for children's lessons. |
| **Vazirmatn** | Compact UI / Navigation / Labels | **SIL OFL 1.1** (Google Fonts) | Used by Folk Punjab for Shahmukhi nav/headings/footer; clean Naskh proportions prevent clipping in buttons and menus. **Must verify:** Shahmukhi Punjabi extended character support in UI labels. |
| *Awami Nastaliq* *(Reference Caveat)* | *Regional Shahmukhi Specialist* | *SIL OFL 1.1 (SIL)* | Built specifically for Pakistani regional languages (`ݨ` `U+0768`, etc.), **but relies on the Graphite rendering engine**, which lacks native support in Chromium/Safari browsers. Not viable as primary webfont unless browser rendering constraints change. |

#### B. Gurmukhi (Indic — LTR)

| Candidate | Role | License | Notes & Required Verification |
| :--- | :--- | :--- | :--- |
| **Noto Sans Gurmukhi** | Children's Learning & UI / Body | **SIL OFL 1.1** (Google Fonts) | Unmodulated humanist design with multiple weights; clean, predictable glyph separation helpful for early readers. **Must verify:** *lagan matras* and conjunct clarity across sizes. |
| **Noto Serif Gurmukhi** | Literary Headings, Stories & Folklore | **SIL OFL 1.1** (Google Fonts) | Modulated serif aesthetic suited to traditional stories, proverbs, and literary archives; pairs naturally with Noto Sans Gurmukhi. **Must verify:** weight availability and small-size legibility. |
| **Mukta Mahee** | Alternative Body / UI | **SIL OFL 1.1** (Google Fonts) | Friendly humanist Gurmukhi sans-serif with clean proportions. **Must verify:** cross-browser rendering and matra spacing. |
| **Tiro Gurmukhi** | Alternative Literary Serif | **SIL OFL 1.1** (Google Fonts) | Traditional publishing/book aesthetic tailored to Gurmukhi. **Must verify:** available weights, diacritic alignment, and webfont bundling size. |

#### C. Roman Punjabi & Interface Latin (LTR)

| Candidate | Role | License | Notes & Required Verification |
| :--- | :--- | :--- | :--- |
| **Literata** | Literary Headings, Stories & Proverbs | **SIL OFL 1.1** (Google Fonts) | Book-focused serif with broad Latin Extended and combining diacritic coverage (supports over 500 languages). **Must verify:** specific Roman Punjabi transliteration marks if used. |
| **Source Serif 4** / **Newsreader** | Alternative Editorial Serif | **SIL OFL 1.1** (Google Fonts) | Strong editorial readability and Latin Extended support. **Must verify:** pairing harmony with Gurmukhi/Shahmukhi scripts. |
| **Noto Sans** | Interface UI & Clear Children's Body | **SIL OFL 1.1** (Google Fonts) | Harmonizes in stroke weight and x-height with `Noto Sans Gurmukhi`; broad Latin Extended support for Roman Punjabi diacritics. |
| **Plus Jakarta Sans** | Alternative Clean UI Sans | **SIL OFL 1.1** (Google Fonts) | Legible geometric-humanist sans for UI controls. **Must verify:** full coverage of any Roman Punjabi diacritics (macrons/underdots) before use. |

### 4.3 Typography Hierarchy & Scale Principles

Exact pixel/rem sizes will be tuned during visual prototyping, following script-aware proportions:

- **Script-Aware Line Height & Sizing:**
  - **Shahmukhi (Nastaliq):** Requires noticeably taller line-height (`~2.1–2.4`) and slightly wider word spacing than Latin/Gurmukhi so stacked diagonal ligatures and vertical dots/diacritics never collide across lines.
  - **Gurmukhi:** Requires comfortable line-height (`~1.6–1.8`) and top clearance for headline *shirorekha* and upper vowel marks.
  - **Roman Punjabi:** Standard comfortable reading rhythm (`~1.6–1.75` line-height for prose; `~1.2–1.3` for headings).
- **Hierarchy Tiers:**
  1. **Display / Story Title** — Cultural serif (or clean bold script heading in RTL), generous vertical breathing room.
  2. **Section Heading** — Clear structural divider for lessons, folk tales, or categories.
  3. **Reading / Verse Body** — Larger, uncrowded text (`>= 16px` equivalent for Roman/Gurmukhi; visually balanced scale for Nastaliq) with readable line lengths (`~55–70ch` for prose, centered/fitted columns for poetry and riddles).
  4. **UI Controls & Navigation** — Crisp, compact sans/Naskh labels for predictable taps and keyboard navigation.
  5. **Captions / Script Metadata** — Secondary neutral grey text for cultural attribution, transliteration hints, or lesson context.

---

## 5. Cultural Design Elements & Layout Patterns

LokVirsa incorporates traditional literary and cultural warmth through structure rather than ornament:

- **Editorial Container & Breathing Room:** Focused reading widths (e.g., `~960px–1040px` max content width) with generous vertical section spacing so screens feel calm and unhurried.
- **Underline & Hairline Navigation:** Clean horizontal navigation with bold active bottom-border indicators (using black or `#A3FF0F` with black text/borders) instead of cluttered multi-row SaaS toolbars.
- **Literary Framing for Proverbs, Riddles & Folk Tales:**
  - Flat neutral-grey bordered panels or subtle double-ruled borders (`border-double`) for featured proverbs, riddles, and classical sayings—evoking printed Punjabi books without drop shadows or heavy rounding.
  - Centered or comfortably bounded verse/riddle layouts with clear separation between prompt and reveal/answer interactions.
- **Children's Media & Learning Activities:**
  - Simple, clean visual framing around cartoons, audio stories, and alphabet cards; avoid excessive corner radii (`rounded-2xl`/`rounded-3xl` bubble look) in favor of crisp, minimal edges (`rounded-sm` / `rounded-md`).
  - Clear, spacious touch targets (`min-height: 44px`) for young learners on tablets and phones.
- **Future Archive Readiness:** The same editorial hierarchy—poet/author listings with `1px` neutral dividers, right/end-aligned genre/category tags, and clean script switching—scales naturally into future Punjabi literature and digital archive modules.

---

## 6. Accessibility & Responsive Standards

- **Contrast Compliance (WCAG AA+):** Black (`#000000`) on `#A3FF0F` and `#FFFFFF`, dark neutral text on light grey surfaces, and clear focus rings (`2px` solid black outline with offset).
- **Keyboard & Screen Reader Support:** Semantic HTML (`<header>`, `<nav>`, `<main>`, `<article>`, `<footer>`), skip-to-content links, proper `lang` and `dir` attributes per script fragment, and descriptive `alt` text for cultural/educational illustrations.
- **Responsive Multi-Script Behavior:** Use CSS logical properties (`margin-inline`, `padding-inline`, `text-start`) so switching between Shahmukhi (RTL) and Gurmukhi/Roman (LTR) preserves layout balance across mobile phones, tablets, and desktops.
- **Reduced Motion:** Strictly honor `prefers-reduced-motion` for any subtle interactive transitions.

---

## 7. Unresolved Design Decisions Requiring Visual Approval

Before implementing the updated design in `frontend/`, the following decisions require visual prototypes and stakeholder approval:

1. **Final Font Pairing Approval (All Three Scripts):**
   - **Shahmukhi:** `Noto Nastaliq Urdu` vs. `Gulzar` for reading content (after testing `ݨ` `U+0768` and `ࣇ` `U+08C7` glyph rendering), and whether `Vazirmatn` is used for Shahmukhi UI chrome.
   - **Gurmukhi:** `Noto Sans Gurmukhi` vs. `Noto Serif Gurmukhi` / `Mukta Mahee` / `Tiro Gurmukhi` for children's lessons vs. literary headings.
   - **Roman Punjabi / Interface Latin:** `Literata` / `Source Serif 4` vs. `Noto Sans` pairing.
2. **Neutral Surface Tone (Cool Pure Neutral vs. Warm Paper Neutral):** Whether LokVirsa keeps strict pure white/neutral greys (`#FFFFFF` / `#F5F5F5`) or adopts subtle warm paper-toned neutrals inspired by print archives while staying within `AGENTS.md`'s white/black/neutral-grey rule.
3. **`#A3FF0F` Visual Balance on Heritage Layouts:** Visual review of `#A3FF0F` button fills, active tab underlines, and badge highlights against calm literary layouts to ensure `#A3FF0F` enhances rather than clashes with the heritage tone.
4. **Multi-Script Presentation UX:** How children and learners view or toggle Shahmukhi, Gurmukhi, and Roman Punjabi (single active script switcher vs. parallel/stacked multi-script display for learners comparing scripts).
5. **Roman Punjabi Orthography Convention:** Whether Roman Punjabi uses plain intuitive spelling for children or scholarly diacritics (which dictates required Latin Extended font coverage).
6. **Card & Border Geometry:** Exact corner radius (`0–4px` editorial vs. `6px` soft) and where double-ruled literary borders apply (proverbs, riddles, folk quotes).

# ADR-001 — Editorial Warmth Redesign

- **Status:** Proposed (Gate 1)
- **Date:** 2026-12-06
- **Deciders:** Saheed Olaide (owner), OpenCode agent
- **Protocols engaged:** `visual-engine-protocol`, `ux-design-protocol`, `workflow-orchestration`, `brainstorming-protocol`, `grill-me`, `engineering-canon`, `admin-scaffold-protocol` (scaffolding), `skill-navigator`, `local-ai-coprocessor`, `station`.

## Context

The portfolio reads as "mechanical/basic". Root cause (from current-state review): a warm editorial hero (watercolor/ink + clay art)
sits on top of a *console-like spec sheet* body — monospace on every label, one repeated
eyebrow→bold-h2→gray-paragraph→"→"-link grammar ~7×, flat zinc palette, single sky accent,
pulsing dots, and high prose density. The body contradicts the art.

Additionally, the site is auto-fed from `~/professional-records` via
`pnpm sync:records → src/data/records-summary.json`, but the front-end currently **hardcodes**
domains, counts, and name-drop prose, so upstream changes do not flow into the narrative.

## Decision

Adopt an **Editorial Warmth** identity and make the home page a **data-driven, low-density narrative**.

1. **Typography:** Add self-hosted **Fraunces Variable** (display serif) for `h1/h2` + italic pull-quotes.
   Keep **Inter** for body. Demote **JetBrains Mono** to code/inline only (no mono on decorative labels).
2. **Palette:** Warm "paper & ink". Light `paper #faf6ee` / `ink #1f1b16`; dark `charcoal #14120f` / `chalk #efe9df`.
   Hairline `--line`, restrained deep-blue accent retained for links/CTAs. Retire pulsing dots and
   sky-accent-everywhere.
3. **Depth/motion:** Tier-2.5D paper elevation tokens (`--paper`, `--raised`, `--sunken`, soft shadows, hairline rules)
   + **tier-0 CSS-only** scroll fade/translate via `IntersectionObserver`, honoring `prefers-reduced-motion`.
   No JS animation libraries (protects PageSpeed 100).
4. **Home structure (aggressive minimal):** Hero → **3 editorial chapters** (one per domain: evocative line +
   1–2 flagship systems, derived from data) → **inline-SVG topography** (Edge → Mesh → Cloud) → clay production
   panel → contact. Full matrices live on `/systems`. Add a **mobile hamburger drawer** (site currently has no mobile nav).
5. **Data-driven taxonomy:** New `src/data/taxonomy.ts` adapter:
   - Reads `record.domain` **first if present** (future SOT schema), else a slug→domain override map, else **"Other Systems"**.
   - Derives counts, titles, one-line summaries, and first verified claim from `records-summary.json`.
   - Zero SOT changes now; auto-upgrades later (see §SOT alignment).
6. **Imagery:** Reuse existing hero (light/dark editorial-wash) + `operator-clay-3d` panel; optional local-MLX accents
   via `visual-engine-mcp` (Gemini cloud only if needed). All self-hosted.

## SOT alignment (future-proofing, NOT in this pass)

`parse_cgd_metadata()` forwards a fixed whitelist, so a bare `domain:` field is ignored today. To upgrade later:
1. Add `domain: edge-ml|infrastructure|web-apps` to each `.cgd.md` frontmatter (additive; validator tolerant of extra keys).
2. Add to `parse_cgd_metadata()`:
   ```python
   m = re.search(r"^domain\s*:\s*(.+)$", fm_text, re.MULTILINE)
   if m: meta["domain"] = m.group(1).strip()
   ```
3. `--rehash && --check`, then re-export. Site flips to SOT-driven taxonomy with **no site change** (adapter already reads `domain`).

## Consequences

- **Positive:** Warm, distinctive, non-mechanical identity; dramatically lower home density; real data-driven counts;
  mobile navigation; PageSpeed preserved (CSS-only); forward-compatible taxonomy.
- **Negative / risk:** New font adds ~1 variable woff2 per weight range (still self-hosted, preloaded, `font-display: swap`);
  warm paper contrast must be validated (AA/AAA) in both themes; taxonomy override map must be maintained until SOT upgrade.
- **Neutral:** Contact/booking JS flows untouched.

## Files (blueprint)

| File | Change |
|---|---|
| `package.json` | add `@fontsource-variable/fraunces` |
| `src/styles/global.css` | warm-paper/ink tokens (light+dark), Fraunces `@font-face`, editorial type scale, prose retune |
| `src/data/taxonomy.ts` *(new)* | domain config + overrides + `getDomainFor(record)` (SOT-first) + `groupProjects()` + counts |
| `src/layouts/BaseLayout.astro` | restyled header/footer, mobile nav drawer, mono-diet, serif headings |
| `src/pages/index.astro` | rebuild to minimal 3-chapter narrative from `taxonomy.ts` |
| `src/components/SystemsTopography.astro` | inline SVG node graph (accessible) |
| `src/components/MobileNav.astro` *(new, or inline in layout)* | hamburger drawer |
| `src/pages/systems/index.astro` | consume `taxonomy.ts` (drop hardcoded slug lists), restyle |
| `src/pages/projects/[slug].astro` | token restyle (serif headings via prose) |
| `src/pages/meet.astro` | token restyle |

## Verification (Gate 3)

- `pnpm build` → exit 0, all pages.
- Contrast check AA/AAA both themes (body ≥4.5:1, large ≥3:1, UI ≥3:1).
- `prefers-reduced-motion` disables scroll animations.
- Responsive: 375 / 768 / 1024 / 1440.
- Mobile drawer: keyboard focus trap, `aria-expanded`, Esc to close.
- No new JS libraries; bundle size delta checked.
- Dual-theme visual review (screenshots) + local `astro preview` before any deploy.

## Process

Local preview only this pass. Deployment remains via GitHub Actions `main` (no local CLI deploy). Gates:
Define (this ADR) → Plan approval → Build (branch) → Verify → Review → Ship.

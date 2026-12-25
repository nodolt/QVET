---
name: qvet-editorial-web
description: Build and refine QVET public marketing pages within the established editorial design and verified product boundaries.
---

# QVET editorial web

1. Read `AGENTS.md`, `docs/marketing/BRAND_AND_CONTENT.md`, the target page, its content source, and its CSS.
2. Capture the current page at desktop and mobile widths before editing.
3. Identify the one message each section must communicate. Remove repeated explanations before adding new UI.
4. Reuse the existing type, color, rule, spacing, reveal, media, and fallback systems.
5. Keep copy direct and specific. Distinguish working code, simulation evidence, the working hardware prototype, hardware specifications, field validation, and exploratory markets.
6. Make every navigation item, CTA, and disclosure functional with semantic HTML and visible focus.
7. Test 1440, 1024, 768, 430, 390, 360, and 320 pixel widths. Check reduced motion, keyboard flow, overflow, media loading, and console output.
8. Run `pnpm format:check`, `pnpm lint`, `pnpm typecheck`, `pnpm build`, and the relevant browser tests.

Keep public copy in `content/`. Use `next/image` for page images and keep the poster, data-saver, reduced-motion and WebGL fallbacks. Keep the provenance and prototype labels on `/autonomy/demo`. Do not use rounded card grids, fake dashboards or controls without a real action.

Do not create a new visual language, fake product UI, or unsupported claim to fill space.

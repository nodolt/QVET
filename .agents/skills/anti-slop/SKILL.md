---
name: anti-slop
description: "Start here to design, simplify or judge a page or section that looks generic, cluttered or AI-made: brand fit, hierarchy, type, colour, proof and optical detail."
metadata:
  group: design
---

# Anti-slop

Make a page that belongs to this product, not a template. Use one workflow to design it, cut it back, refine it or judge it.

## Use it when

- You build or redesign a page or major section.
- A page feels busy, boxed in, falsely technical, or could belong to anyone.
- A finished page needs a verdict: what to keep, fix or remove.
- For CSS techniques, use [CSS craft](../css-craft/SKILL.md). For the last visual pass before release, use [design polish](../design-polish/SKILL.md). For the words, use [headline copy](../headline-copy/SKILL.md).

## Steps

1. Write down the audience, the main user goal, what sets the product apart, the existing identity, what needs most emphasis, and the right density. Read [direction](references/direction.md).
2. Inspect the theme, tokens, primitives, spacing, radii, icons, buttons, motion and responsive patterns. Render the current page. Extend what exists.
3. Remove before adding: labels that repeat a heading, containers that spacing can replace, and decoration with no named purpose. Hide decorative borders and leave them out if the content still reads.
4. Rank the content and give space in that order. Give each major section one dominant element. Choose the component that fits the information: a table, timeline, diagram, chart, list or plain type.
5. Show the real product next to each claim. Plan one distinctive visual moment on a major marketing page and keep everything around it quiet. Read [copy and proof](references/truth.md).
6. Check each visual ingredient against [type, colour, icons and effects](references/surface.md).
7. Correct nested radii, wrapping, optical alignment, numerals and loading states with [precision](references/precision.md).
8. Review with [the audit](references/audit.md): the diagnostic tests, the seven screenshot passes, then a subtraction pass. Fix high-impact problems first.

To judge a finished page only, start at step 8. Mark each pattern, ask what purpose it serves here, and look for several unmotivated ones in the same section.

## Firm rules

- Never invent statistics, customers, testimonials, logos, ratings, partnerships, certifications, prices, urgency, legal terms, privacy claims, capabilities or live status. Label prototypes, illustrations and sample data.
- Cards, bento grids, icon tiles, eyebrows, badges, arrows, sparkles, gradients, glow, glass, grain and grid patterns each need a reason from the content or brand.
- Badges are for real status, category, permission or filter. Passive labels must not look like buttons.
- Monospace is for code, terminals, identifiers, logs, hashes and fixed-width data. Align numbers with `font-variant-numeric: tabular-nums`.
- Contrast on the final composited colours: normal text 4.5:1, large text 3:1, essential graphics and UI boundaries 3:1. Colour is never the only signal.
- Inner radius is `max(0, outer radius - inset)`. Example: 20px outer, 6px inset, 14px inner.
- Optical corrections are small, often 1-2px, and never move the hit area.
- Use a spacing scale on a 4px or 8px base. Small optical adjustments are allowed.
- No slide-up and fade-in on every section. Main content stays visible if JavaScript or animation fails. Respect `prefers-reduced-motion`.
- Keep familiar forms, navigation, dialogs and data controls. Never hide cancel or decline.
- Do not restyle unrelated components when the request is local. Keep existing brand colours unless a rebrand is in scope.
- Flagged patterns are review triggers, not bans. Keep one that serves function, brand, access or deliberate art direction.
- Do not replace one generic formula with another, or generic maximalism with generic minimalism.

## Final check

- [ ] With the name, logo and accent swapped, the page would not suit an unrelated business.
- [ ] Every section adds something new and has one clear focal point. Main actions outrank decoration.
- [ ] No needless badge, icon, border, arrow or label remains.
- [ ] Every number, chart, diagram, demo and claim is real or clearly labelled.
- [ ] Hover, focus, active, selected, loading, refresh, empty, partial, error, offline and retry states exist and hold their layout.
- [ ] Long names, large, zero and negative values, missing images, zoom and larger fonts all work.
- [ ] Contrast, keyboard use and reduced motion work at desktop, tablet and mobile widths, with no overflow or clipping.
- [ ] None of the rejection criteria apply, and working features are untouched.

## Read more

- [Direction, brand and composition](references/direction.md): goal, brand tests, product imagery, hierarchy, cards, component choice, actions, design system and density.
- [Type, colour, icons and effects](references/surface.md): typefaces, emphasis, monospace, colour, gradients, depth, icons, badges, radius, spacing and motion.
- [Copy, proof and authenticity](references/truth.md): headlines, copy, claims, dashboards, technical styling, diagrams, statistics, pricing, terms and privacy.
- [Precision](references/precision.md): nested radii, wrapping, optical alignment, numerals, loading and feedback.
- [Audit, tests and exceptions](references/audit.md): concentration, tests, workflow, passes, final checks, rejection criteria and exceptions.

Origin: five of the owner's notes, 2026-12-26: "Anti-AI-Slop Design Protocol", "Advanced Anti-Slop Design and Visual Restraint Protocol", "Visual De-Slop and Brand-Specific Design Engineering", "Visual De-Slop, Optical Precision, and Design Refinement" and "AI Design Signature Detection and Contextual De-Slop". They name no author, source or licence.

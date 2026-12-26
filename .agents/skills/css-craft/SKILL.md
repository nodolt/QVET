---
name: css-craft
description: "Start here for CSS detail: radii, alpha borders, OKLCH, gradients, masks and viewport units."
metadata:
  group: design
---

# CSS craft

Use production CSS to remove small geometric, colour and viewport defects. This is the starting skill for CSS detail.

## Use it when

- You style nested corners, borders, palettes, gradients, icons, overflow edges or full-height mobile layouts.
- For type metrics and complex controls, use [interaction precision](../interaction-precision/SKILL.md).

## Steps

1. Check browser support targets and existing tokens.
2. Pick the technique that fixes a visible defect. Prefer the simpler one when results match.
3. Apply it with a fallback for browsers that lack it.
4. Inspect the rendered result at desktop, tablet and mobile widths, with keyboard and reduced motion.

## Firm rules

- Inner radius is `max(0, outer radius - inset)`, where the inset includes padding and border.
- Use alpha borders, such as 12% black or white, on mixed surfaces. Use opaque colours where contrast must be predictable.
- Equal OKLCH lightness does not guarantee equal contrast. Measure the rendered pair.
- `svh` for stable full-height sections, `dvh` for app shells that follow the toolbar, `lvh` for the largest viewport. Give each a `100vh` fallback and prefer `min-height`.
- Icon stroke starting points on a 24-unit viewBox: 1.5 light, 2 regular, 2.5 strong.
- Masks must not hide focus rings, controls or essential text. Remove the fade at the end of the scroll.
- `mix-blend-mode: multiply` changes the whole image. It is not background removal.
- Use `min-width: 0` on flex and grid children that overflow. Do not clip focus outlines.

## Final check

- [ ] Nested corners, borders and icon weight look even.
- [ ] Gradients have no muddy or unintended middle colours, and text on them passes contrast.
- [ ] State changes cause no layout shift.
- [ ] Content stays visible as mobile browser bars appear and hide.

## Read more

[All rules and snippets](references/rules.md): radii, alpha borders, OKLCH, gradients, icon weight, masks, icon transitions, dark elevation, viewport units, multiply, refinements and verification.

Related: [dark surfaces](../dark-surfaces/SKILL.md), [native feel](../native-feel/SKILL.md), [design polish](../design-polish/SKILL.md).

Origin: the owner's note "Advanced Frontend Design Engineering", 2026-12-26. It names no author, source or licence.

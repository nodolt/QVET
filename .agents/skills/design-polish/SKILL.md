---
name: design-polish
description: "Give a built page its last visual pass: alignment, focus, metadata, labels, overflow and shadows."
metadata:
  group: design
---

# Design polish

Run a deliberate visual pass that catches unfinished details before release.

## Use it when

- The feature works and the design is settled, and you are about to finish.
- For behaviour, links and workflows, use [website QA](../website-qa/SKILL.md).

## Steps

1. Reuse existing tokens and components. Fix one-off values.
2. Align related items to shared edges and remove stray offsets.
3. Check labels, small text, status wording, focus, selection states and overflow.
4. Check metadata, icons and the social preview in the initial HTML response.
5. Profile any motion.
6. Run the ten-point pre-release audit and report what was and was not checked.

## Firm rules

- Never remove a focus indicator without a clear replacement. The example uses a 2px outline with a 3px offset.
- Selection and hover must not change size, padding or text position.
- Aim for about 60fps on 60Hz screens. 16.7ms is the whole frame budget, not a JavaScript budget.
- Social images start at 1200 by 630 pixels with key content in a safe centre.
- Layouts work down to 320 CSS pixels. Do not hide overflow defects with a blanket `overflow-x: hidden`.
- Never truncate an essential action label. Use `nowrap` only where it fits.
- Status always has words or a meaningful symbol, not colour alone. No false urgency.
- Fade overlapping elements through their parent. Use eased gradient stops for scrims.
- Technical values use `slashed-zero tabular-nums`, and the text itself is never altered.

## Final check

- [ ] Build, lint and relevant tests ran.
- [ ] Long text, empty, loading, error, hover, active, focus, selected and disabled states were viewed.
- [ ] Keyboard, reduced motion and document-level overflow were tested.
- [ ] No check is claimed that was not performed, and open defects are listed.

## Read more

[All rules and snippets](references/rules.md): alignment, metadata, animation speed, colour scales, labels, scrims, technical type, group opacity, selection, focus, overflow, small text, status, mobile heroes, shadows, hanging punctuation and the audit.

Related: [anti-slop](../anti-slop/SKILL.md), [CSS craft](../css-craft/SKILL.md), [technical SEO](../technical-seo/SKILL.md).

Origin: the owner's note "Production-Ready Design Polish and Release Audit", 2026-12-26. It names no author, source or licence.

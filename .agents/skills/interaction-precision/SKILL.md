---
name: interaction-precision
description: "Make interaction details exact: type metrics, layout stability, optimistic updates, comboboxes and shared transitions."
metadata:
  group: design
---

# Interaction precision

Get type, layout stability and complex interactions exactly right.

## Use it when

- You tune type metrics, stop layout shift, or build optimistic updates, a combobox or a shared element transition.
- For general CSS technique, start with [CSS craft](../css-craft/SKILL.md).

## Steps

1. Name the defect or interaction and the user problem behind it.
2. For type, check kerning, tracking, x-height, leading and measure at rendered size, including the fallback font.
3. For async UI, keep confirmed server data apart from optimistic state, then follow the seven-step lifecycle.
4. For controls, prefer native or existing accessible components. Add semantics, keyboard use and all states.
5. For motion, set the origin from the final placement, and let the latest intent win.
6. Verify under server failure, concurrent requests, rapid input, narrow screens and reduced motion.

## Firm rules

- Body line height starts at 1.4-1.6. Measure is about 50-75 characters, for example `max-inline-size: 65ch`. Do not force this on tables, editors or dashboards.
- CLS target is 0.1 or lower at the 75th percentile, for mobile and desktop separately. Fix disruptive shifts the metric ignores too.
- Never show an unconfirmed payment, security change or irreversible action as done.
- Rollback must not discard later successful changes. Use server-side idempotency where duplicates matter.
- Stagger nearby items by about 20-60ms and cap the total.
- Aim for about 44px touch targets on frequent mobile actions.
- Combobox: persistent label, Arrow, Enter and Escape, expanded and selected states, IME input, and no stale results.
- `view-transition-name` values are unique within a rendered state.

## Final check

- [ ] Fonts, images and data arrive without moving content.
- [ ] Rapid clicks, reversals and unmounting end in the right state.
- [ ] Every control shows what it does without hover.
- [ ] Safe areas, the mobile keyboard and unsupported features have working behaviour.

## Read more

- [Type, colour and layout](references/type-and-layout.md): typography, wrapping, optical alignment, numerals, layout shift, OKLCH and safe areas.
- [Interaction and motion](references/interaction.md): optimistic updates, origins, stagger, signifiers, combobox, interruption, disclosure, shared elements and verification.

Related: [perceived speed](../perceived-speed/SKILL.md), [motion code](../motion-code/SKILL.md).

Origin: the owner's note "Advanced Frontend Design Engineering and Interaction Precision", 2026-12-26. It names no author, source or licence.

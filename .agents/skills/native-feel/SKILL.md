---
name: native-feel
description: "Make web UI feel native: text scaling, touch targets, sheets, themes, haptics and materials."
metadata:
  group: design
---

# Native feel

Give a website the response, coherence and ergonomics of a good native app without copying an operating system.

## Use it when

- You work on touch behaviour, themes, sheets, dialogs, text scaling or translucent surfaces.
- For snippets of the motion itself, use [motion code](../motion-code/SKILL.md).

## Steps

1. Check whether native HTML or an existing component already does the job.
2. Set semantic type and colour tokens that follow the user's font size and theme.
3. Give each action three separate states: received, processing, completed or failed.
4. Match the overlay to the task: inline, popover, bottom sheet, dialog, side panel, then fullscreen.
5. Add optional effects with feature detection and a solid fallback.
6. Test the full checklist on touch, mouse and keyboard.

## Firm rules

- Text enlarges to 200% without loss, and layouts reflow at 320 CSS pixels. Never disable zoom.
- Frequent touch targets are about 44 by 44 CSS pixels. Hit areas do not overlap.
- Number transitions start at 150-350 ms, use tabular numerals and end on the accurate value. Announce only the final value.
- Success appears only after confirmation. Vibration and sound are never required.
- Blur does not make text readable. Tint the surface, check contrast on bright and dark content, and provide an opaque fallback.
- Dialogs manage initial focus, contain it, restore it, support Escape where appropriate and show a close action.
- `corner-shape: squircle` is an enhancement behind `@supports`; `border-radius` is the baseline.
- Dark mode is designed, not inverted, and never flashes the wrong theme.

## Final check

- [ ] Works with reduced motion, reduced transparency and forced colours.
- [ ] Rapid interaction, an open mobile keyboard and dialog dismissal behave.
- [ ] Scroll, focus and form state survive updates.
- [ ] Every enhancement has a working fallback, and speed was measured.

## Read more

- [Shape, type, colour and materials](references/visual.md)
- [Feedback, targets, overlays and QA](references/interaction.md): number and icon transitions, controls, touch, sheets, continuity, native-first and checklist.

Related: [CSS craft](../css-craft/SKILL.md), [dark surfaces](../dark-surfaces/SKILL.md), [ux behavior](../ux-behavior/SKILL.md).

Origin: the owner's note "Native-Quality Web Design and Interaction Engineering", 2026-12-26. It names no author, source or licence.

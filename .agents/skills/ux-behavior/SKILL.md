---
name: ux-behavior
description: "Design how one component behaves: scroll snap, sticky context, hover intent, undo and loading delay."
metadata:
  group: ux
---

# UX behavior

Make components behave the way people expect, and prevent mistakes before they happen.

## Use it when

- You decide how a carousel, table, menu, form, tooltip or loader should act.
- To choose between flows or laws, start with [ux laws](../ux-laws/SKILL.md).

## Steps

1. Look for the native behaviour or familiar convention first.
2. Say what the control will do before it is used: a specific label, a preview, or the reason it is unavailable.
3. Prevent invalid choices. Offer undo for reversible actions and confirmation for irreversible ones.
4. Keep context: scroll position, selection, URL, history and sticky headings.
5. Report real work while people wait.
6. Test rapid input, slow and failed requests, keyboard, touch and reduced motion.

## Firm rules

- Hover intent waits 200–400 ms for tooltips and menus. Direct feedback has no delay.
- Prominent loaders wait about 150–300 ms, requests start at once, and finished results are never held back.
- Prefer `scroll-snap-type: x proximity`. Never hijack vertical scrolling.
- Use `position: sticky`, not scroll listeners. Sticky parts must not cover focused controls.
- Typed confirmation is only for high-impact destruction.
- Client-side limits are not enough. The server enforces permission, validation and invariants.
- Never fake progress, stages, waiting or success.
- Reject ambiguous or unsafe input instead of guessing.

## Final check

- [ ] Interactive and static elements look different without hover.
- [ ] Failed submissions keep the entered data.
- [ ] Gestures have keyboard and pointer alternatives.
- [ ] Each technique lowers user effort.

## Read more

[All rules](references/rules.md): scroll snap, conventions, object constancy, transparency, error-proofing, hover, progress, spatial navigation, complexity, sticky context, feedforward, momentum, loaders, grouping, recognition, signifiers, proximity, input and application policy.

Related: [site features](../site-features/SKILL.md), [perceived speed](../perceived-speed/SKILL.md).

Origin: the owner's note "Behavioral UX Laws and Interaction Intelligence", 2026-12-26. It names no author, source or licence.

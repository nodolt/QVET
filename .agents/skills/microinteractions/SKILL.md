---
name: microinteractions
description: "Pick a small named pattern: icon swap, success check, toast, shimmer, menu or error shake."
metadata:
  group: motion
---

# Microinteractions

A pattern library for small moments of feedback. Choose what fits; it is not a checklist.

## Use it when

- You need a specific effect, such as a copied tick, a toast, a favourite or a skeleton reveal.
- To decide whether to animate at all, start with [motion design](../motion-design/SKILL.md).

## Steps

1. Reuse the project's motion tokens, or set them from the starting values.
2. Find the pattern in the library and read its limits first.
3. Update the real state at once, then play the visual on top.
4. Handle interruption, reversal, unmounting, failure and cancellation.
5. Add reduced motion that keeps the final state and any progress information.
6. Stay inside the motion budget: feedback first, then state, then continuity, then personality.
7. Run the motion audit.

## Firm rules

- Starting tokens: 80, 120, 180 and 280 ms, with separate enter, exit and standard curves.
- Tilt starts at 3 to 6 degrees, on hover-capable devices only, and never on forms or dashboards.
- Status text moves 1 to 3px at most.
- Confetti only after a confirmed, meaningful achievement.
- Never show success while pending, simulate processing, or extend loading for an effect.
- Never count through invented values for financial or operational metrics.
- Do not keep a copy of sensitive input for decoration.
- An error shake runs once per failed submission, with a persistent message tied to the field.
- Toasts are not the only record of an important error.

## Final check

- [ ] Rapid clicks settle on the latest state.
- [ ] No layout shift and no leftover particles, timers or listeners.
- [ ] Success, error, loading and selected states match the application.
- [ ] Mouse, touch, keyboard, reduced motion and mobile speed were tested.

## Read more

- [Pattern library](references/patterns.md): tilt, digits, status text, celebration, action menu, icon swap, success check, avatars, card stack, errors, input clear, skeleton, text reveal, shimmers, menu morph, toast, favourite, direction, checkbox.
- [Motion system and engineering](references/engineering.md): tokens, state rules, reduced motion, budget and audit.

Related: [motion code](../motion-code/SKILL.md), [anti-slop](../anti-slop/SKILL.md).

Origin: the owner's note "High-Craft Motion and Microinteraction System", 2026-12-26. It names no author, source or licence.

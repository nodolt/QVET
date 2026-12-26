---
name: motion-design
description: "Start here for motion: decide whether something should move, choose easing, duration and physics, or judge why an animation feels wrong."
metadata:
  group: motion
---

# Motion design

Decide whether something should move and how, or say why an existing animation feels wrong. This is the starting skill for motion.

## Use it when

- You add, change, question or critique an animation.
- Then open one specialist: [motion code](../motion-code/SKILL.md) to write or sequence it, or [microinteractions](../microinteractions/SKILL.md) for a named pattern.

## Steps

1. Name the purpose: confirm, explain, orient, direct, show progress or mark a real milestone. With no purpose, do not animate.
2. Check frequency. The more often an action happens, the less it moves.
3. Define the states: initial, active, transitional, final and interrupted. Keep semantic state separate from the visual.
4. Name one focal point. Nothing unrelated moves.
5. Set the origin from the element that started it, using the final placement.
6. Choose easing by role: ease-out to enter, ease-in to leave, ease-in-out between positions, linear for constant motion.
7. Choose duration by distance, size and importance from [timing](references/timing.md).
8. Test each principle that applies from [principles](references/principles.md): squash, anticipation, staging, follow-through, arcs, secondary action, exaggeration and depth.
9. Check the three geometries: visual, interactive and logical. Animate the first without shifting the other two.
10. Apply the motion budget, the tests and the rejection criteria in [quality](references/quality.md), including reduced motion and a low-powered device.

## Firm rules

- Starting durations. The lower value is for small or frequent elements, the higher for large ones:

  | Motion                                  | Duration                         |
  | --------------------------------------- | -------------------------------- |
  | Press                                   | 60-120 ms                        |
  | Hover                                   | 80-160 ms, normally from 100 ms  |
  | Toggles                                 | 100-200 ms                       |
  | Menus and tooltips                      | 100-200 ms, normally from 120 ms |
  | Popovers and small dialogs              | 150-250 ms                       |
  | Large dialogs and drawers               | 180-350 ms                       |
  | Large spatial change people must follow | 250-450 ms, when justified       |

- Stagger about 20-50 ms between items, with a cap on the total. A secondary part settles 20-60 ms after its parent.
- Acknowledge input within about 100 ms. INP is 200 ms or less at the 75th percentile. The 400 ms Doherty figure is not a target.
- Touch targets are about 44-48 CSS pixels and stay stable during animation. WCAG 2.2 AA sets a floor of 24x24 or an exception, not a goal.
- Start the real request at once. Never gate business logic, input or content on an animation finishing, on `animationend` or on `setTimeout` chains.
- Motion can be reversed from its current point, and is never the only signal.
- No `transition: all`, no permanent `will-change` across many elements, no continuous blur or shadow animation.
- Prefer native scrolling and overscroll to custom physics. Do not distort text, figures or form inputs.
- Forgive harmless input variation. Never guess ambiguous dates, money, identifiers, wallet addresses or passwords, and validate strictly at every trusted boundary.
- Chunk what people must remember into about three to five groups. This is not a limit on menus or rows.

## Final check

- [ ] Rapid activation, half-way reversal, unmounting, failure and late responses all end correctly.
- [ ] Keyboard, touch and responsive changes work. Reduced motion keeps status, focus, reading order and every function.
- [ ] It would still be pleasant after hundreds of repetitions.
- [ ] It does not slow the task, break continuity or hide information, and no rejection criterion applies.

## Read more

- [Motion principles](references/principles.md): origin, the classic principles, stagger, rubber-banding, depth and appeal.
- [Timing, easing and frequency](references/timing.md): both sets of durations and when each applies.
- [Targets, input and state](references/behaviour.md): reach, hit areas, geometry, choices, chunking, input, conventions and interruption.
- [Tokens, performance, access and review](references/quality.md): tokens, rendering cost, reduced motion, budget, tests and rejection criteria.

Related: [UX laws](../ux-laws/SKILL.md), [UI stress test](../ui-stress-test/SKILL.md).

Origin: two of the owner's notes, 2026-12-26: "Advanced Motion Design and Interaction Physics" and "Animation Principles and Behavioral Interaction Engineering". They name no author, source or licence.

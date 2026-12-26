---
name: motion-code
description: "Write motion that is already decided: CSS and TypeScript for press, springs, drag, overlays, stagger, disclosure, tooltips, shared elements, view transitions and themes."
metadata:
  group: motion
---

# Motion code

Working CSS and TypeScript for single effects and for several elements that move as one system.

## Use it when

- The motion is decided and you need to write, sequence or interrupt it.
- To decide it, start with [motion design](../motion-design/SKILL.md). To pick a small named pattern, use [microinteractions](../microinteractions/SKILL.md).

## Steps

1. Look for existing tokens, components and animation tools. Add no dependency without approval.
2. Separate three states: logically open, visually present and accepting input.
3. Take the closest [recipe](references/recipes.md) and tune it to the component. Take the overlay origin from its final placement, and return the exit to it.
4. For linked elements, overlap outgoing and incoming states so there is no blank gap. See [choreography](references/choreography.md).
5. For drag, use the phases idle, pressed, dragging, released, settling, and track the pointer directly. Give shared objects one stable identity. See [gestures](references/gestures.md).
6. Prefer `transform`, `translate`, `scale` and `opacity`. Use layout animation only when neighbours must reflow. Put positioning, entrance and press on separate layers if they fight over one transform.
7. Add the reduced-motion version and the unsupported-browser fallback.
8. Run the QA list in [state, tokens and QA](references/system.md).

## Firm rules

- Overlay entrance: 150-250 ms with opacity, decelerating, never from zero. Scale from 0.95 for a compact popover, or 0.97 and closer to 1 for dialogs, large panels and frequent overlays. Exit at about 0.8 of the entrance time.
- Move between positions with `cubic-bezier(0.4, 0, 0.2, 1)`.
- Press scale: 0.97 to 0.99 on an inner surface. Commit on click, not pointerdown.
- Error shake: 320 ms, shrinking from 6px to 2px, on a failed submission only.
- Tooltip: 400-600 ms first delay, about 300 ms skip window.
- Stagger 20-30 ms per item, capped at 120 ms. Never stagger search results, command menus, large tables or virtual lists.
- Overlap state changes by about 20-50 ms. Secondary settling is 30-60 ms.
- Stretch at most 1.12 by 0.893. Arcs start at 16-32px. One success pulse to 1.03.
- Icon crossfade 100-180 ms from about 0.90 scale. No blur on text.
- Springs start from the current position and release velocity, for example stiffness 420, damping 38, mass 1, velocity clamped to 2500. No visible bounce on menus, dialogs, forms or dashboards.
- Rubber-band only the distance past the boundary, and never save an out-of-range value.
- Handle `pointercancel`, `lostpointercapture` and unmounting. Limit `touch-action` to the drag area.
- `interpolate-size: allow-keywords` stays scoped and behind `@supports`. Avoid arbitrary `max-height`.
- Theme changes apply at once, with transitions suppressed and no flash on load.
- `view-transition-name` is unique, and the update still runs without the API.
- Hidden, exiting and collapsed controls are not focusable.

## Final check

- [ ] Works under rapid activation, reversal, touch, keyboard, theme change, unmount, resize, slow hardware and interrupted requests.
- [ ] No late acknowledgement, blank gap, stale callback, duplicate control, wrong origin, layout shift, distortion or stuck hidden state.
- [ ] Every gesture has a pointer and keyboard alternative.
- [ ] Reduced motion and older browsers get a complete result.
- [ ] The effect improves clarity, feedback, continuity or identity, and never gets in the way of the main task.

## Read more

- [Recipes](references/recipes.md): entrance, press, shake, steps, intrinsic size, theme and tooltip.
- [Choreography](references/choreography.md): curves, exits, crossfade, stagger, overlap and settling.
- [Gestures and shared elements](references/gestures.md): direct manipulation, springs, rubber band, shared identity and view transitions.
- [State, tokens, performance and QA](references/system.md)

Related: [interaction precision](../interaction-precision/SKILL.md).

Origin: two of the owner's notes, 2026-12-26: "Native-Quality Microinteraction Implementation" and "Advanced Animation Choreography and Interaction Implementation". They name no author, source or licence.

# State, tokens, performance and QA

The parts every recipe shares. Part of the [motion-code skill](../SKILL.md).

## State architecture

Separate application state from visual presence state.

Example:

Application state: Whether the menu is logically open.

Visual presence state: Whether an outgoing menu is still finishing its exit animation.

Interactive state: Whether the menu currently accepts input or focus.

Do not keep a logically closed menu accessible merely because its exit animation remains visible.

Do not make business logic depend on:

- animationend callbacks.
- Arbitrary timeouts.
- Guaranteed animation completion.
- A particular animation frame rate.

Interrupted transitions must still produce valid final application states.

## Motion tokens

- Centralize commonly reused easing curves, transition durations, press scales and motion distances.
- Avoid duplicating unrelated magic numbers across components.
- Define separate tokens for immediate feedback, contextual overlays, navigation and emphasis.
- Tune gesture physics individually where component behavior requires it.

Use coherent defaults instead of unrelated durations and curves scattered throughout the codebase.

Illustrative starting tokens:

```css
:root {
  --motion-fast: 100ms;
  --motion-press: 150ms;
  --motion-enter: 200ms;
  --motion-exit: 160ms;
  --motion-medium: 250ms;
  --motion-layout: 300ms;

  --ease-enter: cubic-bezier(0.16, 1, 0.3, 1);
  --ease-exit: cubic-bezier(0.4, 0, 1, 1);
  --ease-move: cubic-bezier(0.4, 0, 0.2, 1);

  --scale-press: 0.97;
  --scale-popover: 0.95;
  --stagger-step: 30ms;
  --stagger-max: 120ms;
}
```

Adapt these values to the project's established visual language.

Do not override a coherent existing motion system without justification.

## Transform conflicts

- Avoid multiple animation systems overwriting the same transform property.
- Separate positioning, entrance movement, pressed states and decorative motion into appropriate wrapper layers when necessary.
- Consider individual CSS `translate`, `rotate` and `scale` properties for compatible independent transforms.
- Account for their defined composition order.
- Never add wrappers without considering layout, semantics and stacking behavior.

## Rendering performance

Prefer transform and opacity for frequently animated properties.

Avoid transition: all.

Do not continuously animate expensive visual effects on large surfaces.

Use clip-path, masks, blur, shadows, and layout-affecting properties selectively and measure their actual rendering cost.

Avoid permanent will-change declarations across large component collections.

Restrict expensive animation to the elements and time periods that benefit from it.

Select native CSS or existing project utilities before introducing a new animation dependency.

## Reduced motion

Respect prefers-reduced-motion.

Disable or simplify nonessential:

- Large spatial transitions.
- Scaling.
- Rubber banding.
- Curved object flights.
- Overshoot.
- Decorative staggering.
- Blur-based icon transitions.

Preserve functional feedback, status information, focus behavior, and application state changes.

Do not rely on a single global animation-duration override that accidentally breaks component logic.

## Verification

Test every implemented interaction under:

- Theme changes during interaction.
- Component unmounting during animation.
- Browser compatibility fallbacks.
- Slow hardware and interrupted network operations.

Never apply a motion technique merely because it appears premium. Require a meaningful improvement in clarity, feedback, continuity or product identity.

Inspect each substantial animation under:

- Normal playback speed.
- Rapid repeated activation.
- Immediate reversal.
- Keyboard interaction.
- Touch interaction.
- Reduced-motion settings.
- Slow network conditions.
- Mobile rendering constraints.
- Navigation away during animation.
- Dynamic content and responsive layout changes.

Confirm:

1. No delayed input acknowledgement.
2. No blank state gaps.
3. No stale animation callbacks.
4. No duplicate interactive controls.
5. No incorrect transform origins.
6. No accidental layout shifts.
7. No distorted content.
8. No unsupported gesture-only functionality.
9. No persistent hidden or inaccessible state.
10. No motion that interferes with the primary task.

Remove animation when it worsens efficiency, clarity, accessibility, or measured performance.

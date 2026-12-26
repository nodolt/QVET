# Motion system and engineering

Sections 1 and 22 to 25 of the [microinteractions skill](../SKILL.md): tokens, state, reduced motion, budget and audit.

## Goal

Create intentional, responsive, physically coherent microinteractions that communicate application state and improve perceived interface quality.

Treat the following techniques as an interaction pattern library, not a mandatory animation checklist.

## 1. Establish a Motion System

Define reusable duration and easing tokens.

Example starting values:

```css
:root {
  --motion-instant: 80ms;
  --motion-fast: 120ms;
  --motion-normal: 180ms;
  --motion-slow: 280ms;

  --ease-enter: cubic-bezier(0.16, 1, 0.3, 1);
  --ease-exit: cubic-bezier(0.4, 0, 1, 1);
  --ease-standard: cubic-bezier(0.2, 0, 0, 1);
}
```

Rules:

- Use short durations for frequently repeated interactions.
- Use longer durations only for meaningful spatial transitions.
- Make entrances feel responsive and exits unobtrusive.
- Prefer natural acceleration and deceleration over mechanical linear movement.
- Use spring physics selectively for tactile interactions.
- Avoid excessive bouncing, overshooting, and elastic movement.
- Preserve a consistent motion language across related components.
- Treat all suggested timing values as starting points and adjust after visual testing.

## 22. Advanced Motion Engineering

Treat animation as a presentation layer, never as the source of application truth.

Every stateful animated component must support:

- Immediate semantic state updates.
- Interruption by new user input.
- Reversal or cancellation where appropriate.
- Rapid repeated interactions.
- Component unmounting and cleanup.
- Successful, failed, and cancelled asynchronous operations.
- Reduced-motion preferences.

Additional rules:

- Animate from the current rendered state where possible instead of snapping back to an initial keyframe.
- Cancel obsolete animations when the target state changes.
- Prevent stale animation completion callbacks from modifying newer application states.
- Clean up timers, event listeners, animation handles, and particle elements.
- Use requestAnimationFrame for frame-driven effects when appropriate.
- Avoid creating framework state updates for every pointer movement when direct animation values or CSS variables are more efficient.
- Prefer native CSS and the existing animation stack.
- Introduce animation libraries only when the additional complexity is justified.

## 23. Reduced-Motion Implementation

Use a scoped reduced-motion policy for decorative effects.

Example:

```css
@media (prefers-reduced-motion: reduce) {
  .decorative-motion {
    animation: none;
    transition: none;
  }
}
```

Rules:

- Preserve the final meaningful visual state when removing animation.
- Replace necessary progress information with static accessible indicators.
- Avoid blanket overrides that break functionality dependent on transition events.
- Limit continuous, nonessential movement.
- Do not treat reduced motion as an optional secondary feature.

## 24. Motion Density Budget

Do not implement all available techniques on one page.

Prioritize:

1. Functional feedback.
2. State and context transitions.
3. Spatial continuity.
4. Selective decorative personality.

Frequently used controls should feel immediate, restrained, and predictable.

Reserve expressive motion for meaningful moments and selected brand-defining interactions.

## 25. Mandatory Motion Quality Audit

After implementing animated interactions:

- Test rapid repeated clicks and interrupted transitions.
- Test backend failures and cancelled requests.
- Verify that no animation causes unintended layout shifts.
- Verify mouse, touch, and keyboard behavior.
- Verify reduced-motion behavior.
- Inspect performance on representative mobile hardware.
- Check that temporary visual elements are properly removed.
- Confirm that animation does not conceal or delay essential content.
- Confirm that all success, error, loading, and selected states reflect real application state.
- Remove motion that does not improve feedback, spatial understanding, usability, or intentional brand expression.

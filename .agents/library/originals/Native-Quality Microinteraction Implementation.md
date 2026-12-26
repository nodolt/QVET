
# Native-Quality Microinteraction Implementation

Implement refined, tactile and responsive interactions using the following production-oriented techniques. Reuse existing project infrastructure and verify browser compatibility before introducing new dependencies.

## 1. Subtle Entrance Scaling

- Prefer scaling from approximately 0.97 to 1 for small dialogs, popovers and contextual overlays.
- Combine subtle scaling with opacity when it improves visual continuity.
- Avoid scaling from zero or exaggerated entrance effects.
- Use an appropriate transform origin based on the triggering control.
- Consider 150–250 ms with a decelerating easing curve as an initial reference.

Example:

```css
@keyframes overlay-enter {
  from {
    opacity: 0;
    scale: 0.97;
  }
  to {
    opacity: 1;
    scale: 1;
  }
}

.overlay-enter {
  animation: overlay-enter 200ms
    cubic-bezier(0.32, 0.72, 0, 1) both;
}
```

- Preserve keyboard focus management and overlay semantics independently of animation.
- Disable unnecessary spatial movement for reduced-motion users.

## 2. Tactile Press Feedback

- Apply immediate, restrained pressed-state feedback to relevant interactive controls.
- Consider a scale between 0.97 and 0.99 depending on component size.
- Prefer background or opacity changes for controls where scaling creates visual instability.
- Animate an inner visual surface when necessary to preserve the outer interaction target.
- Ensure disabled and pending controls do not produce misleading feedback.

Example:

```css
.control-surface {
  transition: scale 150ms ease-out;
}

.control:not(:disabled):active .control-surface {
  scale: 0.97;
}
```

- Do not execute consequential actions on pointerdown merely to create responsiveness.
- Preserve native activation and pointer cancellation behavior.

## 3. Diminishing Error Shake

- Consider a brief horizontal shake for rejected submissions where localized motion communicates the error.
- Reduce the displacement with each oscillation.
- Keep the movement subtle and avoid shaking entire pages.
- Trigger the effect on meaningful failed attempts rather than every invalid keystroke.
- Use accessible error descriptions and invalid-state semantics.

Example:

```css
@keyframes error-shake {
  0%, 100% { translate: 0; }
  15% { translate: -6px; }
  30% { translate: 6px; }
  45% { translate: -4px; }
  60% { translate: 4px; }
  80% { translate: -2px; }
}

.error-feedback {
  animation: error-shake 320ms ease-out;
}
```

- Preserve input values and focus.
- Avoid exposing authentication details through unnecessarily specific error messages.
- Eliminate the shake for reduced-motion preferences.

## 4. Directional Step Transitions

- Establish consistent spatial relationships in multi-step workflows.
- For left-to-right interfaces, forward navigation should generally move toward the next position, with incoming content entering from the right.
- Reverse the direction when navigating backward.
- Adapt horizontal direction for right-to-left interfaces.
- Use vertical movement only when it represents a meaningful hierarchy or arrangement.
- Prefer transform-based movement inside a clipped transition container.
- Preserve form state between steps.
- Prevent outgoing and inactive steps from remaining keyboard-interactive.
- Keep focus management, URL state and browser history synchronized where applicable.
- Make transitions interruptible.
- Avoid sliding every ordinary page transition.

## 5. Intrinsic-Size Animations

- Use native intrinsic-size interpolation for expandable components in supported browsers.
- Consider `interpolate-size: allow-keywords` for transitions between a numeric dimension and `auto`.
- Scope this property to relevant components because it is inherited.
- Avoid enabling it globally in an existing application without checking unintended interactions.
- Use `calc-size()` when arithmetic involving intrinsic dimensions is genuinely necessary.

Example:

```css
.disclosure-panel {
  block-size: 0;
  overflow: clip;
}

.disclosure-panel[data-open="true"] {
  block-size: auto;
}

@supports (interpolate-size: allow-keywords) {
  .disclosure-panel {
    interpolate-size: allow-keywords;
    transition: block-size 250ms
      cubic-bezier(0.77, 0, 0.175, 1);
  }
}
```

- Provide immediate expansion and collapse in unsupported browsers, or use an existing measured-height animation.
- Avoid arbitrary max-height animations because actual content height distorts their effective timing.
- Ensure collapsed interactive content is removed from keyboard navigation and the accessibility tree.
- Use appropriate disclosure semantics and `aria-expanded`.
- Handle dynamic content changes without clipping or broken layout.

## 6. Transform-First Movement

- Prefer animating `transform`, `translate` and `opacity` for purely visual movement.
- Avoid animating `left`, `top`, margins and similar layout-changing properties when transforms satisfy the requirement.
- Use true layout animations when neighboring content must physically reflow.
- Evaluate rendering cost rather than assuming every transform is GPU-accelerated.
- Account for stacking contexts and containing blocks introduced by transforms.
- Avoid unnecessary permanent compositing layers.

Example:

```css
.toast {
  translate: 0;
  transition: translate 220ms
    cubic-bezier(0.32, 0.72, 0, 1);
}

.toast[data-exiting="true"] {
  translate: calc(100% + 24px) 0;
}
```

- Remove exiting elements from interaction at the appropriate time.
- Do not leave invisible or translated-offscreen controls focusable.

## 7. Instantaneous Theme Switching

- Apply theme changes atomically across surfaces, typography, borders and native browser controls.
- Avoid independent color transitions that temporarily produce inconsistent contrast.
- Temporarily suppress theme-related transitions during theme changes.
- Restore normal transitions after the new theme styles have been applied.
- Do not cancel unrelated functional animations or depend on suppressed transition-end events.
- Use semantic color tokens and consistent theme attributes.
- Set the appropriate CSS `color-scheme`.
- Apply the correct initial theme before the first visible paint.
- Prevent flashes of the incorrect theme during hydration.
- Persist the user's explicit preference and respect system preferences in automatic mode.
- Use the framework's existing theme provider where available.

## 8. Intent-Aware Tooltip Skip Delay

- Delay the first hover-triggered tooltip sufficiently to distinguish intentional hovering from incidental pointer movement.
- Consider approximately 400–600 ms for initial discovery.
- After a tooltip opens, permit adjacent tooltips within the same interaction group to appear immediately during a short grace period.
- Restore the initial delay when the user leaves the group.
- Consider a skip-delay window around 300 ms.
- Use the existing component library's built-in tooltip timing controls where available.

Radix reference:

```tsx
<Tooltip.Provider
  delayDuration={600}
  skipDelayDuration={300}
>
  {children}
</Tooltip.Provider>
```

- Allow keyboard users to access equivalent information.
- Preserve tooltip dismissibility, persistence and accessibility.
- Keep essential information available without relying exclusively on tooltips.
- Use popovers for content requiring meaningful interaction.

## 9. Velocity-Preserving Springs

- Preserve the user's release velocity when settling dragged components.
- Initialize the settling animation from the current position and velocity.
- Use physics-based springs for gesture-driven interactions.
- Prefer stiffness, damping and mass parameters when using Motion.
- Consider `visualDuration` where supported and appropriate.
- Avoid relying on duration-based springs for velocity continuity.
- Use strong damping for professional application controls.
- Clamp excessive release velocity to prevent unpredictable movement.
- Permit users to interrupt settling motion immediately.

Motion reference:

```ts
const releaseVelocity = Math.max(
  -2500,
  Math.min(2500, y.getVelocity())
);

animate(y, targetY, {
  type: "spring",
  stiffness: 420,
  damping: 38,
  mass: 1,
  velocity: releaseVelocity
});
```

- Treat these parameters as initial tuning values.
- Match velocity units to the animated property and library.
- Use simpler CSS transitions when gesture physics provides no meaningful benefit.

## 10. Nonlinear Rubber-Band Resistance

- Prefer native scrolling and overscroll behavior.
- For custom draggable components, reduce movement progressively beyond valid boundaries.
- Use a continuous, bounded resistance function rather than a hard stop or unrestricted overshoot.
- Preserve the direction of movement.
- Spring back toward the nearest valid boundary after release.

Example:

```ts
function rubberBand(
  overshoot: number,
  limit = 64,
  softness = 150,
  deadZone = 12
) {
  const distance = Math.max(
    0,
    Math.abs(overshoot) - deadZone
  );

  return Math.sign(overshoot) *
    limit * distance / (distance + softness);
}
```

- Pass only the displacement beyond the valid boundary, not the entire gesture distance.
- Adjust resistance according to component dimensions and interaction purpose.
- Keep drag tracking and visual movement separate from committed application state.
- Preserve scroll chaining, native gestures and accessible alternatives.

## 11. Prevent Transform Conflicts

- Avoid multiple animation systems overwriting the same transform property.
- Separate positioning, entrance movement, pressed states and decorative motion into appropriate wrapper layers when necessary.
- Consider individual CSS `translate`, `rotate` and `scale` properties for compatible independent transforms.
- Account for their defined composition order.
- Never add wrappers without considering layout, semantics and stacking behavior.

## 12. Animation Parameters as Design Tokens

- Centralize commonly reused easing curves, transition durations, press scales and motion distances.
- Avoid duplicating unrelated magic numbers across components.
- Define separate tokens for immediate feedback, contextual overlays, navigation and emphasis.
- Tune gesture physics individually where component behavior requires it.
- Respect existing project motion conventions.

## 13. Verification Requirements

Test every implemented interaction under:

- Rapid repeated activation.
- Animation reversal.
- Touch and keyboard input.
- Reduced-motion preferences.
- Theme changes during interaction.
- Component unmounting during animation.
- Browser compatibility fallbacks.
- Dynamic content and viewport resizing.
- Slow hardware and interrupted network operations.

Never apply a motion technique merely because it appears premium. Require a meaningful improvement in clarity, feedback, continuity or product identity.

# Gestures and shared elements

Drag, springs, boundaries, shared identity and view transitions. Part of the [motion-code skill](../SKILL.md).

## Direct manipulation

While a user actively holds and moves an object, its visual position should track the input directly.

Do not interpolate every pointer movement through a 150-300ms tween.

This creates a delayed, detached feeling.

Implement separate interaction phases:

idle -> pressed -> dragging -> released -> settling

During dragging:

- Disable position transitions.
- Use direct pointer coordinates or motion values.
- Batch visual updates with requestAnimationFrame when needed.
- Avoid excessive framework rerenders.
- Preserve the initial pointer-to-object offset.
- Track the relevant pointer identifier.

After release:

- Apply appropriate snapping.
- Animate to the correct final position.

Never let an obsolete animation compete with active pointer input.

## Springs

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
const releaseVelocity = Math.max(-2500, Math.min(2500, y.getVelocity()));

animate(y, targetY, {
  type: "spring",
  stiffness: 420,
  damping: 38,
  mass: 1,
  velocity: releaseVelocity,
});
```

- Treat these parameters as initial tuning values.
- Match velocity units to the animated property and library.
- Use simpler CSS transitions when gesture physics provides no meaningful benefit.

Avoid underdamped bouncing for routine utility interfaces.

Do not automatically add visible bounce to:

- Dropdown menus.
- Settings panels.
- Dialogs.
- Tooltips.
- Form controls.
- Enterprise dashboards.

Prefer critically damped or near-critically damped motion for routine spring-based transitions.

Reserve expressive overshoot for suitable playful elements, physical gestures, or meaningful occasional interactions.

Choose damping based on observed behavior rather than arbitrary spring parameters copied between libraries.

## Rubber-band resistance

Two functions are kept. Use the first for sheets and larger drags: it ignores the first 12px, and the limit and softness are separate. Use the second for small objects: it has one resistance value and reacts at once.

- Prefer native scrolling and overscroll behavior.
- For custom draggable components, reduce movement progressively beyond valid boundaries.
- Use a continuous, bounded resistance function rather than a hard stop or unrestricted overshoot.
- Preserve the direction of movement.
- Spring back toward the nearest valid boundary after release, with a controlled settling animation.

Example:

```ts
function rubberBand(
  overshoot: number,
  limit = 64,
  softness = 150,
  deadZone = 12,
) {
  const distance = Math.max(0, Math.abs(overshoot) - deadZone);

  return (Math.sign(overshoot) * limit * distance) / (distance + softness);
}
```

- Pass only the displacement beyond the valid boundary, not the entire gesture distance.
- Adjust resistance according to component dimensions and interaction purpose.
- Keep drag tracking and visual movement separate from committed application state.
- Preserve scroll chaining, native gestures and accessible alternatives.

Illustrative function:

```js
function rubberBand(distance, resistance = 50) {
  const magnitude = Math.abs(distance);
  return (
    Math.sign(distance) * ((resistance * magnitude) / (resistance + magnitude))
  );
}
```

The visual displacement approaches the resistance limit while preserving a progressively stronger feeling of constraint.

Separate:

- Raw pointer position.
- Resisted visual position.
- Valid logical application value.

Never persist out-of-range application values.

Do not use rubber banding for precise numeric controls when it misrepresents the actual selected value.

## Gesture lifecycle

Custom drag and gesture implementations must handle:

- pointerdown
- pointermove
- pointerup
- pointercancel
- lostpointercapture
- Component unmount
- Window or interaction interruption where relevant

Use setPointerCapture when the gesture needs continued event delivery after the pointer leaves the element's bounds.

Preserve native scrolling and zooming behavior.

Apply touch-action restrictions only to the exact interaction region that requires them.

Avoid disabling browser touch gestures across entire pages.

Provide equivalent non-drag pointer operations and keyboard interaction for applicable controls.

## Shared identity

When the same logical object appears in different layouts, preserve its perceived identity.

Examples:

- Thumbnail expanding into a detailed preview.
- Project card opening into a detail screen.
- Selection indicator moving between tabs.
- List item expanding into a contextual panel.

Use shared layout transitions when appropriate.

In Motion for React:

```tsx
layoutId={`project-${project.id}`}
```

The source and destination should represent the same actual object.

Do not reuse one shared identifier for unrelated objects.

Namespace identifiers across independent component groups:

```tsx
<LayoutGroup id={uniqueComponentGroupId}>...</LayoutGroup>
```

Inspect the existing library and its supported version before implementation.

Avoid using array indices as persistent object identities.

## View transitions

Consider the native View Transition API for suitable website or web application state changes.

Illustrative enhancement pattern:

```js
function transitionUpdate(update) {
  if (
    !document.startViewTransition ||
    window.matchMedia("(prefers-reduced-motion: reduce)").matches
  ) {
    update();
    return;
  }

  return document.startViewTransition(update);
}
```

Use this pattern with the framework's appropriate state-commit mechanism.

Assign unique view-transition-name values to elements that should transition independently.

Ensure the same name is not assigned to multiple participating elements within either rendered state.

Use progressive enhancement.

Navigation and application state must remain functional when the API is unsupported, interrupted, or skipped.

Do not combine native view transitions and another layout animation system on the same geometry without a specific reason.

## Layout distortion

Layout animations frequently use temporary transforms to interpolate size and position.

Inspect the moving content for unwanted distortion of:

- Typography.
- Border radii.
- Shadows.
- Icons.
- Images.
- Internal padding.

Animate nested children separately or use the library's available scale-correction facilities when necessary.

Avoid stretching text into unreadable shapes during large expansions.

Consider a shared outer container transition with a restrained internal content transition when the source and destination have different layouts.

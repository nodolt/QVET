# Advanced Animation Choreography and Interaction Implementation

## Core Objective

Build responsive, spatially coherent, physically plausible interfaces
with purposeful and interruptible transitions.

Treat animation as a system of state relationships, not a collection
of decorative effects.

Use the following values as starting defaults. Existing project motion
tokens, interaction frequency, accessibility, and measured performance
take precedence.

## 1. Entrance Easing

Use decelerating easing for elements entering the interface.

A suitable starting curve:

cubic-bezier(0.16, 1, 0.3, 1)

The movement should acknowledge the interaction immediately and settle
smoothly into its final position.

Avoid slow acceleration for routine menus, tooltips, and popovers.

## 2. Dropdown and Popover Timing

Start with 150-250ms for routine floating interfaces.

Prefer shorter durations for:

- Frequently opened menus.
- Command palettes.
- Context menus.
- Compact selectors.

Prefer longer durations only when spatial comprehension benefits.

Never delay keyboard navigation or pointer interaction until the
entrance animation finishes.

## 3. Controlled List Staggering

When a short list benefits from an entrance sequence, apply approximately
20-30ms between neighboring items.

Calculate the start delay using a capped index:

delay = min(index * 30ms, 120ms)

Avoid unbounded cumulative delays.

Do not stagger:

- Search results during typing.
- Frequently opened command menus.
- Large data tables.
- Virtualized collections.
- Essential information users need immediately.

The animation must not delay logical availability or focus.

## 4. Tactile Press Feedback

For suitable controls, slightly compress the visual representation when
pressed.

Starting implementation:

.press-visual {
  transition: transform 150ms cubic-bezier(0.16, 1, 0.3, 1);
}

.press-button:active:not(:disabled) .press-visual {
  transform: scale(0.97);
}

Keep the outer interactive hit area stable.

Avoid unnecessary scaling on text inputs, dense table controls, or
components where precise targeting matters more than tactile expression.

Support equivalent accessible interaction feedback for keyboard users.

## 5. Area-Preserving Elastic Deformation

For appropriate moving switches, knobs, and handles, introduce a subtle
stretch along the direction of travel.

Suggested maximum horizontal scale:

scaleX = 1.12

Approximate corresponding vertical compression:

scaleY = 1 / 1.12
scaleY = 0.893

This approximately preserves the object's two-dimensional area.

Apply deformation according to motion intensity or velocity.

Restore the original proportions when the object settles.

Animate the inner visual shape independently of the hit area.

Do not distort labels or essential numeric information.

## 6. Secondary Settling

Allow a secondary detail to finish slightly after its primary object.

Examples:

- A notification badge settling after its container.
- A small icon settling after a panel.
- A decorative handle reacting to a released object.

Use approximately 30-60ms of secondary delay as a starting range.

Do not delay the actual content, interaction availability, or status
announcement.

Avoid choreographing every child element independently.

## 7. Curved Object Movement

Use curved paths when an object visibly transfers between meaningful
locations.

Examples:

- A product moving toward a shopping cart.
- A file transferring into a folder.
- A card returning to its source collection.

Choose arc height relative to travel distance and surrounding content.

For compact object transfers, an arc around 16-32px often provides
a useful starting point.

Keep the destination recognizable.

Avoid curved paths for sliders, direct manipulation, precise controls,
and ordinary directional navigation.

## 8. Single-Pulse Success Feedback

Use one restrained confirmation pulse when an action genuinely succeeds.

Example progression:

scale(1) -> scale(1.03) -> scale(1)

Combine with a clear success label or meaningful icon when appropriate.

Do not pulse indefinitely.

Avoid repeated success animations for high-frequency operations.

Never represent an unconfirmed payment, upload, transaction, or
irreversible action as successful.

## 9. Movement-Specific Easing

For an existing object moving between positions, use smooth acceleration
followed by deceleration.

Starting curve:

cubic-bezier(0.4, 0, 0.2, 1)

Select the motion model according to the interaction:

Entering object:
Deceleration toward its destination.

Exiting object:
Acceleration away or a concise fade.

Persistent object changing position:
Acceleration followed by deceleration.

Actively dragged object:
Direct pointer tracking.

Released object:
Appropriate spring, snap, or velocity-based settling.

Do not apply one global easing curve to every type of movement.

## 10. Near-Final Initial Scale

Avoid making routine popovers emerge from scale(0).

Use a restrained initial state:

opacity: 0;
transform: scale(0.95);

Final state:

opacity: 1;
transform: scale(1);

The object should appear almost fully formed rather than dramatically
growing from nothing.

Use even smaller scale differences for large or frequently used panels.

## 11. Trigger-Aware Transform Origins

Anchor overlay entrances to their associated triggers.

Examples:

- Dropdown below a button: origin near its upper edge.
- Menu aligned to the right: origin near its upper-right corner.
- Popover above a trigger: origin near its lower edge.

Calculate origins from the final rendered placement.

Never assume a menu remains below its trigger when viewport constraints
force it above or beside the trigger.

For Radix UI:

.popover-content {
  transform-origin: var(--radix-popover-content-transform-origin);
}

Use the equivalent positioning information from the project's existing
overlay library.

## 12. Spatially Consistent Exits

When an overlay closes, return it visually toward the same origin from
which it opened.

This preserves the relationship between trigger and overlay.

If the original anchor no longer exists or is no longer visible, use an
appropriate short fade instead of animating toward an invalid position.

Closing animation must not obstruct focus restoration, navigation,
or subsequent interaction.

## 13. Restrained Spring Physics

Avoid underdamped bouncing for routine utility interfaces.

Do not automatically add visible bounce to:

- Dropdown menus.
- Settings panels.
- Dialogs.
- Tooltips.
- Form controls.
- Enterprise dashboards.

Prefer critically damped or near-critically damped motion for routine
spring-based transitions.

Reserve expressive overshoot for suitable playful elements, physical
gestures, or meaningful occasional interactions.

Choose damping based on observed behavior rather than arbitrary spring
parameters copied between libraries.

## 14. Direct Manipulation Without Tween Lag

While a user actively holds and moves an object, its visual position
should track the input directly.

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
- Preserve release velocity when relevant.
- Animate to the correct final position.

Never let an obsolete animation compete with active pointer input.

## 15. Asymmetric Entry and Exit Durations

Routine exit animations should generally be faster than entrances.

Suggested starting relationship:

exitDuration = entranceDuration * 0.8

Examples:

200ms entrance / 160ms exit
250ms entrance / 200ms exit

This is a visual heuristic, not a universal law.

Use different timing when object identity, spatial comprehension, or
meaningful transitions require it.

Do not shorten an important exit so aggressively that the user loses
context.

## 16. Overlapping State Transitions

When replacing one visual state with another, avoid unnecessary blank
intervals between the outgoing and incoming representations.

Weak sequence:

old state exits -> empty pause -> new state enters

Preferred sequence:

old state exits while new state enters

Overlap approximately 20-50ms as an initial experiment.

Adjust based on content type and visual clarity.

For rapidly changing text, consider a masked transition or direct state
replacement instead of overlapping unreadable text.

When two visual layers temporarily coexist:

- Only one logical interactive state should be active.
- Prevent duplicate accessible announcements.
- Prevent ghost controls from receiving pointer or keyboard input.
- Preserve stable container geometry.
- Remove obsolete visual layers after completion.

## 17. Masked Content Reveals

Prefer spatially meaningful reveals when a change has a clear direction.

Appropriate examples:

- Segmented control indicators.
- Progress tracks.
- Content revealed from a boundary.
- Selected-state text color.
- Compact directional transitions.

Use clipping, masking, or overflow-hidden wrappers where appropriate.

Illustrative CSS reveal:

.reveal-content {
  clip-path: inset(0 100% 0 0);
  transition: clip-path 200ms cubic-bezier(0.16, 1, 0.3, 1);
}

.reveal-content[data-visible="true"] {
  clip-path: inset(0 0 0 0);
}

Do not apply this to essential content that users must access immediately.

Remember that clipping visual content does not automatically remove it
from the accessibility tree or keyboard navigation.

Use the appropriate semantic state independently of its appearance.

Avoid clipping focus outlines or floating menus accidentally.

## 18. Segmented Control Color Masking

For a sliding segmented-control selection indicator, coordinate the label's
foreground color with the moving background.

Avoid causing the entire label to change color prematurely while the
selection indicator is still moving.

Advanced implementation:

- Keep one real, semantic control for each option.
- Render the indicator as an independent moving visual layer.
- Use an optional clipped duplicate visual label for the active color.
- Mark decorative duplicated text as aria-hidden.
- Exclude decorative layers from pointer interaction.
- Preserve sufficient text contrast throughout the animation.

Keep typography, padding, and positions identical between visual layers.

Use a simple color transition instead when masking creates complexity
without a visible quality improvement.

## 19. Icon Crossfades and Optical Morphing

Avoid abrupt icon replacement when the transition communicates a meaningful
relationship between states.

Examples:

- Copy -> checkmark.
- Play -> pause.
- Menu -> close.
- Save -> success.

Place outgoing and incoming icons in the same fixed-size container.

Suggested starting animation:

- Duration: 100-180ms.
- Opacity: 0 to 1 for incoming icons.
- Scale: approximately 0.90 to 1.
- Optional blur: 1-2px to 0 for small decorative icons.

Do not blur important text or large interface surfaces.

Use blur only when rendering performance remains acceptable.

Keep icon containers stable to prevent layout shifts.

Update the actual button label or accessible name according to its
functional state.

## 20. Rubber-Band Boundary Resistance

For suitable physically manipulated objects, introduce diminishing
resistance when the pointer exceeds a visual movement boundary.

Use a continuous resistance function rather than a hard jump.

Illustrative function:

function rubberBand(distance, resistance = 50) {
  const magnitude = Math.abs(distance);
  return Math.sign(distance) *
    ((resistance * magnitude) / (resistance + magnitude));
}

The visual displacement approaches the resistance limit while preserving
a progressively stronger feeling of constraint.

On release, return the object to its valid position using a controlled
settling animation.

Separate:

Raw pointer position.
Resisted visual position.
Valid logical application value.

Never persist out-of-range application values.

Do not use rubber banding for precise numeric controls when it misrepresents
the actual selected value.

## 21. Shared Element Identity

When the same logical object appears in different layouts, preserve
its perceived identity.

Examples:

- Thumbnail expanding into a detailed preview.
- Project card opening into a detail screen.
- Selection indicator moving between tabs.
- List item expanding into a contextual panel.

Use shared layout transitions when appropriate.

In Motion for React:

layoutId={`project-${project.id}`}

The source and destination should represent the same actual object.

Do not reuse one shared identifier for unrelated objects.

Namespace identifiers across independent component groups:

<LayoutGroup id={uniqueComponentGroupId}>
  ...
</LayoutGroup>

Inspect the existing library and its supported version before implementation.

Avoid using array indices as persistent object identities.

## 22. Native Browser View Transitions

Consider the native View Transition API for suitable website or web
application state changes.

Illustrative enhancement pattern:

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

Use this pattern with the framework's appropriate state-commit mechanism.

Assign unique view-transition-name values to elements that should
transition independently.

Ensure the same name is not assigned to multiple participating elements
within either rendered state.

Use progressive enhancement.

Navigation and application state must remain functional when the API
is unsupported, interrupted, or skipped.

Do not combine native view transitions and another layout animation system
on the same geometry without a specific reason.

## 23. Gesture Lifecycle Reliability

Custom drag and gesture implementations must handle:

- pointerdown
- pointermove
- pointerup
- pointercancel
- lostpointercapture
- Component unmount
- Window or interaction interruption where relevant

Use setPointerCapture when the gesture needs continued event delivery
after the pointer leaves the element's bounds.

Preserve native scrolling and zooming behavior.

Apply touch-action restrictions only to the exact interaction region
that requires them.

Avoid disabling browser touch gestures across entire pages.

Provide equivalent non-drag pointer operations and keyboard interaction
for applicable controls.

## 24. Shared Layout Distortion Prevention

Layout animations frequently use temporary transforms to interpolate
size and position.

Inspect the moving content for unwanted distortion of:

- Typography.
- Border radii.
- Shadows.
- Icons.
- Images.
- Internal padding.

Animate nested children separately or use the library's available
scale-correction facilities when necessary.

Avoid stretching text into unreadable shapes during large expansions.

Consider a shared outer container transition with a restrained internal
content transition when the source and destination have different layouts.

## 25. Animation State Architecture

Separate application state from visual presence state.

Example:

Application state:
Whether the menu is logically open.

Visual presence state:
Whether an outgoing menu is still finishing its exit animation.

Interactive state:
Whether the menu currently accepts input or focus.

Do not keep a logically closed menu accessible merely because its exit
animation remains visible.

Do not make business logic depend on:

- animationend callbacks.
- Arbitrary timeouts.
- Guaranteed animation completion.
- A particular animation frame rate.

Interrupted transitions must still produce valid final application states.

## 26. Motion Token System

Use coherent defaults instead of unrelated durations and curves
scattered throughout the codebase.

Illustrative starting tokens:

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

Adapt these values to the project's established visual language.

Do not override a coherent existing motion system without justification.

## 27. Rendering Performance

Prefer transform and opacity for frequently animated properties.

Avoid transition: all.

Do not continuously animate expensive visual effects on large surfaces.

Use clip-path, masks, blur, shadows, and layout-affecting properties
selectively and measure their actual rendering cost.

Avoid permanent will-change declarations across large component
collections.

Restrict expensive animation to the elements and time periods that
benefit from it.

Select native CSS or existing project utilities before introducing
a new animation dependency.

## 28. Reduced-Motion Behavior

Respect prefers-reduced-motion.

Disable or simplify nonessential:

- Large spatial transitions.
- Scaling.
- Rubber banding.
- Curved object flights.
- Overshoot.
- Decorative staggering.
- Blur-based icon transitions.

Preserve functional feedback, status information, focus behavior,
and application state changes.

Do not rely on a single global animation-duration override that
accidentally breaks component logic.

## 29. Required Motion QA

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

Remove animation when it worsens efficiency, clarity, accessibility,
or measured performance.

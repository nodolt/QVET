# Recipes

Working CSS and TypeScript for single effects. Part of the [motion-code skill](../SKILL.md).

## Goal

Implement refined, tactile and responsive interactions using the following production-oriented techniques. Reuse existing project infrastructure and verify browser compatibility before introducing new dependencies.

Build responsive, spatially coherent, physically plausible interfaces with purposeful and interruptible transitions.

Treat animation as a system of state relationships, not a collection of decorative effects.

Use the following values as starting defaults. Existing project motion tokens, interaction frequency, accessibility, and measured performance take precedence.

## Overlay entrance

The two notes start from different scales, and both are kept. Use 0.95 for a compact popover or dropdown beside its trigger. Use 0.97, or closer to 1, for dialogs, larger panels and overlays that open often. The curves `cubic-bezier(0.32, 0.72, 0, 1)` and `cubic-bezier(0.16, 1, 0.3, 1)` both decelerate; use the one the project already has.

- Prefer scaling from approximately 0.97 to 1 for small dialogs, popovers and contextual overlays.
- Combine subtle scaling with opacity when it improves visual continuity.
- Avoid scaling from zero or exaggerated entrance effects.
- Use an appropriate transform origin based on the triggering control.
- Consider 150–250 ms with a decelerating easing curve as an initial reference for routine floating interfaces.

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
  animation: overlay-enter 200ms cubic-bezier(0.32, 0.72, 0, 1) both;
}
```

- Preserve keyboard focus management and overlay semantics independently of animation.
- Disable unnecessary spatial movement for reduced-motion users.

Use a restrained initial state:

```css
opacity: 0;
transform: scale(0.95);
```

Final state:

```css
opacity: 1;
transform: scale(1);
```

The object should appear almost fully formed rather than dramatically growing from nothing.

Use even smaller scale differences for large or frequently used panels.

Prefer shorter durations for:

- Frequently opened menus.
- Command palettes.
- Context menus.
- Compact selectors.

Prefer longer durations only when spatial comprehension benefits.

Never delay keyboard navigation or pointer interaction until the entrance animation finishes.

## Press feedback

Both versions scale to 0.97 in 150 ms. Use the first, with the separate `scale` property, when another transform already moves the element. Use the second when nothing else uses `transform`.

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

For suitable controls, slightly compress the visual representation when pressed.

Starting implementation:

```css
.press-visual {
  transition: transform 150ms cubic-bezier(0.16, 1, 0.3, 1);
}

.press-button:active:not(:disabled) .press-visual {
  transform: scale(0.97);
}
```

Avoid unnecessary scaling on text inputs, dense table controls, or components where precise targeting matters more than tactile expression.

Support equivalent accessible interaction feedback for keyboard users.

## Error shake

- Consider a brief horizontal shake for rejected submissions where localized motion communicates the error.
- Reduce the displacement with each oscillation.
- Keep the movement subtle and avoid shaking entire pages.
- Trigger the effect on meaningful failed attempts rather than every invalid keystroke.
- Use accessible error descriptions and invalid-state semantics.

Example:

```css
@keyframes error-shake {
  0%,
  100% {
    translate: 0;
  }
  15% {
    translate: -6px;
  }
  30% {
    translate: 6px;
  }
  45% {
    translate: -4px;
  }
  60% {
    translate: 4px;
  }
  80% {
    translate: -2px;
  }
}

.error-feedback {
  animation: error-shake 320ms ease-out;
}
```

- Preserve input values and focus.
- Avoid exposing authentication details through unnecessarily specific error messages.
- Eliminate the shake for reduced-motion preferences.

## Step transitions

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

## Intrinsic size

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
    transition: block-size 250ms cubic-bezier(0.77, 0, 0.175, 1);
  }
}
```

- Provide immediate expansion and collapse in unsupported browsers, or use an existing measured-height animation.
- Avoid arbitrary max-height animations because actual content height distorts their effective timing.
- Ensure collapsed interactive content is removed from keyboard navigation and the accessibility tree.
- Use appropriate disclosure semantics and `aria-expanded`.
- Handle dynamic content changes without clipping or broken layout.

## Transform-first movement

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
  transition: translate 220ms cubic-bezier(0.32, 0.72, 0, 1);
}

.toast[data-exiting="true"] {
  translate: calc(100% + 24px) 0;
}
```

- Remove exiting elements from interaction at the appropriate time.
- Do not leave invisible or translated-offscreen controls focusable.

## Masked reveals

Prefer spatially meaningful reveals when a change has a clear direction.

Appropriate examples:

- Segmented control indicators.
- Progress tracks.
- Content revealed from a boundary.
- Selected-state text color.
- Compact directional transitions.

Use clipping, masking, or overflow-hidden wrappers where appropriate.

Illustrative CSS reveal:

```css
.reveal-content {
  clip-path: inset(0 100% 0 0);
  transition: clip-path 200ms cubic-bezier(0.16, 1, 0.3, 1);
}

.reveal-content[data-visible="true"] {
  clip-path: inset(0 0 0 0);
}
```

Do not apply this to essential content that users must access immediately.

Remember that clipping visual content does not automatically remove it from the accessibility tree or keyboard navigation.

Use the appropriate semantic state independently of its appearance.

Avoid clipping focus outlines or floating menus accidentally.

## Segmented control masking

For a sliding segmented-control selection indicator, coordinate the label's foreground color with the moving background.

Avoid causing the entire label to change color prematurely while the selection indicator is still moving.

Advanced implementation:

- Keep one real, semantic control for each option.
- Render the indicator as an independent moving visual layer.
- Use an optional clipped duplicate visual label for the active color.
- Mark decorative duplicated text as aria-hidden.
- Exclude decorative layers from pointer interaction.
- Preserve sufficient text contrast throughout the animation.

Keep typography, padding, and positions identical between visual layers.

Use a simple color transition instead when masking creates complexity without a visible quality improvement.

## Icon crossfade

Avoid abrupt icon replacement when the transition communicates a meaningful relationship between states.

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

Update the actual button label or accessible name according to its functional state.

## Success pulse

Use one restrained confirmation pulse when an action genuinely succeeds.

Example progression:

```text
scale(1) -> scale(1.03) -> scale(1)
```

Combine with a clear success label or meaningful icon when appropriate.

Do not pulse indefinitely.

Avoid repeated success animations for high-frequency operations.

Never represent an unconfirmed payment, upload, transaction, or irreversible action as successful.

## Theme switching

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

## Tooltip delay

- Delay the first hover-triggered tooltip sufficiently to distinguish intentional hovering from incidental pointer movement.
- Consider approximately 400–600 ms for initial discovery.
- After a tooltip opens, permit adjacent tooltips within the same interaction group to appear immediately during a short grace period.
- Restore the initial delay when the user leaves the group.
- Consider a skip-delay window around 300 ms.
- Use the existing component library's built-in tooltip timing controls where available.

Radix reference:

```tsx
<Tooltip.Provider delayDuration={600} skipDelayDuration={300}>
  {children}
</Tooltip.Provider>
```

- Allow keyboard users to access equivalent information.
- Preserve tooltip dismissibility, persistence and accessibility.
- Keep essential information available without relying exclusively on tooltips.
- Use popovers for content requiring meaningful interaction.

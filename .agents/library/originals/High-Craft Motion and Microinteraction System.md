## High-Craft Motion and Microinteraction System

### Core Objective

Create intentional, responsive, physically coherent microinteractions that communicate application state and improve perceived interface quality.

Treat the following techniques as an interaction pattern library, not a mandatory animation checklist.

### 1. Establish a Motion System

Define reusable duration and easing tokens.

Example starting values:

:root {
  --motion-instant: 80ms;
  --motion-fast: 120ms;
  --motion-normal: 180ms;
  --motion-slow: 280ms;

  --ease-enter: cubic-bezier(0.16, 1, 0.3, 1);
  --ease-exit: cubic-bezier(0.4, 0, 1, 1);
  --ease-standard: cubic-bezier(0.2, 0, 0, 1);
}

Rules:

- Use short durations for frequently repeated interactions.
- Use longer durations only for meaningful spatial transitions.
- Make entrances feel responsive and exits unobtrusive.
- Prefer natural acceleration and deceleration over mechanical linear movement.
- Use spring physics selectively for tactile interactions.
- Avoid excessive bouncing, overshooting, and elastic movement.
- Preserve a consistent motion language across related components.
- Treat all suggested timing values as starting points and adjust after visual testing.

### 2. Pointer-Reactive 3D Tilt

For suitable product cards and showcase objects:

- Respond to normalized pointer position using perspective and subtle rotateX and rotateY transforms.
- Begin with restrained rotation around 3 to 6 degrees.
- Optionally introduce a soft highlight that follows the pointer.
- Return smoothly to the neutral position when the pointer leaves.
- Avoid moving the actual interactive hit area.
- Restrict pointer-reactive effects to appropriate hover-capable devices.
- Disable decorative tilt under reduced-motion preferences.
- Avoid tilting ordinary dashboard cards, forms, and frequently used controls.

### 3. Staggered Numerical Transitions

When an important numerical value changes:

- Animate changed digits through short vertical movement, opacity, or subtle scale.
- Introduce a small stagger between digits when it improves readability.
- Use tabular numerals to prevent horizontal layout shifts.
- Preserve decimal separators, signs, currency symbols, and formatting.
- Update the accessible value as a complete number.
- Never announce individual animated digits to assistive technology.
- Avoid counting through fabricated intermediate values for critical financial or operational metrics.
- Do not animate every update in high-frequency data interfaces.

### 4. Text State Transitions

For related status messages such as processing and completed:

- Reserve a stable region for the changing text.
- Cross-fade outgoing and incoming text.
- Optionally introduce a brief 1 to 3px vertical movement or subtle blur.
- Prevent overlapping text from becoming visually unreadable.
- Preserve the actual semantic application state.
- Never delay important status information for an animation.
- Announce meaningful state changes using suitable accessible status mechanisms.

### 5. Localized Achievement Celebration

Use confetti only for meaningful completed achievements.

- Anchor the celebration to the originating control or completed object.
- Use a small, bounded particle system.
- Give particles natural variation in velocity, rotation, and lifespan.
- Remove particles after the effect completes.
- Do not intercept pointer events.
- Do not use confetti for routine clicks, ordinary navigation, or basic form submissions.
- Trigger only after confirmed success.
- Disable under reduced-motion preferences.
- Avoid celebratory effects in serious, high-frequency, or sensitive workflows.

### 6. Gooey Expandable Action Menus

For compact action launchers:

- Animate secondary action controls outward from a shared origin.
- Preserve the impression that the controls originate from a single launcher.
- Use a restrained liquid or connected-surface effect where suitable.
- Rotate or transform the original plus icon into a close icon when appropriate.
- Maintain predictable positions for expanded controls.
- Preserve keyboard and touch accessibility.
- Use the appropriate disclosure or menu semantics.
- Avoid expensive SVG filters when simpler transforms achieve an equivalent result.
- Provide a standard expandable menu as the fallback.

### 7. Icon State Swaps

Follow the Refined Icon State Transitions rule.

Apply to:

- Play and pause.
- Copy and copied.
- Bookmark states.
- Menu and close.
- Expand and collapse.

Requirements:

- Keep both visual states inside the same fixed-size icon slot.
- Combine subtle scale, opacity, and optional blur.
- Update accessible labels and state attributes appropriately.
- Avoid resizing adjacent content.
- Ensure rapid repeated interactions resolve to the latest state.

### 8. Animated Success Check

For confirmed successful operations:

- Reveal the success container using a restrained scale and opacity transition.
- Animate the checkmark stroke using SVG stroke-dasharray and stroke-dashoffset when suitable.
- Optionally introduce a small spring settling effect.
- Preserve a readable textual confirmation.
- Use semantic success styling from the existing design system.
- Never present success while the operation remains pending.
- Remove nonessential movement in reduced-motion mode.

### 9. Avatar Group Interaction

For genuinely interactive avatar collections:

- Elevate or enlarge the focused avatar slightly.
- Optionally apply smaller movement to immediate neighboring avatars.
- Preserve overlap order and spacing.
- Maintain individual keyboard focus indicators where avatars are actionable.
- Display additional identity information only when useful.
- Provide equivalent access on touch devices.
- Do not invent member identities, portraits, or membership counts.

### 10. Card Stack Expansion

For stacked collections or preview objects:

- Reveal underlying items through small translated or rotated movements.
- Use controlled spring motion where it supports the material metaphor.
- Maintain a stable outer layout footprint.
- Restore the stack smoothly after interaction.
- Keep actual collection contents accessible without requiring hover.
- Avoid moving cards that contain important text during reading.
- Avoid animating every card in ordinary content grids.

### 11. Restrained Error Feedback

For rejected input or invalid submission:

- Display a persistent, specific error message.
- Use appropriate semantic error styling.
- Optionally apply a short, damped horizontal shake to the affected control.
- Reduce the amplitude of successive movements.
- Trigger the effect once per deliberate invalid submission rather than repeatedly during typing.
- Do not shake the entire page.
- Preserve entered data and keyboard focus.
- Associate the error message with its input.
- Remove the shake under reduced-motion preferences.

### 12. Input Clear Dissolve

When a user explicitly clears a text field:

- Clear the underlying input immediately.
- Optionally animate a temporary, non-interactive visual representation of the outgoing text.
- Use a short opacity transition or gentle dissolve.
- Preserve the input's position and focus.
- Remove temporary visual elements after completion.
- Keep visual duplicates outside the accessibility tree.
- Never retain or duplicate sensitive input values for decorative animation.
- Prefer an immediate clear action for frequently used or security-sensitive fields.

### 13. Skeleton-to-Content Reveal

For asynchronous content loading:

- Match skeleton dimensions to the final component geometry.
- Preserve the final layout footprint to prevent layout shifts.
- Transition from the skeleton to actual content through a short cross-fade.
- Optionally apply subtle temporary blur to small transitional elements.
- Replace the skeleton immediately when content becomes available.
- Do not artificially extend loading to display an animation.
- Handle loading, loaded, empty, and error outcomes explicitly.
- Prevent indefinite skeleton states after request failure.
- Keep decorative placeholders outside the accessibility tree.

### 14. Staggered Text Reveal

For selected introductions and prominent editorial content:

- Reveal related text elements in their intended reading order.
- Use a short stagger between heading and supporting text.
- Maintain stable final text geometry.
- Avoid splitting words or letters when it harms readability.
- Do not animate every paragraph on scroll.
- Keep critical information immediately accessible.
- Do not hide essential content when JavaScript fails.
- Disable nonessential reveals under reduced-motion preferences.

### 15. Processing Text Shimmer

Use a soft shimmer across text only when it communicates genuine ongoing activity.

- Maintain a legible base text color.
- Use a soft-edged moving highlight rather than a harsh flashing sweep.
- Start the effect only while the associated operation remains active.
- Stop immediately on success, cancellation, or failure.
- Provide static status text for reduced-motion preferences.
- Never simulate processing for cosmetic purposes.
- Avoid continuous shimmer on ordinary headings and marketing text.

### 16. Organic Loading Shimmer

For selected premium loading placeholders:

- Use restrained moving gradients, soft light distribution, or subtle edge highlights.
- Keep motion slow and non-distracting.
- Match colors to the established surface system.
- Limit the animated region.
- Avoid full-screen animated blur effects.
- Stop the effect once the actual content is ready.
- Prefer static placeholders when performance or accessibility requires them.

### 17. Origin-Aware Menu Morphing

When opening a contextual menu:

- Establish a visual relationship between the trigger and menu surface.
- Animate from the actual trigger location.
- Set transform-origin according to the menu's resolved placement.
- Preserve spatial continuity through size, radius, position, and opacity where appropriate.
- Ensure correct viewport collision handling.
- Preserve expected keyboard behavior and focus management.
- Close menus through standard interaction patterns, including Escape where applicable.
- Do not leave invisible menu items interactive during exit transitions.
- Avoid morphing between unrelated interface elements.

### 18. Toast Entry and Exit

For transient application notifications:

- Introduce the toast using a short entrance transition.
- Use a faster exit when appropriate.
- Preserve a consistent notification placement.
- Avoid unnecessary movement of underlying page content.
- Reserve or manage stacking space for multiple notifications.
- Announce meaningful messages without stealing focus unnecessarily.
- Keep actionable and critical notifications available long enough to use.
- Do not rely on temporary notifications as the sole representation of important errors.
- Provide persistent feedback when users need to retain or act on the information.

### 19. Like and Favorite Microinteractions

For social or preference-based controls:

- Use a small scale pulse or restrained particle burst on activation.
- Maintain an immediate selected-state appearance.
- Preserve toggle semantics such as aria-pressed where appropriate.
- Keep the accessible name consistent for semantic toggle buttons.
- Avoid excessive particles and large movement.
- Ensure optimistic updates reconcile with the actual backend result.
- Restore the correct state if the operation fails.
- Prevent animation from blocking subsequent interactions.

### 20. Directional Navigation Feedback

For navigation controls that already contain directional icons:

- Apply a small directional translation or arrow-shape transition on hover.
- Preserve the button's dimensions and text position.
- Reflect relevant feedback during keyboard focus.
- Keep the icon's meaning recognizable.
- Do not add arrows to unrelated buttons merely to animate them.
- Respect the Anti-AI-Slop Design Protocol.

### 21. Animated Checkbox Confirmation

For checkbox selection:

- Update the checked state immediately.
- Optionally animate the checkmark stroke inside the checkbox.
- Preserve the control's dimensions.
- Use a standard native checkbox or an equivalent accessible implementation.
- Support keyboard and touch interaction.
- Preserve visible focus indicators and selected-state contrast.
- Handle checked, unchecked, indeterminate, and disabled states.
- Avoid delaying the state change until the animation completes.

### 22. Advanced Motion Engineering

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

### 23. Reduced-Motion Implementation

Use a scoped reduced-motion policy for decorative effects.

Example:

@media (prefers-reduced-motion: reduce) {
  .decorative-motion {
    animation: none;
    transition: none;
  }
}

Rules:

- Preserve the final meaningful visual state when removing animation.
- Replace necessary progress information with static accessible indicators.
- Avoid blanket overrides that break functionality dependent on transition events.
- Limit continuous, nonessential movement.
- Do not treat reduced motion as an optional secondary feature.

### 24. Motion Density Budget

Do not implement all available techniques on one page.

Prioritize:

1. Functional feedback.
2. State and context transitions.
3. Spatial continuity.
4. Selective decorative personality.

Frequently used controls should feel immediate, restrained, and predictable.

Reserve expressive motion for meaningful moments and selected brand-defining interactions.

### 25. Mandatory Motion Quality Audit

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
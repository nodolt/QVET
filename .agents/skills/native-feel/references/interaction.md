# Feedback, targets, overlays and QA

Sections 1, 4 to 6, 8 and 10 to 13 of the [native feel skill](../SKILL.md).

## 1. Core objective

Build websites and web applications that feel responsive, precise, cohesive and professionally engineered.

Apply the principles of high-quality native interfaces without copying proprietary operating system interfaces or sacrificing browser compatibility, accessibility, performance or brand identity.

## 4. Animated numerical transitions

Use meaningful numerical transitions when an actual value changes.

Suitable examples:

- Account balances.
- Quantity selectors.
- Shopping cart totals.
- Progress indicators.
- Analytics metrics.
- Completed task counts.
- Real-time application statistics.

Implementation requirements:

- Use rolling-digit, crossfade or directional slide transitions when appropriate.
- Animate from the previously displayed value toward the new authoritative value.
- Keep currency symbols, decimal separators and unchanged digits stable where practical.
- Use `font-variant-numeric: tabular-nums` to reduce horizontal movement.
- Reserve sufficient space for changing digit counts.
- Preserve locale-aware formatting through `Intl.NumberFormat`.
- Update and interrupt animations correctly when new values arrive before previous transitions finish.
- Make the final value accurate.
- Keep visual interpolation separate from authoritative application state.
- Never animate fictional changes or imply that an unconfirmed transaction succeeded.
- Avoid announcing every intermediate animation frame to screen readers.
- Announce meaningful completed updates through appropriate accessible status regions.
- Disable nonessential rolling animations when reduced-motion preferences are active.

Use approximately 150-350 ms as an initial tuning range, not a universal duration.

Avoid perpetual numerical animations on rapidly updating dashboards.

## 5. Smooth icon and symbol replacement

Do not abruptly replace icons when a control changes state if a small transition improves comprehension.

Examples:

- Play to pause.
- Copy to copied.
- Bookmark to bookmarked.
- Password visibility on to off.
- Add to remove.
- Loading to success.
- Expanded to collapsed.

Implementation requirements:

- Preserve the outer control's dimensions and position.
- Match the incoming and outgoing icons' optical weight and alignment.
- Use a short combination of opacity, scale or directional movement.
- Animate only the changing visual symbol rather than rebuilding the entire control.
- Prefer transitions using `transform` and `opacity`.
- Maintain a stable hit area during the transition.
- Update accessible names and relevant state properties immediately.
- Never make repeated clicks wait for decorative animation completion.
- Support rapid state changes without animation stacking.
- Respect reduced-motion preferences.

Use native CSS transitions or the project's existing animation system before introducing additional dependencies.

## 6. Sensory feedback and responsive controls

Every meaningful user action should produce immediate, appropriate feedback.

Distinguish three different states:

- Interaction received.
- Operation processing.
- Operation completed or failed.

Do not confuse these states.

For websites and web applications:

- Provide visible pressed or active states.
- Give immediate acknowledgment when users initiate an operation.
- Show pending feedback for asynchronous operations.
- Display success only after authoritative confirmation.
- Explain errors and preserve recoverable user input.
- Use brief visual transitions to communicate changes.
- Maintain equivalent feedback for mouse, touch and keyboard interactions.
- Use optional vibration only where supported, appropriate and permitted by the user experience.
- Feature-detect `navigator.vibrate()` before use.
- Treat web vibration as an optional enhancement, not a substitute for native haptics.
- Do not introduce vibration on ordinary marketing links or frequent navigation controls.
- Never require vibration or sound to understand a state change.

Important: browser vibration support differs across devices and browsers. Visual and accessible feedback must work independently.

## 8. Touch targets and interaction geometry

Distinguish an element's visible size from its interactive area.

A small visual icon does not require a small tap target.

- Target approximately 44 by 44 CSS pixels for frequently used touch controls where practical.
- Maintain sufficient spacing between adjacent interactive elements.
- Meet WCAG 2.2 target-size requirements, including applicable exceptions.
- Preserve compact desktop layouts where interaction precision and information density justify them.
- Increase target sizes for coarse-pointer environments when appropriate.
- Never rely exclusively on hover to reveal essential functions.
- Keep keyboard focus indicators visible.
- Avoid overlapping invisible hit areas.
- Use native buttons and links for their respective interaction semantics.

For example, a visible 20px icon inside a 44px button often provides better usability without making the interface appear oversized.

Additional requirements:

- Account for device safe areas near screen edges.
- Position bottom navigation and fixed actions away from obstructed regions.
- Preserve normal scrolling and pinch-zoom gestures.
- Avoid accidental activation during touch scrolling.

The goal is improved interaction accuracy, not universally oversized components.

## 10. Context-appropriate sheets, dialogs and popovers

Match the size and presentation of an overlay to the complexity of the task.

Do not open a fullscreen modal for a simple selection.

Choose the presentation according to context:

- Inline controls for straightforward choices.
- Dropdowns or popovers for compact contextual actions.
- Bottom sheets for suitable mobile workflows.
- Centered dialogs for focused desktop interactions.
- Side panels for contextual detail and inspection.
- Fullscreen experiences for genuinely complex or immersive tasks.

For responsive web applications, consider presenting the same logical interaction as a bottom sheet on mobile and a contextual popover or dialog on desktop.

Implementation requirements:

- Prefer native `<dialog>` or the project's proven accessible dialog primitives.
- Use modality only when interaction with the underlying page should be blocked.
- Manage initial keyboard focus correctly.
- Contain focus within modal dialogs.
- Restore focus to the initiating control when closing.
- Support Escape dismissal where appropriate.
- Include a visible and accessible close or cancel action.
- Prevent accidental interaction with the underlying page.
- Preserve form state during responsive layout changes.
- Support scrolling inside content-heavy sheets.
- Restore background scrolling and page position after dismissal.
- Account for mobile keyboards and dynamic viewport heights.
- Use `env(safe-area-inset-bottom)` where relevant to edge-to-edge layouts.
- Avoid fixed half-screen heights when the content needs more space.
- Provide non-gesture alternatives for dragging or swiping to dismiss.
- Ensure destructive or irreversible actions receive appropriate confirmation.

Use native selection controls when a custom sheet offers no meaningful improvement.

## 11. Native interaction continuity

Preserve continuity between the user's action, interface transition and resulting state.

- Anchor transitions to the originating control when appropriate.
- Preserve component identity across state changes.
- Avoid unnecessary unmounting and remounting of interactive elements.
- Maintain scroll position during ordinary state updates.
- Preserve focus during rerenders.
- Avoid resetting forms when opening or closing unrelated overlays.
- Keep pending operations independent from decorative animation lifecycles.
- Make transitions interruptible and responsive.
- Never delay access to functionality for a cosmetic effect.

The interface must remain usable while transitions are running.

## 12. Browser-native behavior first

Before implementing a custom component, inspect whether semantic HTML or an existing accessible project component already provides the required behavior.

Prefer established browser functionality for:

- Buttons.
- Links.
- Forms.
- Selection controls.
- Keyboard navigation.
- Dialogs.
- Focus management.
- Browser history.
- Text selection.
- Scrolling.

Do not replicate native behaviors through fragile JavaScript without a meaningful product requirement.

Use progressive enhancement for experimental visual capabilities.

Every interaction must remain understandable when optional animations, vibration, backdrop filters or experimental CSS features are unavailable.

## 13. Quality assurance checklist

Before marking frontend work complete:

- Test desktop and mobile layouts.
- Test mouse, touch and keyboard input.
- Test text enlargement and narrow-width reflow.
- Test light and dark themes where supported.
- Test reduced-motion preferences.
- Test reduced-transparency and forced-colors behavior where applicable.
- Verify touch target sizes and spacing.
- Verify rapid consecutive interactions.
- Verify pending, success, empty and error states.
- Test modal focus handling and dismissal.
- Test behavior while the mobile keyboard is open.
- Inspect browser support for non-Baseline features.
- Verify that optional enhancements have functional fallbacks.
- Measure performance rather than assuming visual effects are inexpensive.

Do not introduce a technique merely because it resembles a native application.

Retain it only when it improves usability, responsiveness, visual coherence or meaningful product interaction.

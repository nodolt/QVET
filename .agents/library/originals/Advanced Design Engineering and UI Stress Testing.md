
# Advanced Design Engineering and UI Stress Testing

## Core principle

Prefer interaction quality over animation quantity.

Use motion to communicate state, spatial continuity, direct manipulation and meaningful feedback.

## 1. Motion necessity audit

Before adding animations:
- Identify unnecessary existing animations.
- Remove effects that delay routine interactions.
- Avoid decorative transitions on every page section.
- Prioritize high-value interaction moments.
- Preserve instantaneous behavior where animation adds no value.

## 2. Interruptible transitions

- Allow users to reverse or interrupt active transitions.
- Continue from the current visual state rather than restarting from predefined keyframes.
- Prevent interaction locking during ordinary open and close animations.
- Cancel obsolete animation callbacks.
- Preserve consistency between visual state and application state.
- Test rapid repeated opening, closing and navigation.

## 3. Animation choreography

- Coordinate related elements through meaningful spatial and temporal relationships.
- Avoid independent animations that produce conflicting motion.
- Preserve visual continuity when items move, resize, appear or disappear.
- Use stagger only when it improves comprehension.
- Test content insertion, removal and reordering.

## 4. Gesture quality

- Maintain direct correspondence between pointer movement and manipulated elements.
- Account for velocity, drag cancellation and interrupted motion.
- Use appropriate resistance near movement boundaries.
- Distinguish deliberate gestures from ordinary scrolling.
- Preserve non-gesture alternatives for essential operations.
- Test touch and pointer input independently.

## 5. Native-quality mobile web behavior

- Account for device safe areas.
- Handle virtual keyboard interactions.
- Prevent accidental input zoom through appropriately sized text and controls.
- Avoid persistent unwanted tap-highlight states.
- Preserve expected browser zoom and scrolling behavior.
- Verify bottom sheets, dialogs and fixed elements on actual mobile browsers where available.

## 6. Animation performance

- Prefer compositor-friendly properties when appropriate.
- Avoid repeated synchronous layout calculations during motion.
- Avoid indiscriminate will-change usage.
- Inspect expensive filters, shadows and large composited layers.
- Evaluate actual frame timing and interaction responsiveness.
- Avoid claiming smooth performance without measurement.

## 7. Adversarial content testing

Test components using:
- Very long names.
- Unbroken strings.
- Unexpected Unicode characters.
- Right-to-left text where supported.
- Translated labels.
- Missing values.
- Missing or failed images.
- Zero records.
- Large datasets.
- Extremely large and small numeric values.
- Slow and interrupted network requests.
- Expired authentication.
- Repeated rapid interaction.

Ensure the interface remains usable rather than merely visually intact.

## 8. Layout stability

- Reserve appropriate space for asynchronous content.
- Prevent controls from moving while users interact with them.
- Account for font loading and dynamic text.
- Preserve the dimensions of loading and loaded components.
- Prevent navigation indicators from jumping unexpectedly.
- Verify cumulative layout shifts through browser instrumentation where appropriate.

## 9. Strict motion review

Evaluate every meaningful animation for:
- Purpose.
- Duration.
- Easing.
- Direction.
- Interruptibility.
- Accessibility.
- Responsiveness.
- Rendering cost.

Report specific component locations and proposed corrections.

Reject unnecessary or disruptive motion.

## 10. Deliberate prototyping

For important, unresolved design decisions:
- Prototype a small number of meaningfully different approaches.
- Compare them against the same product requirements.
- Evaluate interaction clarity and implementation complexity.
- Select the strongest approach rather than combining every attractive effect.
- Avoid expensive design exploration for trivial changes.

## 11. Design preference learning

When the user repeatedly corrects an interface decision:
- Identify the durable preference behind the correction.
- Distinguish project-specific preferences from universal requirements.
- Propose a narrowly scoped design-system rule.
- Preserve examples of correct and incorrect execution.
- Update reusable instructions only when authorized.
- Avoid overfitting future interfaces to a single historical correction.

## 12. Reference-driven execution

Consult approved specialist design skills when relevant.

Prefer current upstream documentation over stale duplicated summaries.

Preserve the project's established brand, architecture and accessibility requirements when external design recommendations conflict with local constraints.

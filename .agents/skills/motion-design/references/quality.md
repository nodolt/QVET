# Tokens, performance, access and review

How to build, budget, test and reject motion. Part of the [motion-design skill](../SKILL.md).

## Motion tokens

- Define reusable duration, easing, distance and spring tokens.
- Establish distinct motion roles for feedback, entrance, exit, spatial movement and celebration.
- Reuse transition patterns across related components.
- Avoid indiscriminate `transition: all`.
- Explicitly select animatable properties.
- Preserve intentional deviations when interaction context requires them.
- Use the project's existing motion infrastructure before introducing new dependencies.

## Rendering performance

- Prefer `transform` and `opacity` for appropriate high-frequency animations.
- Measure the rendering cost of properties that trigger layout or paint.
- Avoid continuous animation of expensive blur, shadow and filter effects.
- Avoid applying permanent `will-change` declarations across many elements.
- Batch layout measurements and DOM mutations.
- Use frame-aligned pointer updates for interactive movement.
- Test motion on realistic mobile hardware rather than only powerful desktop devices.
- Remove animations that introduce measurable interaction latency or dropped frames.

## Reduced motion and access

- Respect `prefers-reduced-motion` in CSS and JavaScript-driven motion.
- Avoid flashing, excessive zooming and unnecessary parallax.
- Provide appropriate controls for persistent automatically moving content.

Replace unnecessary spatial movement, scaling, parallax, overshoot, and rotation with immediate state changes or restrained opacity transitions.

Preserve:

- Status feedback.
- Keyboard navigation.
- Focus management.
- Reading order.
- All application functionality.

Avoid blanket rules that remove every animation if this also breaks essential interaction behavior.

Motion must never be the sole means of communicating information.

## Motion budget

Each animation must justify its existence by fulfilling at least one purpose:

- Confirming an action.
- Explaining a state change.
- Preserving spatial orientation.
- Directing attention.
- Communicating meaningful progress.
- Reinforcing a significant product moment.

Remove animations that provide none of these benefits.

A website with fewer carefully designed transitions is often superior to one in which every component animates.

## Implementation and testing

Before completing an interaction:

1. Inspect existing motion tokens and component conventions.
2. Identify the interaction's frequency and purpose.
3. Define all relevant application states.
4. Choose the simplest implementation that meets the requirements.
5. Preserve keyboard, pointer, touch, and accessibility behavior.
6. Prefer transform and opacity where appropriate.
7. Avoid unnecessary layout recalculation and expensive visual effects.
8. Test on mobile and under reduced processing performance.
9. Test rapid repetition, interruption, failure, and cancellation.
10. Remove motion that does not improve the experience.

For every significant animation, test:

- Rapid repeated activation.
- Reversal halfway through playback.
- Navigation or unmounting during playback.
- Asynchronous requests finishing during playback.
- Keyboard activation and focus movement.
- Touch interaction.
- Reduced-motion mode.
- Low-powered devices.
- Responsive layout changes.

Reject animations that reduce task speed, break interaction continuity, obscure information or compromise accessibility.

## Rejection criteria

Reject an interaction design if it:

- Delays the user unnecessarily.
- Produces competing animated elements.
- Breaks under repeated input.
- Destabilizes hit areas.
- Makes content harder to read.
- Disguises actual application latency.
- Weakens input validation or system security.
- Sacrifices accessibility for visual effects.
- Introduces decorative motion without functional justification.

The final objective is not to create visibly animated software.

The objective is to create software that feels responsive, coherent, predictable, and exceptionally refined.

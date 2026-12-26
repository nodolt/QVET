# Motion principles

The classic principles, and when each one helps an interface. Part of the [motion-design skill](../SKILL.md).

## Goal

Treat motion as an integral part of interaction design. Every animation should communicate meaning, preserve continuity, reinforce feedback or contribute intentional brand expression.

Design interfaces that feel deliberately engineered, physically coherent, immediately responsive, predictable, and effortless to operate.

Motion must communicate meaning rather than decorate components.

Evaluate every interaction against four dimensions:

1. Physical credibility.
2. Cognitive clarity.
3. Interaction efficiency.
4. Accessibility.

Prefer interaction quality over animation quantity.

## Origin

- Anchor transitions to the element or location that initiated the interaction.
- Make menus, popovers and contextual panels appear from their triggering controls.
- Set `transform-origin` according to the actual placement of the component.
- Account for collision detection when overlays change placement near viewport boundaries.
- Preserve spatial relationships during expansion and contraction.
- Avoid center-origin scaling when another origin communicates the interaction more clearly.

## Squash and stretch

- Use subtle deformation for interactions that benefit from physical expressiveness.
- Consider elastic selection indicators, drag handles and tactile button feedback.
- Animate decorative wrappers or backgrounds rather than distorting readable text.
- Avoid elastic deformation in dense tables, precise controls and professional data-entry workflows.

Use subtle deformation to communicate pressure, elasticity, and impact.

- Apply slight compression to appropriate pressed controls.
- Preserve the perceived mass and proportions of moving objects.
- Use stronger deformation only for playful, infrequent interactions.
- Avoid distorting typography, financial data, form inputs, and dense content.
- Keep the interactive hit area stable while its visual representation transforms.

Do not make every button behave like a rubber object.

## Anticipation

- Use brief anticipatory movement when it improves comprehension of an impending action.
- Consider a subtle compression before expansion or a small directional preparation before larger movement.
- Keep anticipation proportionate to the consequence and scale of the interaction.
- Never create unnecessary backward movement before routine navigation.
- Avoid delaying direct manipulation or high-frequency actions.
- Ensure the user receives immediate acknowledgment even when an anticipatory sequence exists.

Introduce small preparatory movements before significant spatial transitions.

Examples:

- A send icon briefly moves backward before departing.
- A draggable card slightly lifts before movement.
- A collapsible object prepares for expansion.

Anticipation should clarify the upcoming action, not introduce artificial delay.

Start processing the actual user request immediately.

Never delay routine navigation, typing, submitting, or selecting merely to complete an anticipation animation.

## Staging and attention

Direct attention toward the element that matters most at that moment.

- Avoid simultaneous competing animations.
- Use contrast, layering, opacity, and motion selectively.
- Prioritize primary feedback over decorative effects.
- Preserve the visibility of important surrounding information.
- Do not animate unrelated components when another component changes state.

Every animation sequence should possess a clear focal point.

- Make the most important information or action distinctive within its immediate context.
- Consider differences in contrast, scale, weight, position or restrained motion.
- Do not make every element compete for visual attention.
- Never rely exclusively on animation or color to indicate importance.
- Ensure emphasis reflects user value rather than manipulative commercial prioritization.

## States before transitions

Design meaningful animation states before implementing transitions.

Define:

- Initial state.
- Active or interaction state.
- Transitional state, when needed.
- Final state.
- Interrupted or cancelled state.

Use CSS transitions for simple state changes. Use keyframes for choreographed sequences. Use physics-based motion for interruptible spatial interactions when justified.

Do not build animations around arbitrary chains of setTimeout calls.

Treat animations as transitions between application states, not independent events disconnected from application logic.

## Follow-through and overlap

- Use small differences in timing to communicate the relationship between connected elements.
- Avoid excessive movement after the interface has reached its functional destination.
- Never delay input handling until decorative secondary motion finishes.

Allow visually dependent pieces to settle slightly after the primary object.

Appropriate applications:

- Toast notifications.
- Floating panels.
- Expandable controls.
- Draggable objects.
- Confirmation graphics.

Keep secondary delays small, typically around 20-60ms when useful.

Do not delay readable content, keyboard focus, or interactive availability. Nested animations should remain subordinate to the parent transition.

Avoid staggered entrances across entire interfaces.

## Staggering

Values differ by use: 20-50 ms between items in a group, 20-60 ms for a secondary part that settles after its parent, and 20-30 ms capped at 120 ms for lists built with [motion code](../../motion-code/references/choreography.md#staggered-lists).

- Use small incremental delays when revealing related groups of elements.
- Prefer stagger intervals around 20–50 ms as an initial design reference.
- Cap total sequence delay to prevent long lists from producing increasingly slow entrances.
- Animate only the relevant visible elements.
- Never delay usability or access to content behind a stagger sequence.
- Avoid replaying entry animations during routine data updates or repeated navigation.

## Arcs

- Consider curved trajectories when an object moves between distinct spatial locations.
- Use arcs for expressive object movement, drag-and-drop transitions and selected shared-element transitions.
- Prefer straight trajectories for switches, sliders, drawers and axis-dependent controls.
- Avoid curved paths that obscure relationships or introduce unnecessary travel distance.

Use curved movement to communicate meaningful object transfers.

Examples:

- Product moving toward a shopping cart.
- File moving into a folder.
- Object returning to its original collection.

Preserve recognizable start and destination positions.

Use CSS motion paths, keyframes, or existing motion utilities when appropriate.

Use direct movement instead when precise spatial control, speed, or clear directional navigation matters.

Avoid long decorative flight paths and unnecessary motion across the viewport.

## Secondary action

- Consider a brief icon response, selection indicator or localized confirmation effect.
- Maintain a clear relationship between the primary action and its secondary feedback.
- Ensure supporting animation remains optional rather than necessary for comprehension.

Use small supporting effects to reinforce primary feedback.

Examples:

- Confirmation icon transitioning into a checkmark.
- Selection indicator briefly changing emphasis.
- A small visual pulse acknowledging an important milestone.

Secondary actions must:

- Reinforce the primary event.
- Remain visually subordinate.
- Avoid delaying the next interaction.
- Remain optional under reduced-motion settings.

Never combine multiple redundant feedback effects simply to make an interaction appear more sophisticated.

## Exaggeration and errors

- Amplify important feedback sufficiently to make it immediately perceptible.
- Use restrained shakes, pulses or changes in scale for meaningful state changes.
- Keep error animations brief and localized.
- Pair visual error feedback with clear, accessible explanations.

Increase the prominence of important feedback without introducing visual noise.

For form errors:

- Show an actionable error message.
- Make the affected field identifiable.
- Associate errors programmatically with their inputs.
- Preserve existing user input.
- Optionally use a brief, restrained visual emphasis.

Reserve stronger visual emphasis for significant events. Avoid exaggerated motion for routine validation, warnings, or frequent actions.

## Depth and perspective

- Maintain consistent perspective, elevation and visual layering.
- Use subtle perspective transforms for selected interactive visuals when appropriate.
- Avoid arbitrary 3D tilting of ordinary cards, navigation controls and data-heavy components.
- Keep interaction targets predictable and stable.
- Restrict pointer-dependent effects to suitable pointing devices.
- Provide an equivalent static experience for touch, keyboard and reduced-motion users.

Introduce depth only when it serves the interface or product identity.

Use:

- Consistent perspective.
- Convincing transform origins.
- Coherent surface elevation.
- Consistent lighting direction.
- Shadows that correspond to actual spatial relationships.

Three-dimensional effects fit spatial previews, product showcases, draggable objects, and occasional high-value interactive elements.

Keep typography readable and avoid perspective distortion on essential controls or information.

## Boundaries and rubber-banding

- Communicate interaction boundaries through controlled resistance where appropriate.
- Prefer native browser overscroll and touch behavior.
- For custom draggable components, apply increasing resistance as movement exceeds the permitted boundary.
- Return components smoothly to valid positions after release.
- Avoid replacing ordinary browser scrolling with custom physics.
- Use `overscroll-behavior` selectively to manage unwanted scroll chaining.
- Preserve browser navigation, touch gestures and keyboard accessibility.

## Peak and end moments

- Prioritize motion quality at consequential milestones and meaningful workflow endings.
- Provide clear confirmation when an operation genuinely succeeds.
- Preserve appropriate success, failure and pending distinctions.
- Make error recovery smooth and understandable.
- Avoid celebrating routine or incomplete operations.
- Never use polished completion animation to compensate for poor workflow usability.

## Appeal

High-quality interaction emerges from consistent small decisions.

Review:

- Alignment during movement.
- Hover, focus, and pressed states.
- Content stability.
- Icon morphing.
- Transform origins.
- Animation interruption.
- Clipping and layering.
- State restoration.
- Loading, success, and error feedback.

No individual flourish compensates for inconsistent behavior.

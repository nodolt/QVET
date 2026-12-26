# Animation Principles and Behavioral Interaction Engineering

## Core Objective

Design interfaces that feel deliberately engineered, physically coherent,
immediately responsive, predictable, and effortless to operate.

Motion must communicate meaning rather than decorate components.

Evaluate every interaction against four dimensions:

1. Physical credibility.
2. Cognitive clarity.
3. Interaction efficiency.
4. Accessibility.

Prefer interaction quality over animation quantity.

## 1. Squash and Stretch

Use subtle deformation to communicate pressure, elasticity, and impact.

- Apply slight compression to appropriate pressed controls.
- Preserve the perceived mass and proportions of moving objects.
- Use stronger deformation only for playful, infrequent interactions.
- Avoid distorting typography, financial data, form inputs, and dense content.
- If necessary, animate a decorative wrapper independently of its content.
- Keep the interactive hit area stable while its visual representation transforms.

Do not make every button behave like a rubber object.

## 2. Anticipation

Introduce small preparatory movements before significant spatial transitions.

Examples:
- A send icon briefly moves backward before departing.
- A draggable card slightly lifts before movement.
- A collapsible object prepares for expansion.

Anticipation should clarify the upcoming action, not introduce artificial delay.

Start processing the actual user request immediately.

Never delay routine navigation, typing, submitting, or selecting merely to
complete an anticipation animation.

## 3. Staging and Attention Management

Direct attention toward the element that matters most at that moment.

- Avoid simultaneous competing animations.
- Use contrast, layering, opacity, and motion selectively.
- Prioritize primary feedback over decorative effects.
- Preserve the visibility of important surrounding information.
- Do not animate unrelated components when another component changes state.

Every animation sequence should possess a clear focal point.

## 4. Pose-to-Pose Animation

Design meaningful animation states before implementing transitions.

Define:
- Initial state.
- Active or interaction state.
- Transitional state, when needed.
- Final state.
- Interrupted or cancelled state.

Use CSS transitions for simple state changes.
Use keyframes for choreographed sequences.
Use physics-based motion for interruptible spatial interactions when justified.

Do not build animations around arbitrary chains of setTimeout calls.

Treat animations as transitions between application states, not independent
events disconnected from application logic.

## 5. Follow-Through and Overlapping Action

Allow visually dependent pieces to settle slightly after the primary object.

Appropriate applications:
- Toast notifications.
- Floating panels.
- Expandable controls.
- Draggable objects.
- Confirmation graphics.

Keep secondary delays small, typically around 20-60ms when useful.

Do not delay readable content, keyboard focus, or interactive availability.
Nested animations should remain subordinate to the parent transition.

Avoid staggered entrances across entire interfaces.

## 6. Acceleration and Deceleration

Choose easing according to the physical and semantic purpose of movement.

- Entering elements generally decelerate into position.
- Departing elements generally accelerate away.
- Persistent objects moving between positions often benefit from
  acceleration followed by deceleration.
- Dragged elements must follow user input directly.
- Continuous indicators should use linear timing when constant speed
  accurately represents their behavior.

Do not apply the same ease-in-out curve to every interaction.

Use critically damped or moderately damped springs where interruptibility,
velocity continuity, or physical settling matters.

## 7. Spatial Motion and Curved Trajectories

Use curved movement to communicate meaningful object transfers.

Examples:
- Product moving toward a shopping cart.
- File moving into a folder.
- Object returning to its original collection.

Preserve recognizable start and destination positions.

Use CSS motion paths, keyframes, or existing motion utilities when appropriate.

Use direct movement instead when precise spatial control, speed, or clear
directional navigation matters.

Avoid long decorative flight paths and unnecessary motion across the viewport.

## 8. Secondary Action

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

Never combine multiple redundant feedback effects simply to make an
interaction appear more sophisticated.

## 9. Interaction Timing Hierarchy

Use starting timing ranges rather than rigid universal durations.

- Immediate interaction acknowledgment: next available paint.
- Pressed-state feedback: 60-120ms.
- Small hover and selection changes: 80-160ms.
- Tooltips and compact menus: 100-200ms.
- Popovers and small panels: 150-250ms.
- Dialogs and drawers: 180-300ms.
- Meaningful spatial transformations: 250-450ms when justified.

Larger movements might require longer durations for spatial comprehension.

Frequently repeated actions should use shorter durations.

Separate animation duration from network latency and processing time.

Never make users wait for an animation to finish before interacting again
unless the underlying operation genuinely requires it.

## 10. Exaggeration With Semantic Purpose

Increase the prominence of important feedback without introducing visual noise.

For form errors:
- Show an actionable error message.
- Make the affected field identifiable.
- Associate errors programmatically with their inputs.
- Preserve existing user input.
- Optionally use a brief, restrained visual emphasis.

Do not use shaking as the only error signal.

Reserve stronger visual emphasis for significant events.
Avoid exaggerated motion for routine validation, warnings, or frequent actions.

## 11. Physical Depth and 3D Perspective

Introduce depth only when it serves the interface or product identity.

Use:
- Consistent perspective.
- Convincing transform origins.
- Coherent surface elevation.
- Consistent lighting direction.
- Shadows that correspond to actual spatial relationships.

Three-dimensional effects fit spatial previews, product showcases, draggable
objects, and occasional high-value interactive elements.

Keep typography readable and avoid perspective distortion on essential
controls or information.

Do not place 3D tilt effects on every card.

## 12. Interaction Appeal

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

## 13. Fitts's Law

Reduce the physical effort required to reach important actions.

- Make frequently used controls sufficiently large.
- Position related actions near the content they affect.
- Avoid forcing excessive pointer travel.
- Preserve predictable control placement.
- Separate destructive actions from routine actions.
- Optimize mobile interfaces for practical thumb reach.

Do not confuse visual prominence with target accessibility.

## 14. Separate Visual Size From Hit Area

An icon's visible dimensions must not determine its entire interactive area.

For isolated touch controls, prefer a hit area of at least 44x44 CSS pixels.

WCAG 2.2 Level AA requires at least 24x24 CSS pixels or an applicable
exception. Treat this as a compliance floor, not the ideal target.

A 16px icon inside a 44px button often provides better visual balance than
enlarging the icon itself.

Requirements:
- Avoid overlapping hit areas.
- Preserve visible keyboard focus.
- Maintain correct accessible labels.
- Test adjacent interactive controls on mobile.
- Keep hit areas stable during animations.

Use actual button padding or wrapper dimensions instead of creating
invisible overlapping pointer traps.

## 15. Hick's Law and Decision Architecture

Reduce unnecessary decision complexity.

- Group related choices.
- Prioritize common actions.
- Provide sensible defaults.
- Expose advanced controls progressively.
- Offer search for large option collections.
- Distinguish primary, secondary, and destructive actions.

Do not arbitrarily remove necessary functionality to reduce option counts.

Experienced users often benefit from dense, searchable interfaces that
provide direct access to many actions.

Optimize decision time and task completion, not minimalism for its own sake.

## 16. Cognitive Chunking

Organize information into meaningful, recognizable groups.

Examples:
- Format long identification numbers into readable segments.
- Separate measurements from their units consistently.
- Group related settings by purpose.
- Structure complex forms into logical sections.
- Separate financial figures into meaningful groups.

Use approximately three to five meaningful chunks as a starting heuristic
for information users must actively remember.

Do not interpret this as a universal limit on navigation items, data rows,
products, or available actions.

Prefer recognition over recall.

Keep necessary context visible so users do not need to memorize information
between screens.

## 17. Response Latency and the Doherty Principle

The interface should acknowledge user input immediately.

Distinguish:
1. Input acknowledgment.
2. Visible processing.
3. Actual operation completion.

Apply optimistic updates only when the operation is safely reversible and
failure recovery is implemented.

Never report an irreversible payment, transaction, or submission as
successful before authoritative confirmation.

Performance targets:
- Immediate visual acknowledgment, preferably within 100ms.
- Field-measured INP of 200ms or less at the 75th percentile.
- No artificial animation delays before beginning application work.
- No unnecessary main-thread blocking.

Use loaders only when meaningful.
Never simulate progress or completion dishonestly.

## 18. Forgiving Human Input, Strict System Validation

Apply Postel-inspired input principles at the human-facing boundary.

Examples:
- Accept reasonable whitespace in appropriate fields.
- Accept common unambiguous date formats.
- Accept formatted and unformatted telephone numbers.
- Normalize appropriate identifier formats.
- Support pasting complete values into input fields.

Preserve meaningful characters and user-entered information.

Do not silently reinterpret ambiguous dates, monetary values, identifiers,
wallet addresses, passwords, or Unicode-sensitive content.

Show the normalized interpretation when misunderstanding has consequences.

Validate strictly at API, database, authentication, authorization, payment,
and other security-sensitive boundaries.

Forgiving UX must never weaken the system's security model.

## 19. Jakob's Law and Interaction Conventions

Respect interaction patterns users already understand.

Examples:
- Predictable navigation.
- Recognizable form controls.
- Familiar keyboard shortcuts.
- Standard dialog dismissal behavior.
- Conventional search behavior.
- Expected browser back and forward navigation.

Innovate in visual identity and meaningful product functionality.

Do not invent new behavioral conventions merely to appear original.

Depart from familiar patterns only when the alternative demonstrably
improves the task.

## 20. Frequency-Weighted Motion

Scale animation intensity inversely to interaction frequency.

High-frequency interactions:
- Command palette navigation.
- Typing.
- Table filtering.
- Checkbox selection.
- Repetitive toolbar operations.

Use minimal feedback and little or no positional animation.

Medium-frequency interactions:
- Opening menus.
- Switching views.
- Expanding details.

Use short, purposeful transitions.

Low-frequency interactions:
- Completing onboarding.
- Achieving milestones.
- Creating important objects.

Permit richer animation when it communicates meaningful outcomes.

Never confuse an infrequent interaction with permission to introduce
unnecessary delays.

## 21. Advanced: Visual, Logical, and Interactive Geometry

Treat these as three independent layers:

Visual geometry:
What the user sees.

Interactive geometry:
Where pointer and touch input register.

Logical geometry:
The layout position, application state, and accessibility representation.

Animate visual geometry without unintentionally changing logical geometry
or making controls harder to target.

Examples:
- Compress a button visually while preserving its hit area.
- Animate a card's child wrapper without shifting surrounding layout.
- Maintain a stable focus indicator when an icon rotates.

## 22. Advanced: Animation Interruptibility

Every routine transition must respond correctly to a new user action
before its previous animation completes.

Test:
- Rapid opening and closing.
- Repeated clicking.
- Reversing selections.
- Navigating away mid-transition.
- Changing application state during animation.

Continue from the current visual state where technically appropriate.

Cancel obsolete animations and prevent stale callbacks from overwriting
newer application states.

Never make application correctness depend on animationend firing.

## 23. Advanced: Motion Accessibility

Respect prefers-reduced-motion.

Replace unnecessary spatial movement, scaling, parallax, overshoot, and
rotation with immediate state changes or restrained opacity transitions.

Preserve:
- Status feedback.
- Keyboard navigation.
- Focus management.
- Reading order.
- All application functionality.

Avoid blanket rules that remove every animation if this also breaks
essential interaction behavior.

Motion must never be the sole means of communicating information.

## 24. Advanced: Animation Budget

Each animation must justify its existence by fulfilling at least one purpose:

- Confirming an action.
- Explaining a state change.
- Preserving spatial orientation.
- Directing attention.
- Communicating meaningful progress.
- Reinforcing a significant product moment.

Remove animations that provide none of these benefits.

A website with fewer carefully designed transitions is often superior to
one in which every component animates.

## 25. Implementation and Verification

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

## Rejection Criteria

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

The objective is to create software that feels responsive, coherent,
predictable, and exceptionally refined.

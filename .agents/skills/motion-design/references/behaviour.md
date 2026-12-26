# Targets, input and state

What must stay true for the person using it while things move. Part of the [motion-design skill](../SKILL.md).

## Reach

- Reduce the distance between frequent actions and their relevant interaction context.
- Increase effective hit areas for important controls.
- Prefer touch targets around 44–48 CSS pixels where space and context allow.
- Provide adequate spacing between neighboring targets.
- Preserve keyboard accessibility and visible focus states.

Reduce the physical effort required to reach important actions.

- Make frequently used controls sufficiently large.
- Position related actions near the content they affect.
- Preserve predictable control placement.
- Separate destructive actions from routine actions.
- Optimize mobile interfaces for practical thumb reach.

Do not confuse visual prominence with target accessibility.

## Visual size and hit area

An icon's visible dimensions must not determine its entire interactive area.

For isolated touch controls, prefer a hit area of at least 44x44 CSS pixels.

WCAG 2.2 Level AA requires at least 24x24 CSS pixels or an applicable exception. Treat this as a compliance floor, not the ideal target.

A 16px icon inside a 44px button often provides better visual balance than enlarging the icon itself.

Requirements:

- Avoid overlapping hit areas.
- Maintain correct accessible labels.
- Test adjacent interactive controls on mobile.
- Keep hit areas stable during animations.

Use actual button padding or wrapper dimensions instead of creating invisible overlapping pointer traps.

## Visual, interactive and logical geometry

Treat these as three independent layers:

Visual geometry: What the user sees.

Interactive geometry: Where pointer and touch input register.

Logical geometry: The layout position, application state, and accessibility representation.

Animate visual geometry without unintentionally changing logical geometry or making controls harder to target.

Examples:

- Compress a button visually while preserving its hit area.
- Animate a card's child wrapper without shifting surrounding layout.
- Maintain a stable focus indicator when an icon rotates.

## Choices

- Organize choices into meaningful categories.
- Prioritize relevant and frequently used options.
- Use search, filtering and progressive disclosure for large option sets.
- Preserve access to important alternatives.
- Do not remove necessary functionality merely to achieve visual simplicity or reduce option counts.
- Avoid enforcing arbitrary limits on the number of choices.

Reduce unnecessary decision complexity.

- Provide sensible defaults.
- Distinguish primary, secondary, and destructive actions.

Experienced users often benefit from dense, searchable interfaces that provide direct access to many actions.

Optimize decision time and task completion, not minimalism for its own sake.

## Chunking

Organize information into meaningful, recognizable groups.

Examples:

- Format long identification numbers into readable segments.
- Separate measurements from their units consistently.
- Group related settings by purpose.
- Structure complex forms into logical sections.
- Separate financial figures into meaningful groups.

Use approximately three to five meaningful chunks as a starting heuristic for information users must actively remember.

Do not interpret this as a universal limit on navigation items, data rows, products, or available actions.

Prefer recognition over recall.

Keep necessary context visible so users do not need to memorize information between screens.

## Forgiving input, strict validation

Apply Postel-inspired input principles at the human-facing boundary.

Examples:

- Accept reasonable whitespace in appropriate fields.
- Accept common unambiguous date formats.
- Accept formatted and unformatted telephone numbers.
- Normalize appropriate identifier formats.
- Support pasting complete values into input fields.

Preserve meaningful characters and user-entered information.

Do not silently reinterpret ambiguous dates, monetary values, identifiers, wallet addresses, passwords, or Unicode-sensitive content.

Show the normalized interpretation when misunderstanding has consequences.

Validate strictly at API, database, authentication, authorization, payment, and other security-sensitive boundaries.

Forgiving UX must never weaken the system's security model.

## Familiar conventions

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

Depart from familiar patterns only when the alternative demonstrably improves the task.

## Interruption and reversal

- Allow users to reverse, redirect or cancel animations immediately.
- Retarget ongoing animations from their current visual state.
- Preserve velocity continuity where supported and appropriate.
- Never queue obsolete animations behind newer user input.
- Use CSS transitions for simple reversible state changes.
- Use Web Animations API or existing motion libraries for more complex playback control.

Every routine transition must respond correctly to a new user action before its previous animation completes.

Test:

- Rapid opening and closing.
- Repeated clicking.
- Reversing selections.
- Navigating away mid-transition.
- Changing application state during animation.

Cancel obsolete animations and prevent stale callbacks from overwriting newer application states.

## Semantic and visual state

- Treat application state as the authoritative source of truth.
- Treat animation as a visual representation of state transitions.
- Update semantic state at the appropriate interaction or operation boundary.
- Never use animation completion as the sole trigger for business logic, and never make application correctness depend on `animationend` firing.
- Allow elements to finish visual exit transitions without remaining incorrectly interactive or focusable.
- Coordinate focus management, accessibility state and component mounting.
- Prevent rapid interactions from leaving components visually or logically inconsistent.

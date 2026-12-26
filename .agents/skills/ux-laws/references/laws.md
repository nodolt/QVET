# Decision and effort laws

How much people must decide, reach, remember and wait. Part of the [ux-laws skill](../SKILL.md).

## Goal

Design websites and applications around human perception, memory, decision-making, motor behavior, and realistic task completion.

Optimize for actual user outcomes, not superficial simplicity.

Design interfaces around human perception, memory, attention, decision-making and task behavior. Treat psychological principles as contextual heuristics rather than universal requirements.

## Aesthetic-usability effect

- Treat aesthetic quality as a contributor to perceived usability, not a substitute for functional usability.
- Test task completion independently of visual attractiveness.

Maintain high visual quality through coherent typography, spacing, alignment, proportions, contrast, color, composition, component styling and interaction behavior.

A visually refined interface improves perceived quality and confidence.

Verify:

- Task completion.
- Time on task.
- Error frequency.
- Navigation clarity.
- Accessibility.
- Recovery from failure.

Never use visual polish to conceal broken functionality or poor workflows.

## Hick's law

Reduce unnecessary decision complexity.

- Organize options into meaningful categories.
- Prioritize common actions.
- Provide appropriate defaults.
- Offer search for large collections.
- Differentiate important and secondary decisions.
- Avoid presenting redundant choices.

Do not remove legitimate options merely to achieve minimalism.

For experienced users, a complete searchable command list often provides greater efficiency than multiple layers of hidden menus.

Optimize total decision and interaction cost.

## Fitts's law

Make important interactive targets easy to acquire.

Consider:

- Target dimensions.
- Distance from the user's current focus.
- Adjacent controls.
- Pointer and touch precision.
- Thumb accessibility on mobile.
- Repeated interaction frequency.

Prefer at least 44x44 CSS pixels for isolated touch targets where practical.

Maintain stable interactive geometry during animations.

Separate destructive actions from frequent routine actions.

Do not increase every visual element's size merely to increase its interactive target.

## Jakob's law

Respect familiar interaction conventions and existing mental models.

Maintain recognizable:

- Navigation patterns.
- Search behavior.
- Form conventions.
- Keyboard shortcuts.
- Browser history behavior.
- Dialog interactions.
- Selection controls.
- Error messages.

Express originality through product identity, composition, functionality, and meaningful interaction improvements.

Do not invent unfamiliar behavior without a concrete user benefit.

## Miller's law and cognitive load

- Reduce mental effort that does not contribute to completing the user's task.
- Prefer direct chart labels over distant legends when readability permits.
- Place related values, explanations and controls together.
- Avoid unnecessary terminology, competing accent colors and redundant status indicators.
- Preserve task context when users navigate between related views.
- Adjust information density according to task complexity and user expertise.
- Preserve high-density analytical interfaces when density supports efficient comparison.

Avoid forcing users to memorize unnecessary information.

Group related information into recognizable chunks.

Use three to five meaningful chunks as a conservative starting heuristic for information that users must actively retain.

Do not treat seven items as a universal interface limit.

Do not arbitrarily restrict navigation, tables, menus, or feature counts.

Keep previously entered information, relevant context, and important instructions visible when needed.

## Doherty threshold and response

Acknowledge user actions immediately.

Separate:

- Input acknowledgment.
- Operation processing.
- Actual operation completion.

Target immediate feedback, preferably within 100ms, and an INP of 200ms or less at the 75th percentile.

Use optimistic updates only for suitable reversible operations with reliable failure recovery.

Do not introduce fake waiting periods or delay functionality to complete decorative animation.

Maintain responsiveness during background processing.

## Tesler's law

- Automate repetitive formatting, calculations, selections and data transformations.
- Infer low-risk defaults from existing context.
- Preserve manual control when automatic decisions have meaningful consequences.
- Never hide necessary information or introduce undocumented behavior to achieve superficial simplicity.

Move complexity from the user into the software where appropriate, above all avoidable complexity.

Examples:

- Automatically calculate totals.
- Normalize unambiguous input formatting.
- Remember relevant preferences.
- Prepopulate known information.
- Detect missing requirements.
- Suggest sensible configurations.
- Handle recoverable technical failures.

Do not expose internal implementation complexity without a user need.

Expose assumptions when automated decisions have important consequences.

Do not silently remove necessary decisions concerning money, privacy, permissions, consent, security, or legal commitments.

## Postel's law

Accept reasonable, unambiguous variations in human input.

Examples:

- Appropriate surrounding whitespace.
- Formatted telephone numbers.
- Common date representations.
- Permitted capitalization variations.
- Pasted values.

Normalize accepted input into consistent internal representations.

Do not silently reinterpret ambiguous or security-sensitive information.

Keep API contracts, database constraints, authorization, authentication, and security validation strict.

Forgiving user experience must not introduce permissive security behavior.

## Occam's razor

- Remove redundant labels, explanations, decorative sections and unnecessary interaction steps.
- Consolidate duplicate functionality.
- Reuse existing design-system components instead of creating cosmetic variations without purpose.
- Reject additional dependencies, animations and abstractions that provide no meaningful benefit.
- Preserve information necessary for correct decisions.

Prefer the simplest implementation and interface that fully supports the actual user objective and product requirements.

Before introducing a component, workflow, dependency, or visual effect, ask whether a simpler existing mechanism provides equivalent value.

Do not confuse simplicity with reduced functionality.

A simple-looking interface that requires additional navigation, memorization, or manual work is not necessarily simpler.

Evaluate total user effort rather than visible element count.

## Pareto principle

- Prioritize workflows according to actual user value, frequency and error cost.
- Provide direct access to high-frequency actions.
- Reduce the interaction cost of repeated operations.
- Move genuinely infrequent functionality into appropriate secondary locations.
- Use product analytics and usability testing to validate prioritization.
- Do not assume an exact 80/20 distribution without supporting evidence.
- Preserve infrequent but essential safety, accessibility and recovery controls.

## Parkinson's law and task compression

- Reduce avoidable effort and elapsed time within repetitive workflows.
- Eliminate repeated data entry and unnecessary intermediary screens.
- Use appropriate browser autocomplete attributes, input modes and autofill support.
- Permit copy and paste in verification and authentication fields.
- For numeric one-time codes, prefer a logical text input with `inputmode="numeric"` and `autocomplete="one-time-code"`.
- Provide manual fallback when automatic assistance is unavailable.
- Consider keyboard shortcuts, batch actions and reusable presets for frequent operations.
- Preserve deliberation time for consequential decisions.
- Never introduce artificial countdowns or deadlines to force faster completion.

## Paradox of the active user

- Assume users prefer performing their task over reading introductory instructions.
- Favor contextual onboarding and learning through interaction.
- Use actionable empty states that lead directly to the first meaningful task.
- Introduce feature guidance when users enter the relevant context.
- Make tutorials dismissible, optional and available again later.
- Avoid mandatory product tours before users experience product value.
- Retain explicit guidance when safety, security or complex prerequisites require it.

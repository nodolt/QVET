# Decision rules

Conflicts, gulfs, total cost, ethics and verification. Part of the [ux-laws skill](../SKILL.md).

## When laws conflict

Do not apply UX principles independently.

Example conflict:

- Hick's Law favors fewer visible choices.
- Recognition over recall favors visible choices.

Resolution: Expose frequently used choices and provide searchable or progressively disclosed access to less frequent options.

Example conflict:

- Proximity favors grouping related items through spacing.
- Common region favors enclosing related items.

Resolution: Use spacing when sufficient. Add boundaries when the relationship remains ambiguous.

Example conflict:

- Fitts's Law favors larger targets.
- High information density favors compact components.

Resolution: Separate visual size from interactive geometry while preventing overlapping hit areas.

Example conflict:

- Tesler's Law favors automation.
- User control favors explicit decisions.

Resolution: Automate deterministic work. Preserve user decisions when consequences are significant or preferences remain uncertain.

Resolve conflicts according to actual task requirements and user behavior.

## Information scent

Every navigation label and actionable element should communicate what a user expects to find or accomplish after interacting with it.

Avoid vague navigation terms when specific labels provide clarity.

A destination should fulfill the promise implied by its link or button.

Examples:

"Billing history" clearly identifies a destination.

"Manage" requires additional context.

"Go further" communicates insufficient functional meaning.

Maintain consistent terminology between navigation labels, destination headings, and surrounding instructions.

## Gulf of execution

Minimize the gap between what the user wants to accomplish and the actions the interface offers.

Ask:

- Does the user know which action to perform?
- Is that action visible or easily retrievable?
- Does its label communicate the intended outcome?
- Are prerequisites understandable?
- Is the number of required interactions justified?

Do not require users to understand internal software architecture before performing ordinary tasks.

## Gulf of evaluation

Minimize the gap between the application state and the user's understanding of that state.

Ask:

- Does the user know what happened?
- Is the current status visible?
- Does the result match the expected consequence?
- Is failure understandable?
- Is recovery available?
- Does the user understand what happens next?

Do not force users to infer successful completion from the absence of an error message.

## Cognitive debt

Every inconsistent pattern creates a learning cost.

Avoid:

- Multiple labels for the same action.
- Different behavior for visually identical controls.
- Inconsistent button placement.
- Unpredictable navigation.
- Unexplained state changes.
- Abandoned partially implemented interaction patterns.

Before creating a new pattern, inspect existing components and established product behavior.

Consistency reduces repeated learning effort.

## Total interaction cost

Treat user effort as a combination of:

- Decision effort.
- Visual search effort.
- Pointer or touch movement.
- Required interactions.
- Memory burden.
- Waiting time.
- Error recovery.
- Relearning.

Do not optimize one dimension while substantially worsening others.

For example:

Moving five useful controls behind an overflow menu reduces visual density but introduces extra interaction and discovery costs.

Choose the solution that reduces overall task effort.

## User agency and ethics

Use behavioral principles to support user objectives.

Never use them to:

- Obscure cancellation.
- Fabricate scarcity.
- Manipulate consent.
- Conceal costs.
- Create dishonest progress.
- Trap users in workflows.
- Pressure users into unnecessary commitments.

Make acceptance and refusal understandable.

Design for informed decisions and long-term trust.

## Verification

- Evaluate these principles against real user goals and the existing product context.
- Validate decisions through task completion rates, error rates, completion time, successful task resumption and usability testing.
- Do not optimize engagement at the expense of user autonomy.
- Do not apply consumer-app conventions indiscriminately to professional dashboards and specialized applications.
- Reject any psychological technique that reduces accessibility, obscures necessary information or increases user effort.

Before completing a significant frontend change:

1. Identify the intended user task.
2. Identify the likely decision and memory requirements.
3. Inspect the user's complete interaction path.
4. Evaluate visual grouping and hierarchy.
5. Evaluate target acquisition.
6. Check response latency and state feedback.
7. Test mistakes and recovery.
8. Verify predictable navigation.
9. Test mobile, keyboard, and touch behavior.
10. Compare the total effort against the existing implementation.

Reject changes that improve visual polish while reducing task efficiency, accessibility, predictability, or user control.

Use observed behavior and measurable task outcomes to validate heuristic-driven design decisions.

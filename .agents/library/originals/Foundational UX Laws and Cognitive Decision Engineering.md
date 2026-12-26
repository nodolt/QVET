# Foundational UX Laws and Cognitive Decision Engineering

## Core Objective

Design websites and applications around human perception, memory,
decision-making, motor behavior, and realistic task completion.

Treat UX laws as contextual design heuristics rather than universal,
inflexible instructions.

Optimize for actual user outcomes, not superficial simplicity.

## 1. Aesthetic-Usability Effect

Maintain high visual quality through coherent typography, spacing,
proportions, color, composition, and interaction behavior.

A visually refined interface improves perceived quality and confidence.

Do not confuse perceived usability with actual usability.

Verify:
- Task completion.
- Time on task.
- Error frequency.
- Navigation clarity.
- Accessibility.
- Recovery from failure.

Never use visual polish to conceal broken functionality or poor workflows.

## 2. Hick's Law

Reduce unnecessary decision complexity.

- Organize options into meaningful categories.
- Prioritize common actions.
- Provide appropriate defaults.
- Offer search for large collections.
- Differentiate important and secondary decisions.
- Avoid presenting redundant choices.

Do not remove legitimate options merely to achieve minimalism.

For experienced users, a complete searchable command list often provides
greater efficiency than multiple layers of hidden menus.

Optimize total decision and interaction cost.

## 3. Fitts's Law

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

Do not increase every visual element's size merely to increase its
interactive target.

## 4. Jakob's Law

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

Express originality through product identity, composition, functionality,
and meaningful interaction improvements.

Do not invent unfamiliar behavior without a concrete user benefit.

## 5. Miller's Law and Working Memory

Avoid forcing users to memorize unnecessary information.

Group related information into recognizable chunks.

Use three to five meaningful chunks as a conservative starting heuristic
for information that users must actively retain.

Do not treat seven items as a universal interface limit.

Do not arbitrarily restrict navigation, tables, menus, or feature counts.

Keep previously entered information, relevant context, and important
instructions visible when needed.

## 6. Doherty Threshold and Responsiveness

Acknowledge user actions immediately.

Separate:
- Input acknowledgment.
- Operation processing.
- Actual operation completion.

Target immediate feedback, preferably within 100ms, and an INP of
200ms or less at the 75th percentile.

Use optimistic updates only for suitable reversible operations with
reliable failure recovery.

Do not introduce fake waiting periods or delay functionality to complete
decorative animation.

Maintain responsiveness during background processing.

## 7. Law of Proximity

Place related elements closer together than unrelated elements.

Establish a clear spacing hierarchy.

Illustrative starting relationships:

Icon and associated label: 6-8px.
Label and associated content: 8-12px.
Related component groups: 16-24px.
Independent groups: 32px or more.

Adapt these values to the established spacing system and content density.

Relationships matter more than particular numerical values.

Avoid using identical spacing between all elements.

## 8. Law of Similarity

Use shared visual characteristics to communicate shared purpose.

Elements performing equivalent functions should maintain consistent:
- Shape.
- Color treatment.
- Typography.
- Iconography.
- Interaction feedback.

Differentiate elements with different behavior.

Do not make decorative labels look like actionable buttons.

Do not make destructive and routine actions visually interchangeable.

Visual similarity establishes behavioral expectations.

## 9. Common Region

Use visual boundaries to communicate meaningful grouping.

Appropriate examples:
- Related form fields.
- Independent projects.
- Data summaries.
- Selectable options.
- Functional tool groups.

Prefer spacing when it establishes the relationship sufficiently.

Add borders, surfaces, or containers when grouping remains ambiguous.

Avoid placing unrelated information inside the same container.

Avoid excessive container nesting.

## 10. Visual Hierarchy

Assign information priority before designing the layout.

Identify:
- Primary user objective.
- Most important information.
- Supporting information.
- Optional details.
- Available next actions.

Communicate importance through:
- Position.
- Scale.
- Contrast.
- Weight.
- Spacing.
- Composition.
- Controlled color emphasis.

Do not make every component equally prominent.

Maintain a coherent hierarchy across viewport sizes.

## 11. Progressive Disclosure

Expose common and essential functionality immediately.

Reveal secondary complexity when users need it.

Use:
- Expandable sections.
- Advanced settings.
- Contextual controls.
- Details panels.
- Optional configuration.
- Searchable commands.

Keep the disclosure trigger recognizable and accurately labeled.

Never hide safety information, important consequences, necessary prices,
permissions, or contractual conditions under unnecessary disclosures.

Do not force experienced users through additional interactions for
frequently repeated operations.

## 12. Recognition Rather Than Recall

Make information and actions identifiable without requiring memorization.

Use:
- Clear labels.
- Recognizable icons with text where necessary.
- Recent items.
- Relevant previews.
- Search suggestions.
- Breadcrumbs.
- Saved selections.
- Contextual instructions.

Preserve important information across multi-step workflows.

Avoid interfaces that rely on undocumented gestures or remembered
keyboard shortcuts.

Offer accelerators for experienced users without removing visible
interaction methods for new users.

## 13. Von Restorff Effect

Use selective visual distinction to emphasize information that genuinely
requires attention.

Distinguish important elements through:
- Color.
- Size.
- Shape.
- Position.
- Typography.
- Temporary emphasis.

Restrict strong emphasis to a small number of relevant elements within
each decision context.

If everything receives exceptional treatment, nothing feels exceptional.

Do not apply this principle to deceptive urgency, fabricated popularity,
or manipulative purchasing pressure.

## 14. Peak-End Rule

Give particular attention to meaningful moments and the final state
of a user journey.

Potential important moments:
- First successful use.
- Completing onboarding.
- Receiving a desired result.
- Completing a purchase.
- Recovering from an error.
- Exporting completed work.

Ensure the final state communicates:
- What happened.
- Whether it succeeded.
- What changed.
- What remains pending.
- What the user should do next.

A polished ending must not compensate for a frustrating core workflow.

Optimize the complete journey.

## 15. Goal-Gradient Effect

Make genuine progress toward a meaningful objective visible.

Use:
- Completed milestones.
- Remaining tasks.
- Accurate progress indicators.
- Clearly identified current steps.
- Resume functionality.
- Relevant confirmation of completed work.

Do not fabricate completion percentages or artificially inflate progress.

Avoid progress indicators when the total amount of work is unknown.

Do not pressure users to complete optional or unnecessary tasks.

## 16. Serial Position Effect

Consider how ordering affects attention and memory.

Place important information near the beginning of relevant sequences.

Use the ending of a meaningful workflow to reinforce the result or
next action.

Do not mechanically reorder menus to place every important item first
or last.

For navigation and data collections, semantic grouping, alphabetical
ordering, frequency of use, and predictable placement often matter more.

Provide stable ordering unless a user explicitly requests sorting
or changes the relevant context.

## 17. Tesler's Law

Move necessary complexity from the user into the system where appropriate.

Examples:
- Automatically calculate totals.
- Normalize unambiguous input formatting.
- Remember relevant preferences.
- Prepopulate known information.
- Detect missing requirements.
- Suggest sensible configurations.
- Handle recoverable technical failures.

Do not expose internal implementation complexity without a user need.

Preserve meaningful user control.

Expose assumptions when automated decisions have important consequences.

Do not silently remove necessary decisions concerning money, privacy,
permissions, consent, security, or legal commitments.

## 18. Postel's Law at the Human-Facing Boundary

Accept reasonable, unambiguous variations in human input.

Examples:
- Appropriate surrounding whitespace.
- Formatted telephone numbers.
- Common date representations.
- Permitted capitalization variations.
- Pasted values.

Normalize accepted input into consistent internal representations.

Do not silently reinterpret ambiguous or security-sensitive information.

Keep API contracts, database constraints, authorization, authentication,
and security validation strict.

Forgiving user experience must not introduce permissive security behavior.

## 19. Occam's Razor

Prefer the simplest implementation and interface that fully supports
the actual user objective.

Before introducing a component, workflow, dependency, or visual effect,
ask whether a simpler existing mechanism provides equivalent value.

Do not confuse simplicity with reduced functionality.

A simple-looking interface that requires additional navigation,
memorization, or manual work is not necessarily simpler.

Evaluate total user effort rather than visible element count.

## 20. Complete Feedback Loops

Every meaningful action should have an understandable feedback loop.

Define:

1. User intention.
2. Available action.
3. Expected consequence.
4. Immediate acknowledgment.
5. Processing state, if needed.
6. Actual result.
7. Recovery or next available action.

Examples:

Saving:
Save -> saving -> saved or failed -> retry if appropriate.

Uploading:
Selected -> uploading -> processing -> completed or failed.

Submitting an application:
Review -> submit -> processing -> received -> next required step.

Never leave significant actions without feedback.

Do not report completion before authoritative confirmation is available.

Preserve meaningful status information until the user has enough
context to understand the result.

# Advanced UX Decision Rules

## 21. Resolve Conflicting UX Laws

Do not apply UX principles independently.

Example conflict:

Hick's Law favors fewer visible choices.
Recognition over recall favors visible choices.

Resolution:
Expose frequently used choices and provide searchable or progressively
disclosed access to less frequent options.

Example conflict:

Proximity favors grouping related items through spacing.
Common region favors enclosing related items.

Resolution:
Use spacing when sufficient. Add boundaries when the relationship
remains ambiguous.

Example conflict:

Fitts's Law favors larger targets.
High information density favors compact components.

Resolution:
Separate visual size from interactive geometry while preventing
overlapping hit areas.

Example conflict:

Tesler's Law favors automation.
User control favors explicit decisions.

Resolution:
Automate deterministic work. Preserve user decisions when consequences
are significant or preferences remain uncertain.

Resolve conflicts according to actual task requirements and user behavior.

## 22. Information Scent

Every navigation label and actionable element should communicate
what a user expects to find or accomplish after interacting with it.

Avoid vague navigation terms when specific labels provide clarity.

A destination should fulfill the promise implied by its link or button.

Examples:

"Billing history" clearly identifies a destination.

"Manage" requires additional context.

"Go further" communicates insufficient functional meaning.

Maintain consistent terminology between navigation labels,
destination headings, and surrounding instructions.

## 23. Gulf of Execution

Minimize the gap between what the user wants to accomplish and the
actions the interface offers.

Ask:

- Does the user know which action to perform?
- Is that action visible or easily retrievable?
- Does its label communicate the intended outcome?
- Are prerequisites understandable?
- Is the number of required interactions justified?

Do not require users to understand internal software architecture
before performing ordinary tasks.

## 24. Gulf of Evaluation

Minimize the gap between the application state and the user's
understanding of that state.

Ask:

- Does the user know what happened?
- Is the current status visible?
- Does the result match the expected consequence?
- Is failure understandable?
- Is recovery available?
- Does the user understand what happens next?

Do not force users to infer successful completion from the absence
of an error message.

## 25. Cognitive Debt Prevention

Every inconsistent pattern creates a learning cost.

Avoid:
- Multiple labels for the same action.
- Different behavior for visually identical controls.
- Inconsistent button placement.
- Unpredictable navigation.
- Unexplained state changes.
- Abandoned partially implemented interaction patterns.

Before creating a new pattern, inspect existing components and
established product behavior.

Consistency reduces repeated learning effort.

## 26. Total Interaction Cost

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

Moving five useful controls behind an overflow menu reduces
visual density but introduces extra interaction and discovery costs.

Choose the solution that reduces overall task effort.

## 27. User Agency and Ethical Behavioral Design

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

## 28. UX Verification Protocol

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

Reject changes that improve visual polish while reducing task efficiency,
accessibility, predictability, or user control.

Use observed behavior and measurable task outcomes to validate
heuristic-driven design decisions.


# Cognitive Psychology and Visual Perception Engineering

Design interfaces around human perception, memory, attention, decision-making and task behavior. Treat psychological principles as contextual heuristics rather than universal requirements.

## 1. Aesthetic-Usability Effect

- Maintain visual coherence across typography, spacing, alignment, contrast and component styling.
- Treat aesthetic quality as a contributor to perceived usability, not a substitute for functional usability.
- Test task completion independently of visual attractiveness.
- Never conceal functional weaknesses through decorative design.

## 2. Law of Proximity

- Place related elements closer together than unrelated elements.
- Establish distinct spacing relationships within components, between components and between sections.
- Keep field labels, descriptions, errors and associated inputs visually connected.
- Use spacing to communicate hierarchy before introducing borders or containers.
- Avoid uniform spacing across conceptually different groups.

## 3. Von Restorff Effect

- Make the most important action or information visually distinctive within its immediate context.
- Establish an emphasis budget. Avoid multiple elements competing for primary attention.
- Use contrast, size, weight, position and surrounding whitespace strategically.
- Reserve high-saturation accents for meaningful emphasis.
- Never rely exclusively on color or animation to communicate importance.
- Avoid repetitive badges, highlighted cards and competing primary buttons.
- Do not make important information resemble advertising.

## 4. Zeigarnik and Ovsiankina Effects

- Support resumption of incomplete user tasks rather than exploiting psychological tension.
- Preserve drafts, partially completed forms and unfinished workflows.
- Show meaningful remaining requirements and clearly distinguish completed tasks.
- Provide a direct "Resume" action that restores the appropriate workflow context.
- Allow users to dismiss optional completion reminders.
- Never manufacture incomplete tasks to increase engagement.
- Do not assume that unfinished tasks have a universal memory advantage.

## 5. Tesler's Law

- Transfer avoidable complexity from the user to the software.
- Automate repetitive formatting, calculations, selections and data transformations.
- Infer low-risk defaults from existing context.
- Preserve manual control when automatic decisions have meaningful consequences.
- Never hide necessary information or introduce undocumented behavior to achieve superficial simplicity.

## 6. Law of Prägnanz

- Organize complex interfaces into visually coherent, recognizable structures.
- Prefer consistent alignment, clear geometry and understandable component silhouettes.
- Reduce competing decorative shapes, unnecessary borders and ambiguous visual relationships.
- Simplify icons until their meaning remains clear at the intended display size.
- Avoid unusual layouts that force users to reconstruct the information hierarchy mentally.
- Simplify presentation without removing necessary information.

## 7. Serial Position Effect

- Consider placing high-priority information near the beginning or ending of logical sequences.
- Give frequently used navigation destinations stable and predictable positions.
- Place meaningful conclusions and next actions at natural workflow endpoints.
- Preserve logical, alphabetical or chronological ordering when that structure is more useful.
- Do not artificially reorder navigation solely to promote commercially beneficial actions.

## 8. Progressive Disclosure

- Present essential information and frequently used functionality first.
- Reveal advanced or specialized options in response to relevant user intent.
- Use expandable settings, contextual panels, details sections and secondary menus.
- Indicate clearly that additional functionality exists.
- Preserve direct access for experienced users.
- Avoid hiding critical information, required fields or frequently used controls.
- Ensure expanded content remains keyboard-accessible and semantically structured.

## 9. Law of Common Region

- Use shared containers when multiple elements belong to one conceptual or functional unit.
- Apply restrained backgrounds or boundaries to clarify meaningful groupings.
- Prefer whitespace and alignment when explicit containment is unnecessary.
- Avoid artificial card grids, repetitive card nesting and excessive borders.
- Ensure visual containment reflects actual information architecture.

## 10. Goal-Gradient Effect

- Show honest progress toward meaningful user-defined goals.
- Communicate completed and remaining requirements clearly.
- Preserve progress across sessions where appropriate.
- Break complex workflows into understandable milestones.
- Never use fabricated progress, arbitrary completion scores or manipulative streak mechanics.
- Omit progress indicators when the task does not benefit from them.

## 11. Law of Similarity

- Give functionally equivalent components consistent visual characteristics.
- Maintain shared typography, sizing, geometry, icon conventions and interaction states.
- Distinguish different semantic roles intentionally.
- Use design tokens and reusable component variants to enforce consistency.
- Do not visually equalize primary, secondary and destructive actions when their importance differs.
- Combine color with labels, symbols or other meaningful indicators.

## 12. Recognition Over Recall

- Keep relevant context and available actions visible or easily retrievable.
- Show recognizable names, previews and previously selected values.
- Provide autocomplete, search suggestions and recent items when useful.
- Avoid forcing users to remember identifiers, settings or information from previous screens.
- Preserve labels after form fields contain values.
- Use familiar terminology instead of internal technical language.

## 13. Pareto Principle

- Prioritize workflows according to actual user value, frequency and error cost.
- Provide direct access to high-frequency actions.
- Reduce the interaction cost of repeated operations.
- Move genuinely infrequent functionality into appropriate secondary locations.
- Use product analytics and usability testing to validate prioritization.
- Do not assume an exact 80/20 distribution without supporting evidence.
- Preserve infrequent but essential safety, accessibility and recovery controls.

## 14. Occam's Razor

- Prefer the simplest implementation that fully satisfies user and product requirements.
- Remove redundant labels, explanations, decorative sections and unnecessary interaction steps.
- Consolidate duplicate functionality.
- Reuse existing design-system components instead of creating cosmetic variations without purpose.
- Reject additional dependencies, animations and abstractions that provide no meaningful benefit.
- Distinguish simplicity from oversimplification.
- Preserve information necessary for correct decisions.

## 15. Task Compression: Parkinson's Law

- Reduce avoidable effort and elapsed time within repetitive workflows.
- Eliminate repeated data entry and unnecessary intermediary screens.
- Use appropriate browser autocomplete attributes, input modes and autofill support.
- Permit copy and paste in verification and authentication fields.
- For numeric one-time codes, prefer a logical text input with `inputmode="numeric"` and `autocomplete="one-time-code"`.
- Provide manual fallback when automatic assistance is unavailable.
- Consider keyboard shortcuts, batch actions and reusable presets for frequent operations.
- Preserve deliberation time for consequential decisions.
- Never introduce artificial countdowns or deadlines to force faster completion.

## 16. Uniform Connectedness

- Use visual connectors when elements share a meaningful sequence, dependency or relationship.
- Apply connecting lines selectively to timelines, steppers, workflows and hierarchical diagrams.
- Clearly distinguish directional relationships from undirected associations.
- Ensure connection lines accurately represent the underlying data or state.
- Provide semantic structure and accessible text equivalents.
- Avoid decorative connections that imply nonexistent relationships.

## 17. Paradox of the Active User

- Assume users prefer performing their task over reading introductory instructions.
- Favor contextual onboarding and learning through interaction.
- Use actionable empty states that lead directly to the first meaningful task.
- Introduce feature guidance when users enter the relevant context.
- Make tutorials dismissible, optional and available again later.
- Avoid mandatory product tours before users experience product value.
- Retain explicit guidance when safety, security or complex prerequisites require it.

## 18. Cognitive Load Management

- Reduce mental effort that does not contribute to completing the user's task.
- Structure information into meaningful chunks.
- Prefer direct chart labels over distant legends when readability permits.
- Place related values, explanations and controls together.
- Avoid unnecessary terminology, competing accent colors and redundant status indicators.
- Preserve task context when users navigate between related views.
- Avoid arbitrary limits on menu items or options based on oversimplified memory-capacity rules.
- Adjust information density according to task complexity and user expertise.
- Preserve high-density analytical interfaces when density supports efficient comparison.

## 19. Default Effect and Ethical Choice Architecture

- Use sensible defaults for low-risk, reversible decisions.
- Choose defaults according to user interests rather than business convenience alone.
- Prefer conservative privacy settings and least-privilege permissions.
- Clearly identify preselected options and their consequences.
- Provide straightforward ways to change defaults.
- Remember explicitly selected preferences where appropriate.
- Require meaningful user choice for consequential, costly or sensitive decisions.
- Never preselect optional purchases, hidden fees or unnecessary consent.

## 20. Peak-End Rule

- Identify the most consequential and emotionally significant moments in user journeys.
- Prioritize reliable first-value moments, meaningful task completion and effective error recovery.
- Make completion states informative and reassuring.
- Clearly communicate what succeeded, what remains pending and what happens next.
- Offer relevant next actions, receipts, exports or recovery options.
- Avoid unnecessary confetti and celebratory animation for repetitive operations.
- Improve the entire workflow rather than relying on a polished ending to compensate for poor usability.

## 21. Competing Gestalt Signals

- Ensure proximity, similarity, containment, alignment and connectedness communicate compatible relationships.
- Identify situations where one grouping signal contradicts another.
- Keep visual grouping aligned with semantic HTML structure and logical reading order.
- Do not use identical visual treatments for unrelated functional categories.
- Remove unnecessary grouping mechanisms when one clear signal is sufficient.
- Inspect grouping independently of color to identify structural weaknesses.

## 22. Semantic Emphasis and Attention Budget

- Assign visual emphasis according to task importance.
- Establish a dominant focal point within each meaningful decision region.
- Treat contrast, typography, color, motion and whitespace as limited attention resources.
- Reduce the emphasis of supporting elements without compromising readability.
- Never communicate every metric, action or section as equally important.
- Preserve appropriate prominence for urgent errors and consequential status information.

## 23. Validation and Application Policy

- Evaluate these principles against real user goals and the existing product context.
- Validate decisions through task completion rates, error rates, completion time, successful task resumption and usability testing.
- Do not optimize engagement at the expense of user autonomy.
- Do not apply consumer-app conventions indiscriminately to professional dashboards and specialized applications.
- Reject any psychological technique that reduces accessibility, obscures necessary information or increases user effort.

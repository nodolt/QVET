# Perception and grouping

How people see relationships, rank and emphasis. Part of the [ux-laws skill](../SKILL.md).

## Proximity

- Place related elements closer together than unrelated elements.
- Establish distinct spacing relationships within components, between components and between sections.
- Keep field labels, descriptions, errors and associated inputs visually connected.
- Use spacing to communicate hierarchy before introducing borders or containers.
- Avoid uniform spacing across conceptually different groups.

Illustrative starting relationships:

- Icon and associated label: 6-8px.
- Label and associated content: 8-12px.
- Related component groups: 16-24px.
- Independent groups: 32px or more.

Adapt these values to the established spacing system and content density.

Relationships matter more than particular numerical values.

## Similarity

- Maintain shared typography, sizing, geometry, icon conventions and interaction states.
- Distinguish different semantic roles intentionally.
- Use design tokens and reusable component variants to enforce consistency.
- Do not visually equalize primary, secondary and destructive actions when their importance differs.
- Combine color with labels, symbols or other meaningful indicators.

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

## Common region

- Use shared containers when multiple elements belong to one conceptual or functional unit.
- Apply restrained backgrounds or boundaries to clarify meaningful groupings.
- Prefer whitespace and alignment when explicit containment is unnecessary.
- Avoid artificial card grids, repetitive card nesting and excessive borders.
- Ensure visual containment reflects actual information architecture.

Use visual boundaries to communicate meaningful grouping.

Appropriate examples:

- Related form fields.
- Independent projects.
- Data summaries.
- Selectable options.
- Functional tool groups.

Add borders, surfaces, or containers when grouping remains ambiguous.

Avoid placing unrelated information inside the same container.

## Connectedness

- Use visual connectors when elements share a meaningful sequence, dependency or relationship.
- Apply connecting lines selectively to timelines, steppers, workflows and hierarchical diagrams.
- Clearly distinguish directional relationships from undirected associations.
- Ensure connection lines accurately represent the underlying data or state.
- Provide semantic structure and accessible text equivalents.
- Avoid decorative connections that imply nonexistent relationships.

## Prägnanz

- Organize complex interfaces into visually coherent, recognizable structures.
- Prefer consistent alignment, clear geometry and understandable component silhouettes.
- Reduce competing decorative shapes, unnecessary borders and ambiguous visual relationships.
- Simplify icons until their meaning remains clear at the intended display size.
- Avoid unusual layouts that force users to reconstruct the information hierarchy mentally.
- Simplify presentation without removing necessary information.

## Competing grouping signals

- Ensure proximity, similarity, containment, alignment and connectedness communicate compatible relationships.
- Identify situations where one grouping signal contradicts another.
- Keep visual grouping aligned with semantic HTML structure and logical reading order.
- Do not use identical visual treatments for unrelated functional categories.
- Remove unnecessary grouping mechanisms when one clear signal is sufficient.
- Inspect grouping independently of color to identify structural weaknesses.

## Hierarchy and emphasis budget

- Assign visual emphasis according to task importance.
- Establish a dominant focal point within each meaningful decision region.
- Treat contrast, typography, color, motion and whitespace as limited attention resources.
- Reduce the emphasis of supporting elements without compromising readability.
- Never communicate every metric, action or section as equally important.
- Preserve appropriate prominence for urgent errors and consequential status information.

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

Maintain a coherent hierarchy across viewport sizes.

## Von Restorff effect

- Make the most important action or information visually distinctive within its immediate context.
- Establish an emphasis budget. Avoid multiple elements competing for primary attention.
- Use contrast, size, weight, position and surrounding whitespace strategically.
- Reserve high-saturation accents for meaningful emphasis.
- Never rely exclusively on color or animation to communicate importance.
- Avoid repetitive badges, highlighted cards and competing primary buttons.
- Do not make important information resemble advertising.

Use selective visual distinction to emphasize information that genuinely requires attention.

Distinguish important elements through:

- Color.
- Size.
- Shape.
- Position.
- Typography.
- Temporary emphasis.

Restrict strong emphasis to a small number of relevant elements within each decision context.

If everything receives exceptional treatment, nothing feels exceptional.

Do not apply this principle to deceptive urgency, fabricated popularity, or manipulative purchasing pressure.

## Serial position

- Consider placing high-priority information near the beginning or ending of logical sequences.
- Give frequently used navigation destinations stable and predictable positions.
- Place meaningful conclusions and next actions at natural workflow endpoints.
- Preserve logical, alphabetical or chronological ordering when that structure is more useful.
- Do not artificially reorder navigation solely to promote commercially beneficial actions.

Consider how ordering affects attention and memory.

Do not mechanically reorder menus to place every important item first or last.

For navigation and data collections, semantic grouping, alphabetical ordering, frequency of use, and predictable placement often matter more.

Provide stable ordering unless a user explicitly requests sorting or changes the relevant context.

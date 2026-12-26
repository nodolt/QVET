# Audit, tests and exceptions

How to judge a finished page, and when to keep a flagged pattern. Part of the [anti-slop skill](../SKILL.md).

## Pattern concentration

Evaluate combinations of design patterns rather than treating individual patterns as proof of poor design.

Flag sections containing multiple unmotivated generic signatures, such as:

- Gradient headline.
- Sparkle badge.
- Interchangeable marketing copy.
- Decorative glowing background.
- Three identical feature cards.
- Excessively rounded containers.
- Generic icons.
- Animated CTA arrows.

Remove or redesign the elements with the weakest functional and brand justification first.

## Diagnostic tests

Seven tests are kept beside the rules they check: [brand substitution](direction.md#brand-substitution-test), subtraction and information gain under [information density](direction.md#information-density), attention competition under [hierarchy](direction.md#hierarchy-and-composition), detail authenticity under [dashboards](truth.md#dashboards-and-manufactured-detail), and the two below. The border-removal test is under [cards](direction.md#cards-containers-and-grouping).

Run the following tests before completing a frontend implementation or redesign.

### Semantic consistency test

Verify that visually similar elements perform similar functions.

Passive labels must not resemble buttons. Interactive controls must remain recognizable. Status colors must communicate consistent meanings.

### Responsive typography test

Inspect headings, descriptions, numeric values and technical strings at mobile and desktop widths.

Verify readable spacing, intentional wrapping, font fallback behavior and text-spacing overrides without clipping or lost functionality.

## Workflow

1. Inspect the existing brand guidelines, design tokens and component library.
2. Identify the page's primary purpose and user tasks.
3. Render and inspect the current interface before modifying it.
4. Identify recurring anti-slop patterns and their actual consequences.
5. Prioritize changes that improve comprehension, credibility and product identity.
6. Remove redundant visual treatments before introducing additional styling.
7. Re-render at representative mobile and desktop sizes.
8. Verify accessibility, interaction states and visual consistency.
9. Report remaining intentional exceptions with their justification.

Do not perform sweeping stylistic changes to unrelated components when the requested work is localized.

## Regression and consistency

- Inspect rendered pages instead of judging design quality exclusively from source code.
- Compare related routes side by side.
- Identify repeated visual inconsistencies and one-off styling exceptions.
- Consolidate repeated patterns into existing design tokens and components.

## Screenshot review

Perform separate review passes:

- Pass 1: Information hierarchy.
- Pass 2: Unnecessary text and decoration.
- Pass 3: Typography and line wrapping.
- Pass 4: Geometry and optical alignment.
- Pass 5: Color, contrast, and CTA hierarchy.
- Pass 6: Loading, empty, error, and success states.
- Pass 7: Responsive and accessibility behavior.

Fix high-impact issues before refining low-impact details.

Preserve existing product functionality and established brand decisions.

## Final checks

Before completing a design task:

- Verify that text, controls and images remain legible and correctly aligned.
- Confirm that visual grouping reflects actual information architecture.
- Verify the authenticity of all product claims and social proof.
- Inspect hover, focus, active, selected, loading, empty and error states.
- Check that decorative treatments do not compromise accessibility.
- Review font loading, image sizing and animation costs.

Never replace one generic AI aesthetic with another. Reject any design change that weakens brand consistency, factual accuracy, accessibility or user task efficiency.

Before completing a design task, verify:

- The product's identity survives the brand substitution test.
- Every major section has a clear informational purpose.
- Primary actions have stronger visual priority than decorative elements.
- Typography and color choices appear intentional.
- Repeated components have meaningful structural consistency.
- Product demonstrations represent actual functionality or clearly labeled concepts.
- Motion supports interaction rather than visual noise.
- Common design patterns are used for defensible reasons.
- Accessibility, usability and performance remain intact.

Do not sacrifice usability merely to avoid recognizable AI design signatures.

After implementation, inspect rendered screenshots at desktop, tablet, and mobile widths.

Verify:

- No unnecessary badges, icons, borders, arrows, or decorative labels.
- No excessive repetition of section layouts.
- Clear hierarchy between primary and secondary content.
- Intentional typography and controlled line wrapping.
- Consistent spacing, alignment, and surface treatment.
- Meaningful imagery and product-specific visual communication.
- Accessible contrast, keyboard navigation, and interactive states.
- Appropriate reduced-motion behavior.
- No broken layouts, overflow, or clipped content.
- No unnecessary modifications to existing working functionality.

Perform a subtraction pass before completing the task.

For each decorative or textual element, determine whether removing it reduces comprehension, usability, brand expression, or visual coherence. Remove elements that contribute nothing meaningful.

## Reject the work if it relies on

Reject work that relies on:

- Meaningless badges and eyebrows.
- Interchangeable marketing headlines.
- Arbitrary typographic emphasis.
- Gratuitous monospace typography.
- Generic product illustrations.
- Repetitive equal-weight feature grids.
- Excessive card nesting.
- Competing primary actions.
- Inconsistent iconography.
- Incorrect nested radii.
- Faint but important text.
- Awkward responsive text wrapping.
- Poor optical alignment.
- Unstable numerical displays.
- Missing asynchronous states.
- Decorative animations without useful feedback.

The goal is not to make every interface minimalist.

The goal is to make every visible design decision intentional, coherent, and appropriate for the product.

## Exceptions

These anti-patterns are review triggers rather than universal prohibitions.

Retain a flagged pattern when it satisfies a genuine functional requirement, established brand identity, accessibility need, or deliberate art direction.

Never replace one generic design formula with another merely to avoid recognizable AI-generated patterns.

Do not enforce these rules mechanically.

Serif fonts, italics, gradients, cards, complex diagrams, ASCII illustrations, squircles and dense technical interfaces remain valid when supported by:

- Explicit brand requirements.
- Genuine product functionality.
- User research.
- Established design-system conventions.
- Relevant accessibility requirements.
- A cohesive and deliberate art direction.

Reject automatic stylistic decisions, not stylistic diversity.

Never replace generic maximalism with generic minimalism.

The objective is a recognizable, purposeful, product-specific interface rather than a different collection of AI-generated design conventions.

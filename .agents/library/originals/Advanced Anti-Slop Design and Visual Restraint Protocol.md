
# Advanced Anti-Slop Design and Visual Restraint Protocol

## 1. Core principle

Never confuse visual complexity with design quality.

Every visual element must serve at least one purpose:
- Communicate useful information.
- Establish visual hierarchy.
- Support navigation or interaction.
- Reinforce a deliberate brand identity.
- Explain the product or its capabilities.

Remove elements that exist purely because they are common in AI-generated websites.

Treat the following patterns as audit triggers, not unconditional bans.

## 2. Tags, pills and badges

- Do not wrap ordinary descriptive text in decorative pills.
- Reserve badges for meaningful statuses, categories, permissions, filters or other functional metadata.
- Distinguish interactive chips from passive status indicators.
- Avoid presenting every feature, technology or keyword as a pill.
- Prefer ordinary typography when classification adds no value.
- Do not use badges to manufacture credibility or urgency.

## 3. Typography and editorial restraint

- Never default to Instrument Serif solely because the website should look premium.
- Select typefaces according to brand personality, readability, language coverage and product category.
- Avoid formulaic headings consisting of sans-serif text with one randomly italicized serif word.
- Use italics for deliberate emphasis, editorial expression or established typographic conventions.
- Avoid artificially compressing every heading with aggressive negative letter spacing.
- Distinguish font kerning from letter spacing. Kerning adjusts specific glyph pairs, while tracking modifies broader character spacing.
- Preserve the typeface's native spacing unless optical adjustments produce demonstrably better results.
- Use optical sizing when the selected font supports it.
- Inspect typography at actual rendered sizes, not exclusively in large design mockups.
- Do not apply identical tracking values across different font families or writing systems.
- Avoid excessive uppercase subtitles and widely tracked microtext.
- Prefer sentence case for ordinary headings and labels.
- Avoid automatically placing periods at the end of every marketing headline.
- Retain punctuation when the headline genuinely functions as a sentence.

## 4. Monospace typography discipline

Reserve monospace fonts primarily for:
- Real code examples.
- Terminal output.
- Machine identifiers.
- Technical logs.
- Hashes and addresses.
- Data requiring fixed-width character alignment.

Do not use monospace throughout an interface merely to establish a developer-oriented or futuristic aesthetic.

For aligned numerical metrics, prefer the primary typeface with `font-variant-numeric: tabular-nums` when supported.

Authentic technical credibility comes from accurate information and functional interfaces, not terminal-inspired decoration.

## 5. Eliminate manufactured UI complexity

- Never create unnecessarily detailed dashboards to make a product appear sophisticated.
- Do not invent charts, statistics, activity logs, numerical metrics, user counts or interface capabilities.
- Clearly identify illustrative or simulated product data.
- Give priority to the product's actual differentiating functionality.
- Display information according to the user's decision-making needs.
- Use progressive disclosure for secondary settings and advanced details.
- Preserve immediately accessible information required for critical or frequent tasks.
- Avoid miniature product previews filled with illegible labels and decorative controls.
- Prefer one credible product demonstration over several meaningless dashboards.

High information density is appropriate for professional operational tools when the information is genuinely useful.

## 6. Borders, dividers and containers

- Avoid wrapping every group of content in a bordered card.
- Do not introduce nested cards without a functional reason.
- Establish grouping through proximity, alignment, spacing and typography before adding boundaries.
- Use dividers only when they improve comprehension or distinguish meaningful regions.
- Avoid applying background fills, borders, shadows and rounded corners simultaneously to every component.
- Preserve boundaries required for input recognition, selection, interaction and accessibility.
- Use tables, lists, editorial layouts or open grids when individual cards add no value.

Apply the border-removal test:
Temporarily remove decorative borders. If the content remains understandable and its relationships remain clear, consider leaving them removed.

## 7. Semantic color discipline

- Avoid excessive variations of nearly identical colors.
- Do not use arbitrary opacity values to compensate for an undefined color system.
- Define reusable semantic tokens for primary text, secondary text, surfaces, borders, accents and interaction states.
- Apply transparency deliberately, accounting for the actual underlying surface.
- Do not stack translucent text inside translucent containers without checking the resulting contrast.
- Reserve saturated colors for intentional emphasis, meaningful status or brand expression.
- Avoid assigning a different decorative color to every component.

Maintain WCAG AA contrast where applicable:
- Normal text: at least 4.5:1.
- Large text: at least 3:1.
- Relevant graphical objects and essential UI boundaries or states: at least 3:1.

Evaluate the final composited colors rather than isolated token values.

## 8. Diagram and visualization restraint

- Every diagram must answer a specific question or explain a meaningful relationship.
- Do not introduce decorative arrows, nodes, grids, connection lines or architecture layers merely to suggest complexity.
- Label relationships accurately.
- Show real system components and actual information flow.
- Use consistent visual encoding for different component categories.
- Keep crossing lines and unnecessary intersections to a minimum.
- Prefer a high-level explanatory diagram before presenting detailed technical architecture.
- Provide detailed diagrams separately when the audience needs them.
- Ensure critical labels remain readable on smaller screens.
- Never fabricate architecture or data pipelines to improve visual presentation.

A diagram should reduce explanation effort, not increase it.

## 9. Remove artificial technical aesthetics

Avoid decorative use of:
- Fake filesystem paths.
- Code-style breadcrumbs.
- Terminal prompts.
- Bracketed section labels.
- ASCII artwork.
- Coordinates.
- Technical identifiers.
- Simulated logs.
- Artificial system messages.

Use these elements when they represent real product functionality or a deliberate, established brand direction.

Real navigation breadcrumbs must correspond to actual page hierarchy and use appropriate accessible navigation semantics.

## 10. Heading and content architecture

- Do not automatically add an eyebrow above every section heading.
- Remove labels that repeat the information already present in the heading.
- Avoid decorative section numbering.
- Use numbering for ordered procedures, chapters, steps, documentation references or meaningful sequences.
- Do not add a subtitle, description and supporting paragraph when one concise statement communicates the same information.
- Remove empty marketing language and repeated value propositions.
- Prefer concrete capabilities, verified evidence and specific outcomes.

Every section must introduce new information or advance the user's journey.

## 11. Geometry and corner radius

- Do not automatically use squircles, oversized corner radii or fully rounded containers.
- Establish a consistent radius system based on the component's purpose, proportions and broader visual identity.
- Prefer coordinated inner and outer radii for nested surfaces.
- Use capsule geometry for elements that genuinely benefit from it.
- Avoid excessive variation in corner treatment across unrelated components.
- Preserve established product geometry unless a redesign explicitly requires changing it.

## 12. Gradients, dithering and decorative effects

- Do not default to blue-purple gradient backgrounds.
- Avoid generic radial glows, decorative noise, dithering and artificial pixel textures.
- Use texture or gradients only when they support an intentional visual concept.
- Prefer a solid background when the effect contributes no meaningful depth or identity.
- Keep decorative effects subordinate to content and interaction.
- Ensure gradients do not reduce foreground readability.
- Avoid loading heavyweight visual effects for minor decorative details.
- Do not replace authentic product imagery with generic abstract decoration.

A distinctive brand-specific visual treatment is preferable to a collection of fashionable effects.

## 13. Advanced anti-slop diagnostic tests

Run the following tests before completing a frontend implementation or redesign.

### Subtraction test

Remove unnecessary eyebrows, badges, dividers, borders, textures and redundant copy.

Retain an element only when removing it damages comprehension, functionality, hierarchy or distinctive brand expression.

### Brand substitution test

Imagine replacing the logo and company name with those of an unrelated startup.

If the design remains equally appropriate, investigate whether it lacks product-specific identity.

Introduce meaningful visual differentiation through the actual product, content, composition and brand system.

### Attention competition test

Inspect whether headings, badges, icons, cards, gradients and illustrations compete for attention at the same intensity.

Establish an unmistakable primary focal point and reduce competing emphasis.

### Semantic consistency test

Verify that visually similar elements perform similar functions.

Passive labels must not resemble buttons. Interactive controls must remain recognizable. Status colors must communicate consistent meanings.

### Detail authenticity test

Inspect every dashboard, chart, diagram and technical illustration.

Remove unsupported features, fictional measurements, unreadable microtext and meaningless visual detail.

### Information gain test

For every section, determine what the user learns that previous sections did not already communicate.

Merge, shorten or remove redundant sections.

### Responsive typography test

Inspect headings, descriptions, numeric values and technical strings at mobile and desktop widths.

Verify readable spacing, intentional wrapping, font fallback behavior and text-spacing overrides without clipping or lost functionality.

## 14. Implementation workflow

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

## 15. Exception policy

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

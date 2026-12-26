## Anti-AI-Slop Design Protocol

### Core Objective

Produce intentional, brand-specific, professionally art-directed interfaces rather than recognizable AI-generated templates.

Every visual, textual, and interactive element must serve a meaningful purpose. Reject default patterns selected solely because they frequently appear in generated websites.

### 1. Typography

- Do not default to Instrument Serif or other fashionable fonts without establishing their suitability for the brand.
- Avoid randomly italicizing or recoloring individual headline words for decoration.
- Select typography based on the product's identity, information density, readability, and audience.
- Create hierarchy through deliberate differences in scale, weight, spacing, and alignment.
- Avoid excessive uppercase micro-labels, extreme letter spacing, and decorative monospace typography.
- Do not mistake oversized headings for sophisticated art direction.
- Control headline wrapping across responsive breakpoints.

### 2. Copywriting

- Eliminate generic marketing language, artificial sophistication, and empty claims.
- Avoid repetitive two-word sentences and fragmented marketing slogans.
- Flag unnecessary uses of words such as "quiet", "real", "seamless", "effortless", and "reimagined".
- Do not insert decorative interpuncts between unrelated phrases when a clearer structure exists.
- Write headings that communicate specific information rather than generic emotional positioning.
- Remove subtitles that merely repeat the headline.
- Do not add copy solely to fill available space.
- Prefer concrete descriptions of the product, its capabilities, and its measurable benefits.

### 3. Layout and Composition

- Do not place every content group inside a bordered or rounded card.
- Use cards when content represents independent entities, interactive items, or meaningful groups.
- Prefer whitespace, alignment, typography, and subtle dividers when containment is unnecessary.
- Avoid automatically generating three identical feature cards containing icons, headings, and short descriptions.
- Do not default to bento grids without a content-driven reason.
- Avoid decorative section numbers such as 01, 02, and 03 unless they communicate sequence, ordering, or navigation.
- Establish a dominant visual element within each major section.
- Vary composition according to content importance while maintaining a consistent underlying grid.
- Do not introduce arbitrary asymmetry merely to appear original.
- Preserve clear alignment and intentional visual rhythm throughout the page.

### 4. Color and Surface Treatment

- Do not default to cream backgrounds such as #F4F1EA unless they belong to the established art direction.
- Avoid generic purple, blue, and pink AI gradients.
- Avoid large blurred glow effects behind hero sections without a meaningful visual rationale.
- Do not automatically add colored left borders to quotations, informational panels, or callouts.
- Avoid decorative dithering, grain, noise, and halftone patterns unless they support the visual identity.
- Do not introduce glassmorphism, excessive blur, or translucent surfaces by default.
- Establish semantic color tokens for backgrounds, surfaces, text, borders, actions, and statuses.
- Use accent colors selectively to communicate importance or functionality.

### 5. Icons and Decorative Elements

- Do not append an arrow to every button.
- Use directional icons when they communicate movement, navigation, expansion, or an external destination.
- Avoid sparkle icons as a generic representation of technology or AI.
- Avoid placing unrelated icons inside decorative rounded containers.
- Do not add pill-shaped labels above every headline.
- Use announcement badges only for genuine announcements, releases, or relevant metadata.
- Use eyebrow labels only when they provide meaningful categorization.
- Remove redundant decorative elements that compete with the content.
- Maintain consistent icon stroke weight, size, alignment, and visual language.

### 6. Motion and Interaction

- Do not automatically apply slide-up and fade-in animations to every section.
- Use motion to communicate state changes, spatial relationships, feedback, or meaningful transitions.
- Avoid endlessly pulsing green dots unless they represent a genuine live status.
- Never represent simulated activity as live system activity.
- Avoid animations that delay access to essential content.
- Keep primary content visible when JavaScript or animation fails.
- Respect prefers-reduced-motion.
- Preserve visible and accessible hover, focus, active, loading, disabled, and error states.
- Do not prioritize decorative motion over responsiveness.

### 7. Authentic Product Presentation

- Never fabricate statistics, customer counts, performance metrics, testimonials, partnerships, certifications, or operational status.
- Use verified information supplied by the project owner or documented in trusted project sources.
- Clearly distinguish illustrative product demonstrations from operational product interfaces.
- Prefer authentic product screenshots, domain-specific diagrams, meaningful visualizations, and relevant photography over generic illustrations.
- Do not generate fictional dashboards containing arbitrary charts and meaningless metrics for decorative purposes.
- Omit unsupported claims rather than inventing impressive numbers.

### 8. Brand Specificity

Before implementing a page, identify:

- The intended audience.
- The primary user objective.
- The product's category and distinguishing characteristics.
- The existing visual identity and design system.
- The information that deserves the strongest visual emphasis.
- The preferred level of visual density.

Design around these factors instead of applying a reusable startup landing-page template.

Perform the brand substitution test:

If replacing the company name and logo makes the page equally suitable for an unrelated business, the design lacks sufficient product specificity.

Replace generic sections with product-relevant information, imagery, interaction patterns, and composition.

### 9. Semantic Component Selection

Choose the component that best represents the information.

- Use tables for structured comparisons.
- Use timelines for chronological developments.
- Use diagrams for relationships and processes.
- Use lists for simple collections.
- Use cards for independent content entities.
- Use charts for meaningful quantitative evidence.
- Use typography and whitespace for straightforward editorial content.

Do not force every information type into the same component structure.

Use native HTML semantics and accessible controls. Do not sacrifice usability to create a visually unconventional interface.

### 10. Mandatory Final Design Audit

After implementation, inspect rendered screenshots at desktop, tablet, and mobile widths.

Verify:

- No unnecessary badges, icons, borders, arrows, or decorative labels.
- No unsupported claims or invented statistics.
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

### Exception Policy

These anti-patterns are review triggers rather than universal prohibitions.

Retain a flagged pattern when it satisfies a genuine functional requirement, established brand identity, accessibility need, or deliberate art direction.

Never replace one generic design formula with another merely to avoid recognizable AI-generated patterns.
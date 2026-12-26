# Type, colour, icons and effects

Rules for each visual ingredient. Part of the [anti-slop skill](../SKILL.md).

## Typefaces and hierarchy

- Do not default to Instrument Serif or other fashionable fonts without establishing their suitability for the brand.
- Select typefaces according to brand personality, audience, product category, readability, language coverage and information density.
- Create hierarchy through deliberate differences in size, weight, line height, spacing, alignment and composition.
- Avoid tiny or excessive uppercase labels and subtitles, extreme letter spacing, and decorative monospace typography.
- Do not mistake oversized headings for sophisticated art direction.
- Control headline wrapping across responsive breakpoints.
- Use italics for deliberate emphasis, editorial expression or established typographic conventions.
- Avoid artificially compressing every heading with aggressive negative letter spacing.
- Distinguish font kerning from letter spacing. Kerning adjusts specific glyph pairs, while tracking modifies broader character spacing.
- Preserve the typeface's native spacing unless optical adjustments produce demonstrably better results.
- Use optical sizing when the selected font supports it.
- Inspect typography at actual rendered sizes, not exclusively in large design mockups.
- Do not apply identical tracking values across different font families or writing systems.
- Prefer sentence case for ordinary headings and labels.
- Avoid automatically placing periods at the end of every marketing headline.
- Retain punctuation when the headline genuinely functions as a sentence.
- Do not select a typeface solely because it is the default choice in a UI framework or coding-agent template.
- Evaluate typefaces using actual product content rather than isolated font specimens.
- Consider optical sizing, character width, numeral design and available weights.
- Avoid replacing Inter merely with another fashionable AI-associated typeface.
- Prefer efficient font delivery, suitable fallbacks and minimal font-related layout shifts.
- Do not default automatically to Inter, Geist or Space Grotesk.
- Retain these typefaces where their functional properties fit the product.
- Evaluate numerals, punctuation, character distinction and multilingual support.
- Avoid introducing extra font families solely to appear distinctive.
- Verify font licenses and loading performance.

## Emphasis inside headings

Do not randomly italicize, recolor, underline, or enlarge individual words within headings.

Apply emphasis only when it contributes to:

- Meaning.
- Reading cadence.
- Editorial direction.
- Brand identity.
- Information hierarchy.

Avoid generic AI typography patterns that combine one serif italic word, a gradient-highlighted phrase, and otherwise unrelated sans-serif text.

A heading should remain coherent even without its decorative styling.

## Monospace

Reserve monospace fonts primarily for:

- Real code examples.
- Terminal output and command-line instructions.
- Machine identifiers.
- Technical logs.
- Hashes and addresses.
- Data requiring fixed-width character alignment, including certain structured technical displays.

Do not use monospace throughout an interface merely to establish a developer-oriented or futuristic aesthetic.

For aligned numerical metrics, prefer the primary typeface with `font-variant-numeric: tabular-nums` when supported.

Authentic technical credibility comes from accurate information and functional interfaces, not terminal-inspired decoration.

Avoid arbitrary monospace eyebrows, marketing descriptions, dashboard headings, and navigation labels.

## Contextual labels

- Reserve uppercase treatments for short, intentional typographic roles.
- Never reduce important information to nearly invisible metadata.

## Colour

- Do not default to cream backgrounds such as #F4F1EA unless they belong to the established art direction.
- Avoid generic purple, blue and pink AI gradients. Never default to them because the product involves technology or AI.
- Do not automatically add colored left borders to quotations, informational panels, or callouts.
- Avoid generic radial glows and decorative dithering, grain, noise, halftone or pixel textures unless they support the visual identity.
- Do not introduce glassmorphism, excessive blur, or translucent surfaces by default.
- Use accent colors selectively to communicate importance or functionality.
- Avoid excessive variations of nearly identical colors.
- Do not use arbitrary opacity values to compensate for an undefined color system.
- Define reusable semantic tokens for backgrounds, surfaces, primary and secondary text, borders, accents, actions, interaction states and system statuses.
- Apply transparency deliberately, accounting for the actual underlying surface.
- Do not stack translucent text inside translucent containers without checking the resulting contrast.
- Reserve saturated colors for intentional emphasis, meaningful status or brand expression.

Maintain WCAG AA contrast where applicable:

- Normal text: at least 4.5:1.
- Large text: at least 3:1.
- Relevant graphical objects and essential UI boundaries or states: at least 3:1.

Evaluate the final composited colors rather than isolated token values.

- Derive the color palette from the product's brand, category, industry, audience, visual assets and intended personality.
- Preserve existing brand colors unless redesigning the brand is explicitly within scope.
- Choose background colors according to brand identity, content type and viewing conditions.
- Avoid pure white as an unexamined default.
- Use subtle neutral variation where appropriate.
- Establish meaningful surface relationships rather than arbitrary alternating backgrounds.
- Avoid arbitrary rainbow-colored features and cards.
- Assign colors to stable semantic or categorical meanings.
- Maintain sufficient differentiation between interactive, informational and decorative colors.
- Test color roles in light and dark modes.
- Never rely on color alone to communicate state or critical meaning.
- Do not automatically combine black backgrounds with purple highlights.
- Avoid replacing purple with another fashionable accent without a design rationale.
- Do not assign arbitrary pastel colors to every feature category.
- Develop coherent tonal relationships.
- Use pastel colors when consistent with product personality and information hierarchy.
- Avoid confusing muted decorative colors with accessible semantic states.

Establish a recognizable accent color when appropriate for the brand.

Use accent colors intentionally for:

- Primary actions.
- Selected states.
- Focus indicators.
- Meaningful brand expression.
- Important highlighted information.

Define semantic color tokens rather than scattering raw color values throughout components.

Keep brand accent, error, warning, success, and informational colors semantically distinct.

Do not force every interface into a monochrome palette with one accent. Editorial, creative, mapping, and data-heavy interfaces often require additional colors for meaningful information.

## Gradients and gradient text

- Prefer solid text colors for headings, body text and functional labels.
- Reserve gradient typography for deliberately designed brand or campaign moments.
- Ensure sufficient contrast and foreground readability throughout the entire gradient.
- Never use gradient text as a substitute for typographic hierarchy.
- Provide appropriate solid-color fallback behavior.
- Avoid harsh, oversaturated and arbitrary gradients.
- Use gradients only when they support brand identity, meaningful lighting, depth or data visualization.
- Remove decorative gradients that contribute no information or visual direction.
- Use texture or gradients only when they support an intentional visual concept.
- Prefer a solid background when the effect contributes no meaningful depth or identity.
- Keep decorative effects subordinate to content and interaction.
- Avoid loading heavyweight visual effects for minor decorative details.
- Do not replace authentic product imagery with generic abstract decoration.

A distinctive brand-specific visual treatment is preferable to a collection of fashionable effects.

## Depth, glow, glass and patterns

- Avoid excessive neon glows, ambient blur effects and illuminated borders.
- Establish depth through surface contrast, elevation, spacing, restrained shadows and layering.
- Reserve glow effects for meaningful states or deliberate visual compositions.
- Avoid effects that reduce text legibility or increase rendering costs.
- Use shadows to represent actual visual layering.
- Avoid applying identical large shadows to every container.
- Prefer spacing, borders and surface differences when they provide sufficient separation.
- Avoid detached shadows, inconsistent lighting directions and excessive blur.
- Coordinate shadow intensity with the surface hierarchy.
- Use transparency only when it communicates meaningful layering or supports the intended brand.
- Maintain sufficient contrast across underlying content.
- Verify performance and reduced-transparency alternatives where applicable.
- Avoid stacked translucent cards that undermine visual hierarchy.
- Avoid large blurred glows or glowing circles behind heroes, headings and cards by default.
- Use lighting effects only when integral to the intended visual language.
- Treat atmosphere as a deliberate composition decision.
- Avoid generic dot grids and technical grids as default backgrounds.
- Use patterns when they reinforce the product identity or communicated subject.
- Preserve readability and avoid visual aliasing.
- Restrict decorative patterns to areas where they do not undermine functional content.
- Reserve neon colors for information or brand contexts that justify their intensity.
- Avoid surrounding ordinary text and controls with luminous effects.
- Establish a clear hierarchy between accent colors and neutral surfaces.

Audit visual effects independently of the underlying content.

Question:

- Decorative gradients.
- Glow effects.
- Floating badges.
- Excessive shadows.
- Random sparkles.
- Glassmorphism.
- Grain textures.
- Decorative background grids.
- Unnecessary borders.
- Arbitrary corner treatments.

Retain an effect when it contributes to brand identity, readable composition, spatial hierarchy, or meaningful interaction.

Do not remove a distinctive visual treatment merely because it is decorative.

Reject effects that appear to originate from an AI default rather than the product's intended visual language.

## Icons, emojis, arrows and sparkles

- Do not append an arrow to every button.
- Use directional icons when they communicate movement, navigation, expansion, or an external destination.
- Use eyebrow labels only when they provide meaningful categorization.
- Remove redundant decorative elements that compete with the content.
- Avoid emojis as default navigation or product icons in professional interfaces.
- Use a coherent icon family with consistent visual weight, dimensions and stroke treatment.
- Use icons where they communicate meaning, improve recognition or support interaction.
- Pair ambiguous icons with accessible labels.
- Avoid wrapping every icon inside an identical rounded colored square.
- Use standalone icons when they communicate sufficient meaning.
- Introduce containers only when they indicate an interactive target, semantic grouping or meaningful visual emphasis.
- Preserve adequate target size for interactive icon buttons.
- Prevent decorative icon backgrounds from becoming repetitive visual noise.
- Do not automatically assign a generic outline icon to every feature, card and heading.
- Use product-specific symbols where generic icons fail to communicate the concept.
- Avoid replacing a coherent icon system merely to look different.
- Use emojis only when they genuinely fit the product's personality or functionality, the audience, the content and the established brand voice.
- Account for visual differences across platforms.
- Never substitute emojis for accessible labels or operational status indicators.
- Do not use sparkle icons as a universal signifier for technology, AI, intelligence, innovation or quality.
- Reserve sparkle symbols for recognizable creation, generation or AI-assistance actions where appropriate.
- Use more precise iconography for specialized capabilities.
- Do not animate every link arrow on hover.
- Preserve button stability.
- Avoid directional symbols that do not match the resulting navigation.
- Use motion when it clarifies the interaction rather than decorating it.

Use the project's established icon family.

Maintain consistent geometry and visual language, and consistency in:

- Stroke thickness.
- Optical weight.
- Corner treatment.
- Filled versus outlined variants.
- Visual dimensions.
- Icon container dimensions.
- Alignment.
- Color behavior.

Do not combine unrelated icon libraries without a specific justification.

Use filled variants for meaningful state changes when the icon system supports this convention.

An icon must reinforce meaning, not merely occupy empty space.

Avoid placing decorative icon tiles above every feature heading.

## Badges, pills and eyebrows

- Do not wrap ordinary descriptive text in decorative pills.
- Reserve badges for genuine statuses, release announcements, categories, permissions, filters or other functional and contextual metadata.
- Distinguish interactive chips from passive status indicators.
- Avoid presenting every feature, technology or keyword as a pill.
- Do not use badges to manufacture credibility or urgency.
- Remove labels that repeat information already conveyed by the surrounding content.
- Prefer understated plain-text labels when a separate container adds no value.

Do not automatically place a pill, eyebrow, icon label, or badge above every heading or hero section.

Retain badges only when they communicate meaningful information, such as:

- Actual product status.
- Verified availability.
- Relevant announcements.
- Classification.
- Meaningful account or subscription state.

Remove decorative labels such as "The Future of X", "Next Generation", or "Built for Tomorrow" when they provide no additional information.

Never fabricate announcements, popularity indicators, or product status.

## Bullets, checkmarks and callouts

- Use checkmarks for actual inclusion, completion, verification or availability.
- Do not use checkmark icons as generic decoration for every sentence.
- Use ordinary lists, tables or explanatory layouts where appropriate.
- Distinguish product capabilities from verified accomplishments.
- Reserve callout treatments for meaningful notes, warnings and contextual information.
- Use neutral separators and spacing for ordinary content.
- Preserve consistent semantic styling across related messages.

## Corner radius

- Do not automatically use squircles, oversized corner radii or fully rounded containers.
- Establish a consistent radius system based on the component's purpose, proportions and broader visual identity.
- Avoid excessive variation in corner treatment across unrelated components.
- Preserve established product geometry unless a redesign explicitly requires changing it.
- Establish a coherent radius hierarchy for small controls, panels, cards, overlays and large surfaces.
- Use pill shapes for components where that shape supports their identity, such as tags, segmented controls and selected button styles.
- Use optical judgment when different component sizes require different corner treatments.
- Maintain appropriate concentric corner geometry where elements are nested.

## Spacing

- Establish a reusable spacing scale, preferably using a 4px or 8px base where appropriate.
- Use design tokens instead of disconnected arbitrary spacing values.
- Maintain distinct scales for internal padding, component gaps and section spacing.
- Allow smaller optical adjustments for fine alignment.
- Use responsive spacing and fluid layouts where they improve composition.
- Treat spacing grids as organizational systems, not rigid restrictions.

## Motion and hover

- Do not automatically apply slide-up and fade-in animations to every section.
- Use motion to communicate state changes, spatial relationships, continuity, feedback, hierarchy or meaningful transitions.
- Avoid endlessly pulsing green dots unless they represent a genuine live status.
- Never represent simulated activity as live system activity.
- Avoid animations that delay access to essential content.
- Keep primary content visible when JavaScript or animation fails.
- Respect prefers-reduced-motion.
- Preserve visible and accessible hover, focus, active, loading, disabled, and error states.
- Do not prioritize decorative motion over responsiveness.
- Remove continuous bouncing, floating, pulsing and decorative movement that competes with content.
- Prefer subtle, interruptible transitions.
- Provide appropriate controls for persistent automatically moving content.
- Use interaction feedback to communicate interactivity, state or spatial relationships.
- Avoid repetitive card lifting, dramatic scaling and animated borders.
- Prefer subtle color, opacity or elevation changes for ordinary interactions.
- Preserve equivalent keyboard and touch behavior.
- Keep high-frequency interactions efficient.

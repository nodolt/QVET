
# Visual De-Slop and Brand-Specific Design Engineering

Avoid generic AI-generated visual patterns. Build interfaces around the product's actual purpose, target audience, brand identity and information architecture.

## 1. Intentional Color Selection

- Never default to purple-blue gradients simply because the product involves technology or AI.
- Derive the color palette from the product's brand, industry, audience and intended personality.
- Establish semantic color tokens for backgrounds, surfaces, text, borders, actions and system states.
- Reserve accent colors for meaningful emphasis.
- Use gradients only when they serve an identifiable visual or functional purpose.
- Preserve existing brand colors unless redesigning the brand is explicitly within scope.

## 2. Restrained Gradient Typography

- Prefer solid text colors for headings, body text and functional labels.
- Reserve gradient typography for deliberately designed brand or campaign moments.
- Ensure sufficient contrast throughout the entire gradient.
- Never use gradient text as a substitute for typographic hierarchy.
- Provide appropriate solid-color fallback behavior.

## 3. Controlled Glow and Visual Depth

- Avoid excessive neon glows, ambient blur effects and illuminated borders.
- Establish depth through surface contrast, elevation, spacing, restrained shadows and layering.
- Reserve glow effects for meaningful states or deliberate visual compositions.
- Avoid effects that reduce text legibility or increase rendering costs.
- Do not apply shadows indiscriminately to every component.

## 4. Product-Relevant Imagery

- Replace generic abstract 3D blobs, decorative spheres and meaningless floating shapes with relevant visuals.
- Prefer real product screenshots, demonstrations, photography, technical illustrations and informative visualizations.
- Design imagery to communicate a specific product capability or benefit.
- Use custom decorative artwork only when it supports a recognizable brand identity.
- Avoid filling unused layout space with meaningless generated imagery.

## 5. Semantic Iconography

- Avoid emojis as default navigation icons in professional interfaces.
- Use a coherent icon family with consistent visual weight, dimensions and stroke treatment.
- Use icons where they communicate meaning, improve recognition or support interaction.
- Pair ambiguous icons with accessible labels.
- Preserve emojis for contexts where they genuinely fit the product's personality or functionality.

## 6. Remove Decorative Eyebrow Badges

- Avoid placing pill-shaped badges above every headline or section.
- Remove labels that repeat information already conveyed by the surrounding content.
- Retain badges for genuine release announcements, statuses, categories or important contextual information.
- Prefer understated plain-text labels when a separate container adds no value.
- Never manufacture launch announcements or promotional statuses.

## 7. Concrete Product Headlines

- Write headlines that explain what the product does, for whom and why it matters.
- Prefer specific outcomes over vague aspirational language.
- Ensure first-time visitors understand the product without reading multiple sections.
- Make supporting copy substantiate the headline rather than repeat it.
- Avoid relying on generic descriptions such as "The future of AI" or "A new era of innovation."

## 8. Eliminate Generic Marketing Language

- Replace vague adjectives and exaggerated claims with concrete capabilities, mechanisms and benefits.
- Remove phrases that provide no meaningful information.
- Avoid repeated claims about innovation, seamless experiences, productivity or next-generation technology.
- Use terminology appropriate to the target audience.
- Never invent product capabilities, performance improvements or business traction.

## 9. Asymmetric and Content-Driven Composition

- Do not center every heading, paragraph, card and call to action.
- Use consistent left alignment for reading-heavy content where appropriate to writing direction.
- Introduce deliberate asymmetry when it supports hierarchy and visual identity.
- Use split compositions, editorial layouts and product-led sections when appropriate.
- Preserve centered compositions when they genuinely suit the content.
- Maintain logical reading order across responsive breakpoints.

## 10. Primary Action Hierarchy

- Establish the primary action for each relevant decision region.
- Distinguish primary, secondary, tertiary and destructive actions through semantic variants.
- Avoid presenting multiple unrelated actions with identical visual prominence.
- Use secondary actions for supporting alternatives.
- Select action labels that explain the expected outcome.
- Preserve equally prominent actions when they represent genuinely equivalent choices.

## 11. Authentic Social Proof

- Never fabricate testimonials, reviews, company logos, customer avatars or usage statistics.
- Do not display fictional star ratings, adoption counts or endorsements.
- Use verified customer evidence only when authorized.
- Distinguish illustrative sample data from real data.
- When social proof is unavailable, demonstrate actual product functionality instead.

## 12. Systematic Spacing

- Establish a reusable spacing scale, preferably using a 4px or 8px base where appropriate.
- Use design tokens instead of disconnected arbitrary spacing values.
- Maintain distinct scales for internal padding, component gaps and section spacing.
- Allow smaller optical adjustments for fine alignment.
- Use responsive spacing and fluid layouts where they improve composition.
- Treat spacing grids as organizational systems, not rigid restrictions.

## 13. Semantic Border Radius

- Establish a coherent radius hierarchy for controls, panels, cards and overlays.
- Avoid applying fully rounded pill geometry indiscriminately.
- Use pill shapes for components where that shape supports their identity, such as tags, segmented controls and selected button styles.
- Maintain appropriate relationships between nested container radii.
- Use optical judgment when different component sizes require different corner treatments.

## 14. Intentional Typeface Selection

- Do not select a typeface solely because it is the default choice in a UI framework or coding-agent template.
- Choose typography according to brand identity, readability, language support and content density.
- Evaluate typefaces using actual product content rather than isolated font specimens.
- Consider optical sizing, character width, numeral design and available weights.
- Inter remains acceptable when its characteristics suit the product.
- Avoid replacing Inter merely with another fashionable AI-associated typeface.
- Prefer efficient font delivery, suitable fallbacks and minimal font-related layout shifts.

## 15. Meaningful Product Statistics

- Display quantitative evidence only when it is relevant, verified and understandable.
- Avoid inserting generic three-column statistics banners into every landing page.
- Provide units, definitions and appropriate context for numerical claims.
- Distinguish measured results, estimates and future targets.
- Consider whether a product demonstration or explanatory visualization provides greater value than a statistics section.
- Never invent uptime, accuracy, customer counts or growth figures.

## 16. Legible Contextual Labels

- Avoid tiny uppercase text with excessive letter spacing.
- Prefer readable sentence-case labels for ordinary content.
- Reserve uppercase treatments for short, intentional typographic roles.
- Maintain appropriate contrast and readability.
- Never reduce important information to nearly invisible metadata.

## 17. Remove Unnecessary Icon Containers

- Avoid wrapping every icon inside an identical rounded colored square.
- Use standalone icons when they communicate sufficient meaning.
- Introduce containers only when they indicate an interactive target, semantic grouping or meaningful visual emphasis.
- Preserve adequate target size for interactive icon buttons.
- Prevent decorative icon backgrounds from becoming repetitive visual noise.

## 18. Content-Driven Card Architecture

- Use cards for meaningful independent entities or information groups.
- Do not force every section into three identical feature cards.
- Let the content determine layout, size, density and visual representation.
- Use screenshots, diagrams, examples or contextual previews when they explain features better than icons and descriptions.
- Maintain consistency among genuinely comparable items.
- Introduce variation only when differences in content justify it.
- Avoid decorative bento layouts without meaningful information hierarchy.

## 19. Motion With Purpose

- Remove continuous bouncing, floating, pulsing and decorative movement that competes with content.
- Use motion to communicate state changes, continuity, feedback or meaningful hierarchy.
- Prefer subtle, interruptible transitions.
- Avoid animated effects that delay access to information.
- Respect `prefers-reduced-motion`.
- Provide appropriate controls for persistent automatically moving content.

## 20. Memorable Visual Signature

- Establish at least one distinctive visual moment on major marketing surfaces when appropriate.
- Derive the visual concept from the product itself rather than generic design trends.
- Consider an annotated product demonstration, custom illustration, interactive visualization or distinctive editorial composition.
- Surround strong visual moments with restrained supporting elements.
- Avoid making every section compete for attention.
- On operational interfaces, prioritize utility and reserve expressive treatments for suitable contexts.

## 21. Product-as-Visual Strategy

- Treat the actual product as a core source of visual identity.
- Show meaningful product states, workflows, interactions and outputs.
- Prefer a carefully composed functional preview over a generic screenshot floating inside decorative containers.
- Highlight the specific capability that supports the adjacent claim.
- Remove irrelevant details from marketing demonstrations while preserving truthful functionality.
- Clearly identify conceptual prototypes and illustrative previews when they do not represent the current product.

## 22. Brand Substitution Test

- Evaluate whether replacing the product name and logo would make the design suitable for an unrelated company.
- If the design remains nearly identical after substitution, investigate its missing product-specific identity.
- Adapt typography, imagery, composition, copy and information hierarchy to the actual product.
- Preserve conventional interaction patterns while differentiating visual expression.
- Never introduce arbitrary uniqueness that reduces usability.

## 23. Decorative Element Justification

For every significant decorative element, identify its purpose:

- Communicating information.
- Establishing visual hierarchy.
- Supporting interaction.
- Expressing brand identity.
- Creating meaningful atmosphere.

Remove or simplify elements that fulfill none of these purposes.

Do not replace excessive decoration with lifeless minimalism. Retain expressive details that contribute genuine visual character.

## 24. Anti-Slop Quality Assurance

Before completing a design task:

- Inspect rendered desktop, tablet and mobile layouts.
- Verify that text, controls and images remain legible and correctly aligned.
- Confirm that visual grouping reflects actual information architecture.
- Verify the authenticity of all product claims and social proof.
- Inspect hover, focus, active, selected, loading, empty and error states.
- Check that decorative treatments do not compromise accessibility.
- Review font loading, image sizing and animation costs.
- Evaluate whether the final page has a recognizable product identity.

Never replace one generic AI aesthetic with another. Reject any design change that weakens brand consistency, factual accuracy, accessibility or user task efficiency.

## Advanced Frontend Design Engineering

### Core Objective

Apply production-grade CSS techniques and optical refinements to eliminate subtle visual and interaction defects.

Prioritize geometric consistency, perceptual color accuracy, responsive behavior, accessibility, and rendering quality.

### 1. Concentric Border Radii

When rounded elements sit inside rounded containers, calculate the inner radius instead of assigning identical border radii.

For equally inset circular corners:

Inner radius = max(0, outer radius - inset)

The inset represents the distance from the outer border edge to the inner element, including the applicable border and padding.

Example:

.container {
  --radius: 24px;
  --padding: 8px;
  --border: 1px;

  border-radius: var(--radius);
  padding: var(--padding);
  border: var(--border) solid var(--border-color);
}

.container-inner {
  border-radius: max(
    0px,
    calc(var(--radius) - var(--padding) - var(--border))
  );
}

Rules:

- Apply concentric geometry to nested cards, images, dialogs, and inset panels.
- Maintain visually uniform spacing around rounded corners.
- Account for asymmetric padding and individual corner geometry where necessary.
- Do not assign large rounded corners to every component.
- Do not apply this formula blindly to unrelated or elliptical shapes.

### 2. Adaptive Alpha Borders

Prefer alpha-based borders when subtle separation must adapt to multiple background colors.

Example:

:root {
  --border-subtle: rgb(0 0 0 / 0.12);
}

[data-theme="dark"] {
  --border-subtle: rgb(255 255 255 / 0.12);
}

Rules:

- Avoid using one opaque gray border across unrelated surfaces.
- Use alpha colors to blend borders naturally with underlying backgrounds.
- Apply transparency to the border color rather than reducing the opacity of the entire component.
- Establish separate border tokens for subtle decoration, interactive controls, selected states, and focus indicators.
- Maintain sufficient contrast for borders required to identify interactive controls.
- Use opaque colors when predictable contrast or exact brand reproduction requires them.

### 3. Perceptual Color Systems Using OKLCH

Prefer OKLCH when constructing new color palettes, tonal scales, and systematic color variants.

OKLCH separates color into:

- Lightness.
- Chroma.
- Hue.

Example:

--color-primary: oklch(62% 0.18 250);
--color-primary-hover: oklch(57% 0.18 250);
--color-primary-soft: oklch(94% 0.035 250);

Rules:

- Maintain perceptually consistent lightness across related colors.
- Adjust chroma independently from hue and lightness.
- Reduce chroma near very light or very dark palette endpoints where necessary.
- Verify colors against the target display gamut.
- Do not assume equal OKLCH lightness guarantees equal accessibility contrast.
- Validate actual rendered text and component contrast.
- Preserve the existing brand palette rather than converting colors unnecessarily.
- Provide appropriate fallbacks for the project's supported browsers.

### 4. Perceptual Gradient Interpolation

Use explicit color-space interpolation when constructing gradients that otherwise become muddy or unintentionally desaturated.

Example:

.gradient {
  background: linear-gradient(
    90deg, #2563eb, #f59e0b
  );

  background: linear-gradient(
    90deg in oklch shorter hue,
    #2563eb,
    #f59e0b
  );
}

Rules:

- Compare sRGB, OKLab, and OKLCH interpolation before selecting a gradient.
- Select the hue interpolation direction deliberately when using OKLCH.
- Avoid unwanted intermediate hues and excessive saturation.
- Verify text contrast across the full gradient, including intermediate colors.
- Use gradients only when they support the established art direction.
- Do not introduce generic decorative gradients simply because modern CSS supports them.

### 5. Optical Icon Weight Matching

Match the perceived visual weight of icons to adjacent typography.

Rules:

- Use stronger icon strokes beside heavier text when optical balance requires them.
- Use lighter strokes beside regular-weight or understated typography.
- Maintain consistent stroke weights among adjacent icons.
- Select icons from a coherent visual family.
- Align icons optically with text rather than relying exclusively on bounding-box alignment.
- Account for the icon's viewBox and rendered dimensions when adjusting stroke width.
- Avoid excessive stroke thickness that closes small internal spaces.
- Maintain sufficient contrast and recognizable icon silhouettes.

Example starting values for a 24-unit SVG viewBox:

- Light appearance: 1.5 stroke width.
- Regular appearance: 2 stroke width.
- Strong appearance: 2.5 stroke width.

Treat these as optical starting points, not universal requirements.

### 6. Masked Overflow Edges

Use CSS gradient masks to soften the edges of overflowing visual content when appropriate.

Example:

.horizontal-scroll {
  overflow-x: auto;
  mask-image: linear-gradient(
    to right,
    #000 0%,
    #000 calc(100% - 24px),
    transparent 100%
  );
}

Rules:

- Use masks to communicate additional horizontally scrollable content.
- Apply masks selectively to carousels, horizontal media strips, and similar layouts.
- Remove the trailing fade when no additional content remains in that direction.
- Introduce a leading fade only after content has moved beyond the leading edge.
- Account for right-to-left layouts.
- Keep navigation buttons and essential interactive controls outside masked regions.
- Do not obscure keyboard focus indicators, important text, or fully visible interactive elements.
- Preserve ordinary scrolling behavior when CSS masking is unsupported.

### 7. Refined Icon State Transitions

Use subtle opacity and blur transitions when switching between related icons.

Suitable examples:

- Copy icon transitioning to a confirmation checkmark.
- Play transitioning to pause.
- Bookmark transitioning between inactive and active states.

Example:

.state-icon {
  transition:
    opacity 150ms ease,
    filter 150ms ease,
    transform 150ms ease;
}

.state-icon[data-visible="false"] {
  opacity: 0;
  filter: blur(2px);
  transform: scale(0.94);
}

Rules:

- Reserve a fixed icon slot to prevent layout movement.
- Overlay incoming and outgoing icons within the same area when necessary.
- Keep blur subtle and temporary.
- Prevent duplicate visible icons during transitions.
- Update the underlying semantic state immediately.
- Never show a successful confirmation before the associated operation succeeds.
- Keep accessible labels synchronized with the real action state.
- Remove nonessential motion when prefers-reduced-motion is active.
- Avoid applying blur animations to large surfaces or every interaction.

### 8. Dark Mode Elevation

Follow the Dark Mode Surface Hierarchy rule.

- Use progressively lighter surfaces for genuinely elevated elements.
- Avoid relying exclusively on shadows against dark backgrounds.
- Preserve distinct page, card, popover, and modal surfaces.
- Use subtle borders as secondary separation where necessary.
- Maintain the established semantic surface tokens.

### 9. Modern Mobile Viewport Sizing

Do not automatically use height: 100vh for mobile full-screen layouts.

Choose the viewport unit according to the intended behavior:

- svh for stable sizing that accounts for expanded browser controls.
- dvh for sizing that follows the currently visible dynamic viewport.
- lvh for sizing based on the largest viewport configuration.

Examples:

.hero {
  min-height: 100vh;
  min-height: 100svh;
}

.app-shell {
  min-height: 100vh;
  min-height: 100dvh;
}

Rules:

- Prefer min-height over fixed height for content that needs to expand.
- Use dvh for interfaces that must adapt to changing browser chrome.
- Use svh when layout stability is more important than filling newly available space.
- Account for headers and persistent navigation when calculating available space.
- Protect fixed bottom controls using safe-area insets where appropriate.
- Verify behavior when browser toolbars expand and collapse.
- Test virtual keyboard behavior separately.
- Do not disable normal scrolling merely to enforce a full-screen appearance.

Example safe-area treatment:

.bottom-toolbar {
  padding-bottom: max(
    16px,
    env(safe-area-inset-bottom, 0px)
  );
}

### 10. Multiply Blending for Product Images

Use multiply blending selectively to integrate images with white backgrounds into light-colored surfaces.

Example:

.product-image-wrapper {
  isolation: isolate;
  background: var(--product-surface);
}

.product-image {
  mix-blend-mode: multiply;
}

Rules:

- Apply this technique to suitable isolated product photography.
- Verify that product colors remain acceptably accurate.
- Understand that multiply changes the appearance of the entire image.
- Do not treat blending as genuine background removal.
- Avoid multiply blending on dark backgrounds when it damages visibility.
- Use transparent PNG, WebP, or AVIF assets when precise subject isolation is required.
- Constrain blending using an isolated stacking context where appropriate.
- Preserve intentional white details, highlights, and branding.

### 11. Additional Optical Refinements

Apply these whenever relevant:

- Reserve space for changing labels, loading indicators, and dynamic numerical values to prevent layout shifts.
- Use font-variant-numeric: tabular-nums for frequently changing numerical displays and aligned data columns.
- Use min-width: 0 on appropriate flex and grid children to prevent unintended overflow.
- Prefer logical CSS properties for layouts supporting multiple writing directions.
- Avoid clipping keyboard focus outlines when using overflow: hidden.
- Avoid introducing unnecessary stacking contexts through blanket transforms, filters, or opacity.
- Preserve the intrinsic aspect ratio of images and media.
- Reuse semantic spacing, radius, color, and animation tokens.

### 12. Mandatory Visual Verification

Inspect the rendered interface at representative desktop, tablet, and mobile widths.

Verify:

- Nested corners maintain consistent geometric spacing.
- Borders adapt naturally to their underlying surfaces.
- Color variants retain appropriate contrast and visual relationships.
- Gradients contain no unintended color transitions.
- Icons remain balanced with adjacent text.
- Overflow masks do not conceal essential information.
- Interactive state transitions do not cause layout shifts.
- Mobile content remains visible when browser controls appear.
- Images preserve important product details.
- Keyboard navigation and reduced-motion preferences remain functional.
- New CSS features match the project's browser support requirements.

Inspect actual rendered output before declaring the implementation complete.

### Exception Policy

These techniques are conditional engineering tools, not mandatory decorative effects.

Do not introduce a technique when it damages accessibility, brand consistency, performance, browser compatibility, content accuracy, or maintainability.

Prefer a simpler implementation whenever it produces an equivalent or superior result.
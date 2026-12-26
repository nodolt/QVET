# Shape, type, colour and materials

Sections 2, 3, 7 and 9 of the [native feel skill](../SKILL.md).

## 2. Continuous corner geometry

- Understand the distinction between conventional circular corners and continuous, superellipse-like curves.
- Use continuous corners selectively when they improve the visual coherence of components.
- Maintain consistent geometry across related buttons, cards, dialogs and navigation elements.
- Account for concentric geometry when nesting rounded surfaces.
- Use CSS `border-radius` as the reliable baseline.
- Consider `corner-shape: squircle` as a progressive enhancement where browser support permits it.
- Use `@supports` to protect experimental CSS features.
- Do not introduce heavyweight dependencies solely to reproduce a corner shape.
- Avoid custom clipping that cuts off focus indicators, shadows, interactive regions or content.

Continuous corners are an available design technique, not a mandatory aesthetic.

## 3. Dynamic and accessible typography

Translate native Dynamic Type principles into a flexible web typography system.

- Define semantic typography tokens for headings, body text, labels, captions and supporting information.
- Use relative units such as `rem` and `em` where appropriate.
- Preserve the user's browser font-size preferences.
- Use responsive typography with `clamp()` when necessary, including relative units in its sizing strategy.
- Avoid viewport-only font sizing that prevents effective text enlargement.
- Use unitless line heights to maintain proportional spacing.
- Prefer flexible containers over fixed-height text containers.
- Allow content to wrap naturally at smaller viewport widths.
- Never disable browser zoom.
- Avoid hiding essential text behind ellipses.
- Verify language-specific font coverage and fallback behavior.

Test text enlargement to 200% without loss of content or functionality.

Test reflow at 320 CSS pixels, allowing exceptions for interfaces that genuinely require two-dimensional layouts.

Responsive typography must adapt to both screen dimensions and user accessibility preferences.

## 7. Adaptive semantic color systems

Do not hardcode generic white, black or gray values throughout individual components.

Create semantic design tokens for:

- Page background.
- Primary and elevated surfaces.
- Primary and secondary text.
- Muted text.
- Interactive states.
- Borders and separators.
- Accent colors.
- Success, warning and error states.
- Overlay surfaces.
- Focus indicators.

Requirements:

- Centralize theme values.
- Respect the existing brand palette.
- Adopt `prefers-color-scheme` when following the user's system preference.
- Persist explicit user theme selections when theme switching exists.
- Set the appropriate CSS `color-scheme` value for supported themes.
- Ensure native form controls and scrollbars remain consistent with the active theme.
- Handle forced-colors environments.
- Do not communicate important statuses through color alone.
- Verify contrast after transparency, overlays and background blending.

Avoid flashes of incorrect colors during initial page load or theme restoration.

Dark mode must use deliberately designed surface relationships rather than mechanical color inversion.

## 9. Contextual materials and translucent surfaces

Use translucent materials when they preserve useful background context or improve the separation of foreground controls.

Appropriate use cases:

- Floating navigation over content.
- Map controls.
- Media overlays.
- Toolbar surfaces.
- Contextual panels.
- Selected dialogs or sheets.

Implementation requirements:

- Establish a readable opaque background as the fallback.
- Use `backdrop-filter` selectively to blur or adjust underlying content.
- Introduce sufficient surface tint to maintain text readability.
- Verify contrast against both bright and dark underlying content.
- Do not assume blur automatically produces readable text.
- Apply material effects through reusable semantic tokens.
- Avoid placing numerous overlapping translucent surfaces in a single viewport.
- Reduce or remove transparency when requested by supported user preferences.
- Provide an opaque fallback for unsupported browsers.
- Profile scrolling and rendering performance on lower-powered mobile devices.
- Avoid animating large, expensive backdrop blurs without measured justification.

Use `prefers-reduced-transparency` as a progressive enhancement, not as the only accessibility safeguard.

Do not apply glassmorphism indiscriminately across an entire website.

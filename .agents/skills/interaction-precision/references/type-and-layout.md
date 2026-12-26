# Type, colour and layout

Sections 1 to 5, 8 and 9 of the [interaction precision skill](../SKILL.md).

## Goal

Apply the following principles when designing, implementing, reviewing or refining websites and web applications.

Prioritize visual accuracy, interaction responsiveness, semantic correctness and production reliability. Avoid introducing techniques without a clear functional or visual justification.

## 1. Typographic precision

### Kerning

- Preserve the kerning information built into the selected typeface.
- Understand the difference between kerning individual character pairs and adjusting overall letter spacing.
- Inspect problematic character combinations in prominent headings, logos and wordmarks.
- Use `font-kerning: normal` where appropriate.
- Avoid manually adjusting individual characters in ordinary dynamic content.

### Tracking

- Adjust `letter-spacing` according to the typeface, text size and visual context.
- Avoid applying aggressive negative tracking to every heading.
- Use relative units for intentional tracking adjustments.
- Preserve readability across different fonts, languages and viewport sizes.

### X-height

- Evaluate perceived text size rather than relying solely on the specified font size.
- Recognize that different typefaces appear larger or smaller at identical CSS sizes.
- Use `font-size-adjust` when appropriate to maintain visual consistency between primary and fallback fonts.
- Consider `@font-face` descriptors such as `size-adjust`, `ascent-override`, `descent-override` and `line-gap-override` when matching fallback font metrics.
- Measure font metrics instead of inventing adjustment values.
- Prevent noticeable layout shifts during webfont loading.

### Leading

- Use intentional, unitless `line-height` values.
- Start around 1.4-1.6 for ordinary body text and adjust according to typography and content.
- Use tighter line heights for large display headings when appropriate.
- Prevent collisions involving ascenders, descenders, diacritics and adjacent lines.
- Ensure text remains readable after user font-size and text-spacing adjustments.

### Line length

- Target approximately 50-75 characters per line for sustained reading in Latin-script body text.
- Use `max-inline-size: 65ch` as a starting point where appropriate.
- Understand that `ch` measures a font's zero glyph width, not an exact character count.
- Adjust reading width according to font, language, viewport and content type.
- Avoid stretching paragraphs across the full width of large desktop screens.

These guidelines do not require restricting data tables, code editors, dashboards or other information-dense interfaces to article-style reading widths.

## 2. Widow prevention and intelligent text composition

Avoid awkward single-word final lines and visually unbalanced multiline headings.

- Use `text-wrap: balance` for suitable short headings and introductory statements.
- Consider `text-wrap: pretty` for selected paragraphs where supported and appropriate.
- Prefer adjusting container width or copy before inserting manual line breaks.
- Avoid hardcoded `<br>` elements that break responsive layouts.
- Use nonbreaking spaces selectively for genuinely inseparable terms, such as a number and its unit.
- Do not prevent ordinary wrapping across entire sentences.
- Inspect text composition at multiple viewport widths and font settings.

Distinguish single-word final lines from typographic widows in paginated documents.

The CSS `widows` property controls fragmentation across pages or columns. It does not solve ordinary headline wrapping.

## 3. Optical alignment

Do not rely exclusively on mathematically centered bounding boxes.

- Account for perceived visual mass, asymmetry and whitespace within icons.
- Optically center play triangles, directional arrows and other asymmetric symbols.
- Align adjacent typography using baselines where appropriate.
- Normalize icons to a consistent coordinate system before applying optical corrections.
- Inspect the visible glyph rather than only its SVG viewBox.
- Maintain consistent outer component dimensions and interactive areas.
- Apply small local optical corrections through transforms or established component tokens.
- Avoid arbitrary offsets throughout the layout.

When geometric alignment looks visually incorrect, prioritize optical balance without breaking the underlying layout system.

## 4. Tabular numerals and dynamic data stability

Use `font-variant-numeric: tabular-nums` when aligning changing numerical values.

Suitable examples:

- Financial balances.
- Timers.
- Prices.
- Analytics dashboards.
- Tables.
- Counters.
- Live operational metrics.

Requirements:

- Align comparable numeric columns consistently.
- Preserve decimal alignment when it improves comparison.
- Keep labels, units and currency symbols stable during numerical updates.
- Use locale-aware number formatting.
- Reserve sufficient width for expected digit-count changes.
- Handle zero, negative values, large numbers and missing values correctly.
- Do not substitute monospace typography for the entire interface solely to align numbers.

Verify that the selected typeface supports tabular numerals.

## 5. Layout stability and cumulative layout shift

Prevent unexpected movement of content during loading, interaction and state updates.

- Specify image and video dimensions or reliable aspect ratios.
- Reserve appropriate space for asynchronous content.
- Make skeleton placeholders match the expected final component geometry.
- Prevent late-loading fonts from significantly changing line breaks and component heights.
- Avoid moving navigation, buttons or other interactive targets while users attempt to interact.
- Preserve consistent component dimensions across loading, success and error states where possible.
- Account for scrollbar appearance and disappearance.
- Consider `scrollbar-gutter: stable` when classic scrollbars otherwise cause unwanted movement.
- Avoid inserting unexpected content above the user's current reading position.
- Preserve scroll position during ordinary data refreshes.

For visual-only movement, prefer `transform` and `opacity` over properties that repeatedly recalculate layout when appropriate.

Target a Cumulative Layout Shift score of 0.1 or lower at the 75th percentile of real-user page loads, evaluated separately for mobile and desktop where data is available.

Do not optimize exclusively for the CLS metric. User-triggered shifts excluded from the metric still deserve investigation if they disrupt interaction.

## 8. Perceptually consistent colors using OKLCH

Consider OKLCH when defining or maintaining a semantic color system.

- Use lightness to manage perceived brightness.
- Use chroma to manage color intensity.
- Use hue to maintain intentional color relationships.
- Define cohesive surface, accent and status palettes.
- Preserve brand colors when deriving interaction states and supporting shades.
- Avoid generating theme colors through arbitrary opacity changes.
- Check whether generated colors fit the intended display gamut.
- Account for browser and device support when using newer color capabilities.
- Use appropriate fallbacks where legacy support is required.

Equal OKLCH lightness provides approximate perceptual consistency, not guaranteed identical appearance or accessibility contrast.

Measure actual foreground-background contrast independently.

Do not convert an established working color system merely because OKLCH exists.

## 9. Safe areas and touch interaction

Account for physical and browser-controlled screen boundaries.

- Use `env(safe-area-inset-top)` and related inset values when appropriate.
- Protect fixed navigation, bottom controls, sheets and fullscreen media.
- Distinguish safe-area insets from changes caused by browser toolbars and virtual keyboards.
- Test content with mobile keyboards open.
- Use dynamic viewport units where the visible viewport height matters.
- Avoid positioning essential controls behind home indicators, notches or browser UI.
- Preserve sufficiently large interaction targets independent of icon size.
- Aim for approximately 44px touch targets for frequent mobile actions where practical.
- Maintain compliant target sizing and spacing elsewhere.
- Preserve scrolling, text selection and browser gestures.

Do not apply excessive safe-area padding repeatedly to nested components.

Assign responsibility for device insets at the appropriate layout boundary.

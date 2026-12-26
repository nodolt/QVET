# Optical precision and states

Geometry, wrapping, numerals, loading and feedback for a page that already works. Part of the [anti-slop skill](../SKILL.md).

## Concentric corners

Use proportional corner radii for nested rounded surfaces.

For uniformly inset concentric surfaces:

```text
innerRadius = max(0, outerRadius - inset)
```

Example:

- Outer radius: 20px
- Inset: 6px
- Inner radius: 14px

Calculate the actual visual inset, including relevant border thickness.

Illustrative CSS:

```css
.outer-panel {
  --radius: 20px;
  --inset: 6px;
  border-radius: var(--radius);
  padding: var(--inset);
}

.inner-panel {
  border-radius: max(0px, calc(var(--radius) - var(--inset)));
}
```

This relationship applies to nested surfaces intended to share a concentric corner geometry.

Do not apply it blindly to unrelated buttons, pill-shaped elements, asymmetrical spacing, or components containing independent corner shapes.

## Contrast

Establish text hierarchy using an intentional combination of:

- Font size.
- Font weight.
- Spacing.
- Position.
- Color.
- Surface context.

Do not create hierarchy by making secondary text excessively faint.

The WCAG AA contrast targets are under [Colour](surface.md#colour). Test actual foreground and composited background colors.

Check readability in:

- Light and dark themes.
- Hover and selected states.
- Transparent overlays.
- Gradient backgrounds.
- Small text.
- Dense tables.
- Error and success states.

Do not treat a mathematically passing contrast ratio as a guarantee of excellent readability.

Thin typefaces and small, antialiased icons often require additional visual contrast.

## Headline wrapping

Avoid awkward line breaks, isolated final words, and accidental separation of meaningful phrases.

Use modern CSS where appropriate:

```css
.section-heading {
  text-wrap: balance;
}

.editorial-copy {
  text-wrap: pretty;
}
```

Apply balanced wrapping selectively to short headings.

For important marketing headlines:

- Inspect mobile, tablet, and desktop widths.
- Preserve meaningful phrases.
- Avoid single-word final lines when visually awkward.
- Keep headline width aligned with the composition.
- Avoid hardcoded line breaks that fail at other viewport sizes.
- Test with real content and translated text where applicable.

Do not apply balance to every paragraph or large content collection.

Allow normal wrapping as the fallback in unsupported browsers.

## Optical alignment

Mathematical centering does not always produce perceptual centering.

Evaluate the visible shape and mass of each element, not merely its bounding rectangle.

Inspect:

- Play icons inside circular buttons.
- Directional arrows.
- Text aligned with icons.
- Circular and rectangular shapes.
- Typography baselines.
- Oversized punctuation.
- Asymmetric brand marks.

Use small optical corrections when required, often around 1-2px at ordinary interface sizes.

Example:

A right-facing triangular play icon might require a small rightward adjustment to appear visually centered inside a circle.

Optical corrections should affect the visual representation without misaligning the layout or interactive hit area.

Establish corrections at the component level rather than scattering arbitrary margins throughout the codebase.

Do not add offsets without inspecting the specific rendered element.

## Numerals

Use tabular numeral glyphs for values that update frequently or require aligned comparison.

Appropriate applications:

- Financial dashboards.
- Prices.
- Timers.
- Analytics.
- Live telemetry.
- Trading interfaces.
- Tables.
- Progress counters.
- Percentage changes.

.metric-value,

```css
.numeric-cell {
  font-variant-numeric: tabular-nums lining-nums;
}

.numeric-cell {
  text-align: end;
}
```

Verify that the selected typeface supports the required OpenType features.

Tabular figures stabilize individual digit widths, not the total width of numbers with different digit counts.

Reserve appropriate space when the total displayed value changes length.

Use consistent locale-aware number formatting, meaningful precision, currency representation, units, and decimal alignment.

Use proportional numerals for editorial typography when fixed-width digits provide no functional benefit.

## Loading states

- Provide appropriate loading feedback for genuine asynchronous operations.
- Match skeletons to the approximate geometry of incoming content.
- Reserve layout space to prevent unexpected shifts.
- Avoid decorative shimmer on every loading surface.
- Do not introduce skeletons on immediately available static content.

Design asynchronous components across all meaningful states:

- Initial loading.
- Background refresh.
- Successful result.
- Empty result.
- Partial result.
- Error.
- Offline or disconnected.
- Retry.
- Disabled, when appropriate.

Select loading feedback based on the operation.

Skeletons: Use when the approximate content structure is known.

Spinners: Use for compact operations without useful measurable progress.

Progress indicators: Use when real progress is available.

Preserve existing content during background refresh when safe.

Prevent loading-to-content transitions from causing unexpected layout shifts or moving active controls.

Do not implement fake progress or unnecessarily persistent shimmer effects.

## Feedback

Animation should acknowledge a meaningful interaction or state transition.

Examples:

- Add-to-cart confirmation.
- Successful saving.
- Copy-to-clipboard confirmation.
- Selected-state changes.
- File upload completion.
- Validation feedback.
- Reordering.

Keep control dimensions stable when changing labels or icons between states.

Do not animate an action as successful before it actually succeeds, unless a safely reversible optimistic update is implemented.

Distinguish processing, successful completion, and failure.

Respect reduced-motion preferences.

Do not add celebration effects to frequent routine interactions.

## Geometry audit

Inspect the interface for inconsistent relationships between:

- Parent and child padding.
- Container and component radii.
- Icon and text baselines.
- Button heights.
- Border widths.
- Grid columns.
- Text alignment.
- Gaps between repeated elements.

Prefer coherent mathematical relationships, followed by restrained optical corrections.

Perform the audit on the rendered interface, not only in source code.

## Stress testing with real content

Do not evaluate design quality exclusively with ideal placeholder content.

Test with:

- Very long headings.
- Long user names.
- Large numerical values.
- Negative and zero values.
- Missing images.
- Empty data.
- Loading data.
- Different currencies and locales.
- Narrow mobile layouts.
- Browser zoom.
- Increased user font sizes.

The design must remain coherent when real data differs from the developer's preferred examples.

Avoid hiding important information merely to preserve an ideal layout.

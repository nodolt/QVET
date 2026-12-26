## Production-Ready Design Polish and Release Audit

### Core Objective

Before completing any frontend implementation, perform a deliberate refinement pass that eliminates visual inconsistencies, accessibility defects, responsive layout problems, and unfinished production details.

### 1. Minimize Unnecessary Alignment Axes

- Establish deliberate alignment guides for each section.
- Align related headings, paragraphs, icons, buttons, and media against shared visual edges.
- Eliminate arbitrary horizontal offsets and inconsistent indentation.
- Align peer components using consistent grids and spacing tokens.
- Introduce additional alignment axes only when required by information hierarchy or component structure.
- Evaluate optical alignment rather than relying exclusively on mathematical alignment.

### 2. Complete Website Metadata

Every public-facing page must have appropriate production metadata.

Verify:

- Descriptive page title.
- Accurate meta description.
- Favicon and application icons.
- Canonical URL where applicable.
- Open Graph title, description, type, URL, and image.
- Social sharing image alternative text.
- Relevant social platform card metadata.

Rules:

- Remove framework-default metadata such as "Create Next App".
- Generate a brand-specific social preview image.
- Use 1200 by 630 pixels as a practical starting point for landscape social previews.
- Keep important preview content inside a safe central area.
- Use publicly accessible production image URLs.
- Verify metadata in the initial HTML response.
- Prevent private data, internal URLs, and authentication information from appearing in public metadata.
- Inspect actual link previews before release.
- Do not assume search engines or social platforms will reproduce supplied metadata exactly.

### 3. Animation Performance

Target smooth, responsive motion rather than accepting 24 frames per second as sufficient for interactive interfaces.

- Target approximately 60fps on typical 60Hz devices where practical.
- Treat 16.7ms as the approximate total frame budget at 60Hz, not a dedicated JavaScript budget.
- Prefer transform and opacity for suitable animations.
- Avoid repeated layout recalculation during animations.
- Avoid unnecessary animations of large blurs, shadows, filters, and layout-affecting properties.
- Do not apply will-change indiscriminately.
- Profile animation bottlenecks using browser performance tools.
- Test on representative mobile devices and constrained hardware.
- Simplify or remove decorative effects that consistently degrade responsiveness.
- Respect prefers-reduced-motion.

### 4. Consistent Color Foundations

- Build related neutral and brand-color scales using coherent hue relationships.
- Avoid mixing blue-gray, green-gray, warm-gray, and neutral-gray tokens accidentally.
- Use the existing semantic color system.
- Use OKLCH where useful for controlled palette construction.
- Preserve intentional semantic differences between success, warning, error, and informational states.
- Do not force every interface color into one hue.
- Verify contrast after adjusting color relationships.

### 5. Prevent Awkward Button Label Wrapping

- Prefer concise, action-oriented button labels.
- Keep compact button labels on one line when sufficient space exists.
- Allow button groups to wrap or stack at narrow breakpoints.
- Preserve button padding and adequate interaction areas.
- Avoid fixed button widths that break under localization or text enlargement.
- Never truncate essential action labels.
- Test long translations and narrow mobile widths.

Example:

.button {
  white-space: nowrap;
}

.button-group {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-3);
}

Apply nowrap conditionally. Permit intentional wrapping when required to preserve readable, accessible content.

### 6. Use Eased Opacity Gradients

For image scrims and blends into adjacent surfaces, prefer smooth opacity curves when linear fades create visible boundaries.

Example:

.image-scrim {
  background: linear-gradient(
    to bottom,
    rgb(0 0 0 / 0.72) 0%,
    rgb(0 0 0 / 0.61) 25%,
    rgb(0 0 0 / 0.36) 50%,
    rgb(0 0 0 / 0.11) 75%,
    rgb(0 0 0 / 0) 100%
  );
}

Rules:

- Use multiple gradient stops to approximate eased opacity transitions.
- Avoid abrupt boundaries between an image and its overlay.
- Preserve sufficient text contrast throughout the gradient.
- Account for changes in the underlying image.
- Do not confuse eased opacity distribution with perceptual color-space interpolation. These solve different problems.
- Avoid decorative gradients where no visual or functional purpose exists.

### 7. Slashed Zeros and Technical Typography

Use unambiguous character rendering for technical information.

Suitable contexts:

- Access codes.
- API identifiers.
- Transaction IDs.
- Serial numbers.
- Source code.
- Technical reference values.

Example:

.technical-value {
  font-variant-numeric: slashed-zero tabular-nums;
}

Rules:

- Select fonts that support the required OpenType features.
- Distinguish zero from uppercase O.
- Verify distinctions between uppercase I, lowercase l, and the digit 1.
- Preserve the original textual value.
- Never substitute Unicode characters solely to imitate alternate numeric glyphs.

### 8. Composite Opacity for Overlapping Elements

When multiple overlapping elements must fade together, apply opacity to their shared parent rather than each individual child.

Example:

.avatar-group {
  opacity: 0.55;
}

Rules:

- Preserve the internal overlap order of grouped avatars, illustrations, and layered graphics.
- Fade the composed group as a single visual unit.
- Avoid independently fading overlapping children when it reveals unintended layers behind them.
- Do not apply group opacity to essential text or controls without verifying contrast.
- Remember that opacity creates a stacking context when below 1.
- Preserve correct interaction and accessibility behavior during transitions.

### 9. Preserve Alignment During Selection States

Active navigation items, hover highlights, and selected rows must not shift their content.

- Maintain identical padding, icon positions, text alignment, and row geometry across interaction states.
- Extend highlight backgrounds outward when appropriate.
- Use backgrounds, pseudo-elements, outlines, or inset shadows instead of changing dimensions.
- Avoid adding borders that alter component size.
- Preserve the actual interactive hit area.
- Prevent clipping of highlights and focus indicators.
- Keep selected-state styling distinct from keyboard focus styling.

### 10. Respect the Existing Design System

Before creating or modifying an interface:

- Inspect existing design tokens and component implementations.
- Identify established typography, color, spacing, border, radius, and shadow conventions.
- Reuse existing components whenever they satisfy the required functionality.
- Extend the design system instead of introducing competing component styles.
- Maintain semantic status colors.
- Preserve existing responsive conventions.
- Do not introduce a new UI library or dependency solely for minor visual changes.
- Avoid one-off hardcoded values when reusable tokens already exist.

Adapt the existing system before creating another system.

### 11. Preserve Visible Keyboard Focus

Never remove keyboard focus indicators without providing a clearly visible replacement.

Example:

:focus-visible {
  outline: 2px solid var(--focus-color);
  outline-offset: 3px;
}

Rules:

- Verify that focus indicators remain visible on every relevant background.
- Do not use outline: none as a blanket reset.
- Avoid clipping focus outlines inside scrolling or rounded containers.
- Maintain logical keyboard navigation order.
- Ensure keyboard focus returns to the appropriate control after closing dialogs.
- Verify focus visibility during hover, selected, and active states.
- Test keyboard navigation manually.

### 12. Eliminate Unintentional Horizontal Overflow

- Inspect the root document for accidental horizontal scrolling.
- Check layouts down to 320 CSS pixels where applicable.
- Use min-width: 0 on appropriate flex and grid children.
- Allow long URLs and unbroken strings to wrap.
- Use responsive media dimensions.
- Review fixed-width elements, negative margins, oversized decorations, and absolute positioning.
- Do not conceal unresolved layout defects with blanket overflow-x: hidden.
- Confine intentional horizontal scrolling to appropriate local containers such as tables and carousels.
- Preserve access to all meaningful content.

Example:

.flex-child {
  min-width: 0;
}

.long-text {
  overflow-wrap: anywhere;
}

### 13. Maintain Legibility at Small Text Sizes

- Avoid thin font weights for small labels, captions, form instructions, and secondary text.
- Prefer regular or medium weights where small glyphs lose definition.
- Maintain sufficient foreground contrast.
- Use appropriate line height and letter spacing.
- Avoid excessive reductions in font size to fit content.
- Verify readability at actual rendered dimensions.
- Account for differences in font rendering across operating systems.
- Preserve user-controlled text enlargement.

### 14. Communicate Urgency and Status Explicitly

Never rely exclusively on color to communicate important status information.

Use explicit text labels such as:

- Past due.
- Payment failed.
- Connection lost.
- Action required.
- Verification pending.

Rules:

- Pair semantic colors with visible text or meaningful symbols.
- Make critical status information understandable without color.
- Use accessible status announcements for important dynamic changes.
- Avoid fabricated urgency, artificial scarcity, and misleading status labels.
- Reflect genuine application state rather than decorative indicators.

### 15. Stable Full-Screen Mobile Sections

Follow the Modern Mobile Viewport Sizing rule.

- Prefer min-height: 100svh for stable full-screen marketing heroes.
- Use dvh when an application interface needs to follow the dynamic viewport.
- Verify browser toolbar transitions.
- Test safe-area insets and virtual keyboard behavior separately.
- Avoid layout jumps when mobile browser chrome changes visibility.

### 16. Surface-Aware Shadow Colors

Avoid blindly applying neutral gray shadows over strongly colored surfaces.

Example:

.colored-card {
  box-shadow:
    0 4px 12px oklch(35% 0.10 45 / 0.18),
    0 1px 3px oklch(30% 0.08 45 / 0.12);
}

Rules:

- Consider the underlying surface hue when selecting shadow colors.
- Prefer darker, restrained versions of relevant surface colors when visually appropriate.
- Keep tinted shadows subtle.
- Use multiple shadow layers only when they provide meaningful depth.
- Maintain consistent lighting direction across related components.
- Avoid neon glows and unnecessarily strong colored shadows.
- Preserve lightness-based elevation in dark mode.

### 17. Hanging Punctuation and Optical Margins

For large editorial quotations, align the text body independently from opening quotation marks when appropriate.

Example:

.editorial-quote {
  hanging-punctuation: first;
}

Rules:

- Use hanging punctuation as a progressive enhancement.
- Provide a visually acceptable fallback for unsupported browsers.
- Preserve semantic quotation markup.
- Avoid clipping quotation marks at container edges.
- Do not introduce arbitrary negative margins into ordinary paragraphs.
- Account for font-specific glyph widths and writing direction.

### 18. Mandatory Pre-Release Audit

Before marking frontend work complete:

1. Run the existing build, lint, and relevant tests.
2. Inspect rendered screenshots at representative viewport widths.
3. Test long text, empty states, loading states, and error states.
4. Verify hover, active, focus, selected, and disabled states.
5. Inspect keyboard navigation and reduced-motion behavior.
6. Verify the absence of unintended document-level horizontal overflow.
7. Inspect animation performance where motion is used.
8. Verify typography, color consistency, alignment, and spacing.
9. Validate production metadata and public link previews.
10. Check that existing application functionality remains intact.

Perform targeted refinements rather than redesigning unrelated sections.

Never claim a check passed unless it was actually performed.

Report unresolved defects and limitations explicitly.

### Exception Policy

Visual polish must not override accessibility, functionality, brand identity, browser compatibility, localization, or maintainability.

Use contextual judgment rather than mechanically applying every technique to every component.
### Dark Mode Surface Hierarchy

Create visual depth through progressive surface lightness.

Rules:

- Use the darkest neutral surface for the main page background.
- Use slightly lighter surfaces for cards, panels, and other elevated containers.
- Use progressively lighter surfaces for floating elements, including dropdowns, popovers, dialogs, and modals.
- Maintain consistent surface colors for components at equivalent elevation levels.
- Define reusable semantic design tokens for each elevation level instead of hardcoding component colors individually.
- Preserve the existing brand palette while adjusting surface lightness.
- Use subtle borders and shadows as secondary depth indicators rather than relying on them exclusively.
- Avoid excessive brightness differences, heavy shadows, decorative glows, and unnecessary gradients.
- Dim underlying content when a modal requires focused attention.
- Maintain accessible contrast for text, icons, controls, and interactive states.

Validation:

- Foreground and background layers must remain visually distinguishable.
- Overlapping components must communicate their spatial hierarchy immediately.
- Components at equivalent elevation levels must remain visually consistent.
- Verify the resulting hierarchy across desktop and mobile layouts.

Scope:

Apply progressive surface lightness to dark-mode elevation.
Do not blindly apply this principle to light mode, brand
accent colors, or components that intentionally represent
recessed surfaces.
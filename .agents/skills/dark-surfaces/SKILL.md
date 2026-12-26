---
name: dark-surfaces
description: Set dark-mode elevation with progressively lighter surfaces and semantic tokens.
metadata:
  group: design
---

# Dark surfaces

Create depth in dark mode through progressively lighter surfaces.

## Use it when

- You set or fix dark-mode backgrounds, cards, popovers, dialogs or their tokens.
- Do not blindly apply this principle to light mode, brand accent colors, or components that intentionally represent recessed surfaces.

## Steps

1. Use the darkest neutral surface for the main page background.
2. Use slightly lighter surfaces for cards, panels, and other elevated containers.
3. Use progressively lighter surfaces for floating elements, including dropdowns, popovers, dialogs, and modals.
4. Define reusable semantic design tokens for each elevation level instead of hardcoding component colors individually.
5. Dim underlying content when a modal requires focused attention.

## Firm rules

- Maintain consistent surface colors for components at equivalent elevation levels.
- Preserve the existing brand palette while adjusting surface lightness.
- Use subtle borders and shadows as secondary depth indicators rather than relying on them exclusively.
- Avoid excessive brightness differences, heavy shadows, decorative glows, and unnecessary gradients.
- Maintain accessible contrast for text, icons, controls, and interactive states.

## Final check

- [ ] Foreground and background layers must remain visually distinguishable.
- [ ] Overlapping components must communicate their spatial hierarchy immediately.
- [ ] Components at equivalent elevation levels must remain visually consistent.
- [ ] Verify the resulting hierarchy across desktop and mobile layouts.

Related: [CSS craft](../css-craft/SKILL.md) for alpha borders and OKLCH, [native feel](../native-feel/SKILL.md) for theme behaviour.

Origin: the owner's note "Dark Mode Surface Hierarchy", 2026-12-26. It names no author, source or licence.

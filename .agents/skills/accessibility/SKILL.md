---
name: accessibility
description: "Start here for accessibility: check or fix a page, form, dialog, chart or media against WCAG 2.2 AA with keyboard, screen reader, contrast, zoom and reduced motion."
metadata:
  group: ux
---

# Accessibility

Find real barriers in the rendered page, fix them in the source and prove the fix. The detailed criteria and code patterns are in the [library reference](../../library/addyosmani-web-quality/accessibility/SKILL.md).

## Use it when

- Someone asks for accessibility, WCAG, keyboard, screen reader or contrast work.
- You build a form, dialog, menu, tab set, drag control, chart, media player or live message.
- For the last visual pass, use [design polish](../design-polish/SKILL.md). For a full release check, use [website QA](../website-qa/SKILL.md).

## Steps

1. Name the page, the task and the widths. Render it with real content.
2. Use the whole task with the keyboard only. Note focus order, visible focus, traps, hidden focus and what happens on Escape.
3. Inspect the accessibility tree: one `h1`, landmarks, names, roles, states, labels and errors.
4. Check contrast on the final composited colours, 200% zoom, 320px reflow, reduced motion and high contrast mode.
5. Open the library reference for the criteria that apply. Its [code patterns](../../library/addyosmani-web-quality/accessibility/references/A11Y-PATTERNS.md) cover dialogs, forms, errors, tabs, live regions and dragging. Its [WCAG list](../../library/addyosmani-web-quality/accessibility/references/WCAG.md) covers every criterion.
6. Fix the source, starting with what blocks the task. Prefer a native element to ARIA.
7. Repeat the same check, and add a browser test for behaviour that could break again.

## Firm rules

- Every function works with a keyboard and with a single pointer without dragging.
- Text contrast is 4.5:1, large text 3:1, and essential graphics, UI boundaries and focus 3:1. Colour is never the only signal.
- Targets are at least 24x24 CSS pixels, and about 44x44 for touch.
- Every input has a visible label. Errors name the field and the fix, and are announced.
- An automated score is not proof of conformance. Report what was tested by hand.
- Use the browser tools already in the repo. Installing axe, Lighthouse or another package needs approval.

## Final check

- [ ] The main task was completed by keyboard, and focus was always visible.
- [ ] Names, roles, states, errors and live messages are in the accessibility tree.
- [ ] Contrast, zoom, reflow and reduced motion were checked on the rendered page.
- [ ] The report lists each issue, its criterion, the fix and anything not tested, such as a real screen reader.

Related: [web design guidelines](../web-design-guidelines/SKILL.md) for a code review against an interface checklist, and [data visualization](../data-visualization/SKILL.md) for charts.

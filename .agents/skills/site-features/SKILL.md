---
name: site-features
description: "Add site features properly: theme, search, consent, forms, copy buttons, print and undo."
metadata:
  group: frontend
---

# Site features

Add small site features only for a real need, and finish them properly.

## Use it when

- You add or repair a theme switch, search, consent, mobile menu, forms, copy buttons, print, sticky header or support widget.
- To check a whole site, start with [website QA](../website-qa/SKILL.md).

## Steps

1. State the user problem. If there is none, leave the feature out.
2. Read its section in the rules and prefer native HTML.
3. Define idle, pending, success, recoverable failure, unrecoverable failure and cancellation.
4. Choose where state lives: URL, session or saved preference, by purpose and sensitivity.
5. Place it with every other sticky or floating element so they never collide.
6. Test keyboard, touch, zoom, reduced motion, screen reader messages, narrow screens and themes.

## Firm rules

- Success shows only after the real operation succeeds. That includes copy buttons.
- Consent scripts wait for consent, and rejecting is as easy as accepting. A banner is not proof of compliance.
- Never discard form data before success. Tie errors to fields, and never use colour alone.
- Prefer undo to confirmation for cheap, reversible actions. Name the action, not Yes and No.
- Never log, send or store passwords through a visibility toggle, or read the clipboard needlessly.
- No personal data in UTM parameters, and no campaign parameters on internal links.
- Updated dates come from real revisions, not deployments.
- Private search results are authorised on the server.
- Keep price, restrictions and key facts out of collapsed sections.

## Final check

- [ ] It solves a real problem and works with every relevant input.
- [ ] Failure, timeout and recovery are handled.
- [ ] Sticky headers, banners, toasts, dialogs, keyboards and safe areas do not overlap.
- [ ] It fits the design system and costs little.

## Read more

[All rules](references/rules.md): theme, consent, search, back to top, mobile menu, loading, states, scroll progress, clipboard, print, sticky header, skip link, password, attribution, form success and errors, undo, freshness, disclosure, support, collisions, persistence and access.

Related: [ux behavior](../ux-behavior/SKILL.md), [native feel](../native-feel/SKILL.md).

Origin: the owner's note "Functional Website Polish and UX Completeness", 2026-12-26. It names no author, source or licence.

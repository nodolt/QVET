---
name: website-qa
description: "Start here to check a whole site before release: links, forms, states, overflow and real outcomes."
metadata:
  group: qa
---

# Website QA

Prove that a site works, not only that it looks finished. This is the starting skill for release checks.

## Use it when

- A substantial website change is ready for review.
- For the visual pass use [design polish](../design-polish/SKILL.md). For search use [technical SEO](../technical-seo/SKILL.md). For trust boundaries use [security hardening](../security-hardening/SKILL.md).

## Steps

1. Record the baseline: tests, routes and known issues.
2. Run the production build and open the real app.
3. Walk the site checks: overflow, links, mobile menu, titles, metadata, footer, 404, images, controls, feedback, placeholders, dead ends, contact links.
4. Test at 320, 360, 390, 430, 768, 1024, 1280 and 1440px, and just before and after each breakpoint.
5. Test outcomes: data survives a reload, an export has the right contents, a deep link works after a hard refresh.
6. Break async work: slow, failed, timed out, repeated and expired sessions.
7. Fix by severity, add focused regression tests, and recheck shared parts.
8. Report with evidence.

## Firm rules

- Page overflow, `scrollWidth - clientWidth`, is at most 1px, also with menus and dialogs open.
- `href="#"`, an empty `href` and `javascript:void(0)` are not finished links. Never invent a URL, address, phone number or policy.
- Hiding a control is not authorisation, and `noindex` is not access control.
- Unknown routes return a real 404 where the architecture allows. Do not send them all to the homepage.
- Never lazy-load the LCP image or block browser zoom.
- Never make real payments, send real messages or destroy data to test.
- Never silence errors, or report an unrun test as passed.
- P0: security, data loss, broken critical transactions. P1: broken main workflows, navigation or mobile. P2: important secondary defects. P3: cosmetic.

## Final check

- [ ] Requested functions work, and changed controls do what they say.
- [ ] Success, error, empty and loading states exist and cannot get stuck.
- [ ] Existing behaviour and access are intact.
- [ ] The report lists routes, widths, tests run, results, known issues and what could not be verified.

## Read more

- [Site checks](references/checks.md): sections 1 to 20.
- [Testing, severity and reporting](references/testing.md): sections 21 to 31 and the definition of done.

Related: [site features](../site-features/SKILL.md), [ui stress test](../ui-stress-test/SKILL.md), [e2e-tester](../e2e-tester/SKILL.md).

Origin: the owner's note "Production Readiness, Functional Integrity, and Website QA", 2026-12-26. It names no author, source or licence.

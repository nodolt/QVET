---
name: ui-stress-test
description: Try to break a UI with hostile content, rapid input, mobile browsers and a strict motion review.
metadata:
  group: qa
---

# UI stress test

Try to break an interface with hostile content, fast hands and real devices, and judge every animation strictly.

## Use it when

- A component looks right with ideal data and needs proof.
- For full site checks, use [website QA](../website-qa/SKILL.md).

## Steps

1. Audit motion first. Remove effects that delay routine work.
2. Feed the component the hostile content list: long names, unbroken strings, odd Unicode, right-to-left text, translations, missing values and images, zero records, huge data, extreme numbers.
3. Break the conditions: slow or cut network, expired login, rapid repeated input.
4. Open, close, reverse and navigate mid-animation.
5. Test touch and pointer separately, on real mobile browsers where available.
6. Review each remaining animation for purpose, duration, easing, direction, interruption, access, response and cost.
7. Report component locations with a proposed correction.

## Firm rules

- Prefer interaction quality to animation quantity.
- Transitions continue from the current visual state and never lock input.
- Gestures need a non-gesture alternative for essential actions.
- Controls must not move while someone is using them. Loading and loaded sizes match.
- Do not claim smooth performance without measuring it.
- Turn a repeated correction into a narrow rule, and update shared instructions only when authorised.
- For an open design question, compare a few truly different prototypes and choose one.

## Final check

- [ ] The interface stays usable, not only intact, under every hostile case.
- [ ] Layout shift was checked in the browser.
- [ ] Safe areas, virtual keyboard, zoom and scrolling behave on mobile.
- [ ] Unneeded or disruptive motion is gone.

## Read more

[All rules](references/rules.md): motion audit, interruption, choreography, gestures, mobile, performance, hostile content, stability, motion review, prototyping, preferences and references.

Related: [motion design](../motion-design/SKILL.md), [anti-slop](../anti-slop/SKILL.md).

Origin: the owner's note "Advanced Design Engineering and UI Stress Testing", 2026-12-26. It names no author, source or licence.

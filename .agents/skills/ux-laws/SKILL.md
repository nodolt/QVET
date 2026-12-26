---
name: ux-laws
description: "Start here for UX decisions about a flow, form, menu, onboarding or default: decision load, grouping, emphasis, memory, progress, conflicting UX laws and ethical choices."
metadata:
  group: ux
---

# UX laws

Use perception, attention, memory and decision-making to choose between designs. This is the starting skill for UX.

## Use it when

- You design or question a flow, form, menu or page structure.
- A screen feels noisy, everything shouts, onboarding is ignored, or a default needs choosing.
- For how one component behaves, use [UX behaviour](../ux-behavior/SKILL.md).

## Steps

1. Name the user's task, and what they must decide and remember.
2. Rank information: main goal, most important facts, support, optional detail, next actions. Put frequent actions first by real value, frequency and error cost.
3. Set an emphasis budget: one dominant point per decision area.
4. Check that proximity, similarity, containment, alignment and connection tell the same story. Look without colour.
5. Keep needed context, labels and past choices visible.
6. Apply the laws that fit. When two conflict, use the resolutions in the [decision rules](references/decisions.md).
7. Teach in context. Empty states lead to the first task, and tours are optional.
8. Choose defaults in the user's interest, and say what is preselected.
9. Check both gulfs: can people tell what to do, and what happened? Give every meaningful action a full loop: intent, action, consequence, acknowledgement, processing, result, recovery.
10. Compare total effort with the current design, not the number of visible items. Validate with completion, errors, time, resumption and usability tests.

## Firm rules

- Laws are heuristics. Observed behaviour and task outcomes decide.
- Never cap menus or options at seven. For things people must hold in mind, start with three to five chunks. Do not assume an 80/20 split without evidence.
- Touch targets are at least 44x44 CSS pixels where practical.
- Feedback within 100 ms, INP 200 ms or less at the 75th percentile, and no fake waits.
- Spacing starting points: icon to label 6-8px, label to content 8-12px, related groups 16-24px, independent groups 32px or more.
- Never hide safety, price, permission or contract information in a disclosure. Do not remove rare but essential safety, access or recovery controls.
- Never obscure cancellation, invent scarcity, countdowns, streaks, scores, unfinished tasks or progress, manipulate consent, or hide costs.
- Never preselect optional purchases, hidden fees or needless consent. Prefer private and least-privilege settings.
- One-time codes: text input with `inputmode="numeric"` and `autocomplete="one-time-code"`, and allow paste.
- Keep labels after a field has a value. Connector lines must show a real relationship.
- Dense professional views may stay dense when density helps comparison.
- Forgive input at the human edge. Keep contracts, databases and security strict.

## Final check

- [ ] The ten-step verification was followed, including mistakes and recovery.
- [ ] The eye lands on the most important thing first.
- [ ] Labels keep their promise at the destination, and one action has one name.
- [ ] Work can be left and resumed. The end state says what succeeded, what is pending and what comes next.
- [ ] Mobile, keyboard and touch work.
- [ ] No technique adds effort, hides information or limits choice. Task effort, access, predictability and control are no worse than before.

## Read more

- [Decision and effort laws](references/laws.md): aesthetic-usability, Hick, Fitts, Jakob, Miller, Doherty, Tesler, Postel, Occam, Pareto and Parkinson.
- [Perception and grouping](references/perception.md): proximity, similarity, region, connectedness, Prägnanz, hierarchy, Von Restorff and serial position.
- [Memory, progress and choice](references/journey.md): disclosure, recognition, unfinished tasks, goal gradient, peak-end, defaults and feedback loops.
- [Decision rules](references/decisions.md): conflicts, information scent, gulfs, cognitive debt, total cost, ethics and verification.

Origin: two of the owner's notes, 2026-12-26: "Foundational UX Laws and Cognitive Decision Engineering" and "Cognitive Psychology and Visual Perception Engineering". They name no author, source or licence.

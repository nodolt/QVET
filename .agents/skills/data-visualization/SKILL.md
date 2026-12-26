---
name: data-visualization
description: "Start here for charts, maps, dashboards, timelines and diagrams of data: choose the form, then build, review, test or export it with real or labelled data."
metadata:
  group: frontend
---

# Data visualization

Open the right part of the [visualization pack](../../library/openai-plugins/build-web-data-visualization/skills/data-visualization/SKILL.md) and apply QVET's rules to it.

## Use it when

- You choose, build, review, test or export a chart, map, dashboard, timeline, graph or data story.
- To judge whether a page needs a dashboard or diagram at all, start with [anti-slop](../anti-slop/SKILL.md).

## Steps

1. Write the question the visual must answer, the data source, its units and its maturity: measured, simulated or illustrative.
2. Open the pack's data-visualization skill. It names the task, the data shape and the one or two specialist skills to read next.
3. Prefer the simplest form that answers the question. A sentence or table may be enough.
4. Look at the libraries and chart code already in the repo before choosing a renderer.
5. Build it with direct labels, units, a source, a mobile layout, keyboard access, and loading, empty, stale and error states.
6. Check it with [accessibility](../accessibility/SKILL.md), and check the numbers with the [claims audit](../qvet-claims-audit/SKILL.md) on a public page.

## Firm rules

- Never invent data, precision or live status. Label simulated and illustrative data in the visual itself.
- The pack asks for generated concept images before building. Skip that step unless the owner asks for it.
- New chart, map or rendering packages, map tiles and hosted services need approval.
- Keep QVET's palette, type and square edges. Colour is never the only encoding.
- Read the pack only as far as the task needs. Its skills are not active, and start only from its router.

## Final check

- [ ] The visual answers its question without hover.
- [ ] Every value can be traced to its source, and its maturity label is visible.
- [ ] It reads at 320px, by keyboard and with reduced motion.
- [ ] No package, service or image was added without approval.

---
name: perceived-speed
description: "Make UI feel faster honestly: optimistic UI, skeletons, prefetch, caching and main thread."
metadata:
  group: frontend
---

# Perceived speed

Make an interface feel instant without lying about what has finished.

## Use it when

- Clicks feel slow, loaders flicker, pages blank on refresh, or Web Vitals need work.
- For React and Next.js code patterns, use [vercel-react-best-practices](../vercel-react-best-practices/SKILL.md).

## Steps

1. Measure first: waterfalls, long tasks, rendering and interaction latency, on realistic mobile hardware, with cold and warm caches.
2. Acknowledge input before any network or heavy work.
3. Start independent requests together, and never wait for an animation.
4. Pick the right wait: keep old content on refresh, a matched skeleton for known layouts, an indeterminate indicator for unknown ones, real progress where it exists.
5. Use optimistic updates only for predictable, reversible actions, with rollback.
6. Break up or move long main-thread work.
7. Compare before and after.

## Firm rules

- Visible acknowledgement within 100 ms.
- At the 75th percentile: INP 200 ms or less, LCP 2.5 seconds or less, CLS 0.1 or less.
- Prominent loaders wait about 150–300 ms, and finished results never wait.
- Explain operations that take longer than about one second.
- Never show payments, blockchain transactions or permission changes as done before confirmation.
- Never lazy-load the LCP image or hide it behind a JavaScript reveal.
- Never prefetch a mutation, or prefetch without limits.
- Never show stale security, financial or transaction data as current. Partition caches by user and tenant.
- Never fake progress, pause at 99% or show 100% early.

## Final check

- [ ] Late and stale responses cannot replace newer results.
- [ ] Retries cannot repeat a mutation.
- [ ] Scroll, selection, filters and back or forward survive.
- [ ] The gain is measured and worth its complexity.

## Read more

[All rules](references/rules.md): optimistic UI, press states, loaders, skeletons, prefetch, images, progress, waits, parallel loading, revalidation, main thread, request lifecycle, navigation, targets and guardrails.

Related: [interaction precision](../interaction-precision/SKILL.md), [technical SEO](../technical-seo/SKILL.md).

Origin: the owner's note "Perceived Performance and Latency Engineering", 2026-12-26. It names no author, source or licence.

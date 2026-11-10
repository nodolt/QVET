---
name: qvet-technology-research
description: Evaluate external research, datasets, algorithms, and integrations for QVET Autonomy before adopting a dependency or changing an architecture boundary.
---

# QVET technology research

Read [the roadmap](../../../docs/autonomy/IMPLEMENTATION_ROADMAP.md), [the current decisions](../../../docs/autonomy/RESEARCH_REFERENCES.md), and the relevant local contract. Start with a buyer or operator task and identify the measurable baseline, not a preferred package.

1. Compare the incumbent, the strongest external candidate, and the option to defer. Read project source or tests in addition to the README. Record the exact release or commit for an experiment.
2. Verify code, weights, datasets, and redistribution terms separately. Preserve release identifiers and attribution outside the commercial store. Stop before download or execution when the proposed use or license is unclear. For third-party skills, inspect linked scripts, hooks, permissions, and possible writes before any project-local installation.
3. Predefine success and failure. For repeat-visit alignment, hold out entire visits and record overlap, alignment error, false associations, rejection rate, peak memory, and latency against pose-only registration. For paid delivery, test immutable product binding, duplicate requests, uncertain settlement, and retry-safe redelivery without public-network transactions.
4. Run the smallest test that changes the decision. Use the [backend checks](../qvet-backend-verification/SKILL.md) for local contracts and `python -m unittest tests.autonomy.test_world_store tests.autonomy.test_enterprise_api` for geographic discovery. Keep sensor and commercial evidence separate from synthetic fixtures.
5. Record ADOPT, EXPERIMENT, REFERENCE, DEFER, or REJECT in the existing research notes with the measured result, license boundary, and reconsideration trigger. Do not treat a source review as an executed benchmark.

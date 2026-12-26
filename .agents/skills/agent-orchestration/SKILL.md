---
name: agent-orchestration
description: "Split work between specialist agents: when to delegate, contracts, ownership and integration."
metadata:
  group: agents
---

# Agent orchestration

Use specialist agents only when complexity, independence or parallel work pays for them.

## Use it when

- Work splits into independent parts, needs an independent review, or would flood the main context.
- For routine, low-risk changes, stay with one agent.

## Steps

1. Decide whether delegation helps. If not, stop here.
2. Choose roles: UX architect, design engineer, frontend engineer, backend architect, security reviewer, browser QA tester or independent reviewer.
3. Write a contract for each task: objective, context, scope, allowed files or operations, deliverable, acceptance criteria, constraints and expected evidence.
4. Give each agent its own files, and agree shared schemas and contracts before editing.
5. Collect structured reports, compare evidence and decide.
6. Integrate, run the combined tests and review the final diff yourself.

## Firm rules

- The primary agent owns decisions, integration and verification.
- Separate implementation from review for consequential changes. Reviewers find defects and do not rewrite the same files.
- Give the least capability needed. A prompt is not a sandbox, so use real permission controls.
- Keep agents away from unrelated credentials, production databases and deployment.
- Sensitive external actions need authorisation.
- Never overwrite another agent's work without reading the difference.
- No recursive delegation or duplicate research without a clear need.
- One agent's success does not prove the system works.

## Final check

- [ ] Every agent has finished, and its findings were judged.
- [ ] Corrections are integrated and combined tests ran.
- [ ] The original objective is met.
- [ ] Remaining uncertainty and limits are stated.

## Read more

[All rules](references/rules.md): roles, delegation, contracts, independence, file ownership, capability limits, reporting, conflicts, integration, cost and completion.

Related: [dev discipline](../dev-discipline/SKILL.md), [surgeon-reviewer](../surgeon-reviewer/SKILL.md).

Origin: the owner's note "Specialized Agent Orchestration", 2026-12-26. It names no author, source or licence.

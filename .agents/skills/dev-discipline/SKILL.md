---
name: dev-discipline
description: "Start here for a substantial change: scope, research, spec, tests, review and evidence."
metadata:
  group: plan
---

# Development discipline

Match the process to the size and risk of the change. This is the starting skill for planning and larger work.

## Use it when

- A change is ambiguous, architectural, risky or spans several areas. For a small, clear change, go ahead directly.
- To find a skill, use [find-skill](../find-skill/SKILL.md).

## Steps

1. Inspect the repo, stack, instructions and conventions. Judge complexity and risk.
2. Read existing documents before asking. Ask only what would change the implementation.
3. Research uncertain behaviour in primary documentation for the installed version.
4. For a substantial feature, write the objective, requirements, workflows, constraints, edge cases, security, acceptance criteria and exclusions.
5. Pick the fewest specialist skills that fit. Avoid overlapping ones with conflicting advice.
6. For behaviour changes, write a test that fails first, then implement and refactor.
7. Review for real defects, then run every check that applies.
8. Report what ran and what did not.

## Firm rules

- Do not turn a small change into a documentation exercise.
- Do not refactor only to match a generic recommendation, or touch the database for unrelated frontend work.
- Reproduce and find the cause before fixing. No stacks of speculative patches.
- Review findings need evidence, location, consequence and a correction. Skip style unless a project standard requires it.
- Activate security review for login, permissions, payments, personal data, databases, uploads, integrations, AI and administration.
- Before adopting an outside skill, check its owner, text, scripts, permissions, licence and conflicts, and pin it.
- Do not publish a specification outside the project without authorisation.
- Never report success without evidence.

## Final check

- [ ] Acceptance criteria are met and exclusions respected.
- [ ] Type, lint, unit, integration, browser, build and security checks ran where they apply.
- [ ] Checks not run are named.
- [ ] Skills that did not help are noted for removal.

## Read more

[All rules](references/rules.md): classification, discovery, research, specification, frontend, framework, database, tests, debugging, review, browser tests, security, verification, supply chain and evaluation.

Related: [to-spec](../to-spec/SKILL.md), [systematic-debugging](../systematic-debugging/SKILL.md), [verification-before-completion](../verification-before-completion/SKILL.md), [agent orchestration](../agent-orchestration/SKILL.md).

Origin: the owner's note "Adaptive Skill Selection and Development Discipline", 2026-12-26. It names no author, source or licence.

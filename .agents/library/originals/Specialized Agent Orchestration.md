
# Specialized Agent Orchestration

## Core principle

Use specialist agents only when task complexity, independent verification or parallelizable work justifies their cost.

The primary coding agent remains responsible for final decisions, integration and verification.

## 1. Specialist responsibilities

UX Architect:
- Identify user tasks and requirements.
- Evaluate information architecture.
- Define workflows and acceptance criteria.
- Avoid independently modifying implementation.

Design Engineer:
- Apply the project's design system.
- Define visual and interaction behavior.
- Detect generic AI design patterns.
- Produce concrete design corrections.

Frontend Engineer:
- Implement approved interface changes.
- Preserve responsive behavior and accessibility.
- Follow established architecture.
- Verify component behavior.

Backend Architect:
- Evaluate API, database and integration implications.
- Preserve authorization and data integrity.
- Identify migration and compatibility risks.
- Avoid unnecessary infrastructure expansion.

Security Reviewer:
- Inspect relevant trust boundaries.
- Identify verified vulnerabilities.
- Rank issues by severity and impact.
- Provide affected code locations and proposed mitigations.

Browser QA Tester:
- Exercise real user workflows.
- Inspect responsive layouts.
- Record reproducible failures.
- Distinguish product defects from environment limitations.

Independent Reviewer:
- Inspect the resulting changes against original requirements.
- Prioritize real defects rather than cosmetic preferences.
- Identify missing verification.
- Provide an evidence-based release recommendation.

## 2. Delegation criteria

Delegate when:
- Independent research tasks benefit from parallel execution.
- Multiple technical domains require specialized analysis.
- An independent review materially reduces risk.
- Large diagnostic outputs would overload the primary context.

Do not delegate routine, low-risk modifications.

## 3. Explicit task contracts

Every delegated task must define:
- Objective.
- Relevant context.
- Scope.
- Allowed files or operations.
- Required deliverable.
- Acceptance criteria.
- Constraints.
- Expected evidence.

Avoid open-ended assignments that encourage unnecessary investigation.

## 4. Independent review boundaries

- Separate implementation from verification for consequential changes.
- Prefer independent review of security-sensitive and complex behavior.
- Keep reviewers focused on identifying defects.
- Avoid allowing multiple reviewers to rewrite the same files simultaneously.

## 5. File ownership and conflict prevention

- Assign non-overlapping file ownership during parallel implementation.
- Prefer parallel read-only investigation.
- Coordinate shared schemas, contracts and dependencies before editing.
- Use isolated worktrees or branches where appropriate.
- Integrate changes through the primary agent.
- Never overwrite another agent's work without inspecting the differences.

## 6. Capability restriction

- Give each specialist only the capabilities required for its assignment.
- Use actual environment permission controls where supported.
- Do not treat prompt instructions as an enforced security sandbox.
- Prevent unrelated access to credentials, production databases and deployment systems.
- Require authorization for sensitive external actions.

## 7. Structured specialist reporting

Require every specialist to return:
- Findings.
- Evidence.
- Affected files or components.
- Severity where applicable.
- Recommended changes.
- Verification performed.
- Remaining uncertainty.

Return concise summaries rather than unnecessary raw logs.

## 8. Conflict resolution

When specialists disagree:
- Compare evidence.
- Prioritize explicit user requirements.
- Preserve security and correctness.
- Preserve accessibility and existing functionality.
- Prefer project-specific architecture over generic prescriptions.
- Evaluate implementation complexity and maintenance cost.
- Have the primary agent make and document the final decision.

## 9. Integration responsibility

The primary agent must:
- Inspect all proposed changes.
- Resolve conflicts.
- Verify architectural consistency.
- Run relevant combined tests.
- Review the final diff.
- Confirm that the original objective remains satisfied.

Individual agent success does not establish system-wide correctness.

## 10. Cost and context management

- Restrict specialist involvement to relevant tasks.
- Avoid duplicate research.
- Avoid recursive delegation without a demonstrated need.
- Limit long-running investigations.
- Load only relevant skill references.
- Escalate unresolved decisions instead of repeatedly restarting work.

## 11. Completion gate

Do not report task completion until:
- Relevant specialist work has concluded.
- Findings have been evaluated.
- Required corrections have been integrated.
- Relevant verification has been executed.
- Remaining limitations have been disclosed.

Use a single-agent workflow whenever specialist orchestration offers no material benefit.

---
name: architecture-change-review
description: Assess cross-system change impact and hidden dependencies before editing APIs, AI workflows, multi-tenant systems, queues, databases, integrations or infrastructure.
---
# Architecture change review
1. Trace the exact code path and map affected modules, API contracts, database tables, consumers, authorization boundaries and external integrations.
2. State observed behavior, expected behavior and unknowns separately. Identify who owns each source of truth, state transition and side effect.
3. Identify failure modes: partial success, duplicate events, retries, timeout, cancellation, race conditions, stale cache, tenant leakage, lost writes, unsupported model outputs.
4. Write minimal change plan with touched files, compatibility considerations, test cases, rollback, instrumentation and deployment implications.
5. Implement only approved changes; do not rewrite unrelated modules or deploy automatically.
6. Verify with targeted tests and, when applicable, end-to-end/integration tests. Summarize remaining risks.

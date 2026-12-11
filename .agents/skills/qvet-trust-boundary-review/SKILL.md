---
name: qvet-trust-boundary-review
description: Review cross-system QVET changes involving tenant access, signed ingestion, release entitlements, settlement recovery, or agent tooling permissions. Use before changing durable state ownership, trust or data-disclosure boundaries; not for routine local refactors.
---

# QVET trust-boundary review

Start with the affected paths in [architecture](../../../docs/autonomy/ARCHITECTURE.md) and the [enterprise API](../../../docs/autonomy/ENTERPRISE_API.md). For settlement or device-registry changes follow [Solana boundaries](../qvet-solana-boundaries/SKILL.md). For third-party tools, follow the [tool acceptance guide](../../../docs/autonomy/AGENT_TOOLING.md).

1. Trace one real operation from request to external effect. Identify the caller and role, tenant or device scope, data owner, validation authority, commit boundary, and state that survives restart. Separate observed behavior from assumptions.
2. Review the smallest unsafe transition first. Check that tenant authorization precedes artifact access, signed data cannot move between scopes, deduplication is durable, and a timeout cannot free a reservation or trigger another payment. Distinguish validation, authorization, submission, finality and entitlement. Preserve immutable evidence and exact atomic accounting.
3. Write a failure case for the affected transition. Reuse the repository's fixtures for wrong tenant, stale device epoch, revoked key, duplicate request, lost response, concurrent retry or backup restore. Assert the persisted outcome and absence of an unauthorized effect; do not infer finality from an HTTP success response.
4. Run the checks for the touched boundary:

   ```sh
   python -m unittest tests.autonomy.test_ingestion_store tests.autonomy.test_corridor_checkout tests.autonomy.test_settlement_reconciler
   python -m scripts.autonomy_context --check
   ```

   Use the [release guide](../../../docs/autonomy/RELEASE.md) for the isolated validator checks when settlement behavior changes. Record any expected states the available environment did not exercise.

5. Keep external publication, remote analysis of private source, production credentials, field actions and public-chain writes separate from local review. A tool, plugin or skill cannot grant permission to expose data or mutate an external system.

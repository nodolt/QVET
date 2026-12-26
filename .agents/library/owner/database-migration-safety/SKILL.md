---
name: database-migration-safety
description: Review SQL/PostgreSQL/Supabase schema or RLS changes safely, especially migrations, multi-tenancy, indexes, row policies and authorization.
---
# Database safety workflow
1. Inspect existing migration history, schema, query patterns, policies, and DB environment. Never infer schemas from product descriptions.
2. Separate changes to schema, data, permissions and application code. Determine compatibility with running app versions.
3. Check indexes, query plan expectations, locks, not-null changes, enum changes, backfill strategy, reversibility, cascading deletes, retention requirements, tenant_id enforcement, service-role bypass, and RLS coverage.
4. Prepare migration and rollback plan. Use a local or isolated development database and transaction where appropriate. Never target production by default.
5. Add tests for positive and negative authorization cases, cross-tenant access, missing/invalid data and duplicate inserts.
6. Report executed environment and exact verification results; flag steps requiring human approval.

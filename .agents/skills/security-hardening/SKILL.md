---
name: security-hardening
description: "Harden or verify general web security: sessions, uploads, webhooks, payments, AI tools and tenants."
metadata:
  group: security
---

# Security hardening

Treat security as a release requirement, and enforce it on the server.

## Use it when

- A change touches login, sessions, permissions, payments, personal data, uploads, integrations, AI tools or administration.
- For QVET tenant, evidence and settlement boundaries, also follow [trust-boundary review](../qvet-trust-boundary-review/SKILL.md) and [Solana boundaries](../qvet-solana-boundaries/SKILL.md).

## Steps

1. Map the architecture, trust boundaries, sensitive assets and privileged operations.
2. Decide which controls apply. Do not build infrastructure for features that do not exist.
3. Use the framework's and provider's own mechanisms.
4. Fix verified weaknesses before speculative ones. Note breaking changes and deployment effects.
5. Add regression tests with each change.
6. Test in local, test or staging environments, with authorisation only.
7. Record each control against OWASP ASVS: status, location, mechanism, method, result, remaining risk.

## Firm rules

- All client input, identifiers, files, AI output and outside responses are untrusted.
- Check ownership and permission on every resource, including exports, search, files and background jobs. An unguessable ID is not permission.
- Compute money on the server in integer minor units, atomically. A success redirect is not proof of payment.
- Verify webhook signatures on the raw body, and process events once.
- Recovery tokens are random, hashed, short-lived and single-use, and never logged.
- Keep authorisation outside the model, and require approval for sensitive AI actions.
- Never use GET to change state, reflect arbitrary origins, disable TLS checks, build SQL from strings or ship secrets to the browser.
- Failed checks deny access. No privileged fallback credentials.
- Never call a control verified because code exists, and never invent results or certifications.

## Final check

- [ ] The fifteen verification tests that apply were run and recorded.
- [ ] Concurrent and repeated requests cannot beat quotas or money rules.
- [ ] Caches and logs leak nothing, and legitimate login and payment still work.
- [ ] No known critical or unresolved high-risk blocker remains.

## Read more

- [Security controls](references/controls.md): transport, CSRF, sessions, recovery, enumeration, uploads, webhooks, money, AI, limits, input, CORS, exposure, admin, abuse, logging, cookies and database.
- [Advanced controls and verification](references/verification.md): object access, mass assignment, races, caching, SSRF, browser policy, supply chain, fail-secure, workflow, tests and acceptance record.

Origin: the owner's note "Production Security Hardening and Verification", 2026-12-26. It names no author, source or licence.

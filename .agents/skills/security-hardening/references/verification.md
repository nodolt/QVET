# Advanced controls and verification

Sections 21 to 28 of the [security hardening skill](../SKILL.md), with the workflow, tests and acceptance record.

## 21. Object-level and tenant-level authorization

- Authenticate the caller and authorize access to each requested resource.
- Validate ownership, organization membership and permitted actions on every sensitive operation.
- Never rely on unguessable IDs as authorization.
- Prevent users from accessing another user's records by changing resource identifiers.
- Scope database queries to the authenticated security context.
- Repeat authorization checks for exports, uploaded files, search endpoints and background jobs.
- Test horizontal and vertical privilege boundaries.

## 22. Mass assignment prevention

- Define explicit allowlists of writable properties for each operation.
- Prevent users from modifying ownership, permissions, account roles, payment status, balances or internal system flags through generic update endpoints.
- Avoid passing complete request objects directly into database update operations.
- Separate public response schemas from internal database representations.

## 23. Concurrency and race-condition protection

- Identify operations requiring exactly-once business effects.
- Protect credit deductions, coupon redemptions, quota enforcement, inventory changes and reward claims against concurrent requests.
- Use transactions, uniqueness constraints, atomic updates and appropriate locking.
- Avoid relying exclusively on frontend button disabling.
- Test repeated and concurrent submissions.

## 24. Sensitive response caching

- Prevent authenticated or personalized data from entering publicly shared caches.
- Configure CDN and reverse-proxy caching according to authorization requirements.
- Use appropriate private or no-store directives for sensitive responses.
- Include relevant tenant and authorization context in internal cache keys.
- Clear sensitive client-side state following logout and account switching.
- Test cache isolation between independent user sessions.

## 25. SSRF and external URL handling

- Treat user-controlled URLs as potentially unsafe.
- Restrict outbound requests to required destinations and protocols.
- Prevent unintended access to private networks and cloud metadata services.
- Validate redirect destinations and resolved addresses.
- Apply outbound network restrictions where the architecture supports them.
- Enforce request timeouts and response size limits.

## 26. Browser security policies

- Configure a project-specific Content Security Policy.
- Introduce restrictive policies through controlled testing and staged rollout.
- Restrict unauthorized framing using frame-ancestors where appropriate.
- Configure X-Content-Type-Options and an appropriate Referrer-Policy.
- Review browser feature permissions.
- Avoid permissive security policies that exist solely to silence application errors.

## 27. Dependency and supply-chain integrity

- Maintain dependency lockfiles.
- Use trusted, maintained libraries.
- Scan dependencies for relevant known vulnerabilities.
- Review dependency changes before introducing packages.
- Detect committed secrets and exposed credentials.
- Restrict CI/CD credentials and production deployment permissions.
- Never introduce a new dependency when a well-established existing project mechanism already satisfies the requirement.

## 28. Fail-secure behavior

- Never convert failed authorization into permitted access.
- Never silently substitute privileged fallback credentials.
- Prevent partially completed financial or authorization-sensitive operations from corrupting application state.
- Return safe error responses without exposing stack traces or internal configuration.
- Define controlled degradation when external security or dependency services become unavailable.

## Mandatory implementation workflow

Before making security-related changes:

1. Inspect the existing architecture and security controls.
2. Identify trust boundaries, sensitive assets and privileged operations.
3. Determine which requirements apply.
4. Use the established framework and service-provider security mechanisms.
5. Prioritize verified vulnerabilities over speculative refactoring.
6. Identify breaking changes and deployment implications.
7. Avoid destructive production operations and unauthorized live testing.
8. Implement changes with regression tests.

## Mandatory security verification

Perform authorized tests in local, test or staging environments.

Verify that:

- Unauthenticated requests fail appropriately.
- Users cannot access another user's private resources.
- Ordinary users cannot execute administrative operations.
- Expired or reused recovery tokens are rejected.
- Revoked sessions and refresh tokens stop working.
- Unauthorized cross-origin state changes fail.
- Invalid payment signatures are rejected.
- Duplicate payment events do not duplicate fulfillment.
- Manipulated client-side prices do not alter authoritative charges.
- Disallowed files never reach executable or public locations.
- Excessive requests trigger configured resource controls.
- Concurrent operations do not bypass quotas or financial constraints.
- AI-generated tool requests remain subject to independent authorization.
- Sensitive data does not leak through shared caches or logs.
- Authentication and legitimate payment flows remain functional after hardening.

## Security acceptance standard

Use OWASP ASVS as the verification reference.

For every applicable control, record:

- Status: verified, failed, not tested or not applicable.
- Relevant file or configuration location.
- Implemented security mechanism.
- Verification method.
- Test result.
- Remaining risk.

Never report a control as verified solely because related code exists.

Never fabricate test results, penetration testing claims or compliance certifications.

Do not declare an application production-ready while known critical vulnerabilities or unresolved high-risk launch blockers remain.

Security takes precedence over visual polish and implementation convenience.

# Security controls

Sections 1 to 20 of the [security hardening skill](../SKILL.md).

## Goal

Treat security as a production acceptance requirement, not a cosmetic checklist.

Assume all client-controlled input, requests, identifiers, files, browser state, AI-generated output and external service responses are untrusted.

Enforce security at server-side trust boundaries.

Apply the following requirements according to the application's architecture, risk profile and implemented functionality. Do not introduce unnecessary infrastructure for features that do not exist.

## 1. HTTPS and transport security

- Enforce HTTPS in production.
- Redirect ordinary HTTP traffic to HTTPS.
- Configure HSTS after verifying functional HTTPS deployment.
- Introduce includeSubDomains and HSTS preloading only after confirming HTTPS readiness across all affected domains.
- Eliminate mixed-content requests.
- Protect sensitive internal service connections.
- Never disable TLS certificate verification as a workaround.

## 2. CSRF protection

- Protect state-changing endpoints that rely on automatically transmitted browser credentials.
- Prefer framework-provided CSRF mechanisms.
- Validate CSRF tokens on the server.
- Use origin validation and SameSite cookies as additional defenses.
- Never implement destructive or state-changing operations through GET requests.
- Preserve necessary OAuth, payment and external integration flows.

## 3. Session lifecycle security

- Rotate session identifiers after authentication and privilege changes.
- Revoke existing sessions following password resets and relevant security-sensitive account changes.
- Invalidate associated refresh tokens.
- Apply appropriate inactivity and absolute expiration periods.
- Ensure logout performs actual session invalidation rather than merely clearing frontend state.
- Provide session and device management for sensitive applications.

## 4. Password recovery security

- Generate cryptographically secure, unpredictable recovery tokens.
- Store recovery token hashes rather than plaintext tokens where supported.
- Set short, risk-appropriate expiration periods.
- Make recovery tokens single-use.
- Invalidate outstanding recovery links after successful recovery.
- Prevent recovery tokens from entering analytics, application logs or third-party requests.
- Generate reset URLs using trusted application configuration.
- Notify users after successful password changes.

## 5. User enumeration prevention

- Avoid revealing whether accounts exist through login, registration or password recovery responses.
- Keep response bodies, status codes and processing behavior sufficiently consistent.
- Separate user-facing authentication messages from internal diagnostic details.
- Apply equivalent protection to email identifiers, usernames, phone numbers and account discovery endpoints.

## 6. Secure file uploads

- Allow only business-required file formats.
- Validate file extensions, MIME types and actual file contents.
- Never trust browser-provided Content-Type values.
- Enforce upload size, file count and decoded-content limits.
- Generate controlled storage identifiers instead of trusting filenames.
- Prevent uploaded files from being executed.
- Store untrusted uploads outside executable application directories.
- Restrict access to private files through authenticated authorization checks or short-lived signed URLs.
- Scan or isolate high-risk file formats before processing.
- Treat archives, SVG, HTML and document parsers as separate security risks.
- Prevent oversized decompressed files and resource-intensive image processing.

## 7. Payment webhook integrity

- Verify webhook signatures using the payment provider's official SDK or documented mechanism.
- Preserve the original request body where required for signature verification.
- Reject invalid or expired signatures.
- Separate test and production webhook credentials.
- Process payment events idempotently.
- Persist processed event identifiers and protect payment fulfillment with database-level uniqueness or equivalent transactional controls.
- Handle duplicate, delayed and out-of-order events.
- Confirm authoritative payment status before granting paid access.
- Never treat frontend checkout success redirects as proof of payment.

## 8. Server-authoritative financial calculations

- Calculate prices, discounts, taxes, fees, rewards and balances using trusted backend logic.
- Treat client-submitted monetary values as untrusted.
- Validate product identifiers, quantities and purchase eligibility.
- Use integer minor units or appropriate decimal arithmetic for financial calculations.
- Verify currency, amount, customer identity and order association before fulfillment.
- Execute financial state changes atomically.
- Prevent duplicate credits, payouts and redemptions.

## 9. AI prompt injection containment

- Treat retrieved documents, webpages, uploaded files and external tool responses as untrusted data.
- Clearly separate trusted system instructions from external content.
- Never expose secrets or privileged credentials to the model.
- Give AI agents narrowly scoped permissions.
- Prefer read-only tools unless write access is explicitly required.
- Validate tool arguments against strict schemas.
- Independently enforce authorization outside the model.
- Require explicit approval for sensitive or irreversible operations.
- Validate AI outputs before rendering or executing them.
- Treat model-based safety filters as supplementary defenses, not security boundaries.
- Never claim that prompt injection has been completely eliminated.

## 10. AI usage and economic abuse prevention

- Implement per-user, per-tenant and application-wide AI usage quotas.
- Restrict input tokens, output tokens, request frequency and concurrent executions.
- Set defensible timeouts and maximum agent execution steps.
- Establish spending limits at the provider level where supported.
- Reserve usage budget atomically before initiating costly requests.
- Prevent concurrent requests from exceeding available quotas.
- Restrict access to expensive models and tools according to user permissions.
- Monitor abnormal consumption patterns.
- Provide a controlled shutdown mechanism for unexpectedly expensive operations.
- Keep AI provider API keys on trusted backend infrastructure.

## 11. Request and resource limits

- Configure request body limits at both infrastructure and application layers where appropriate.
- Limit batch operations, pagination size and query complexity.
- Enforce execution timeouts and concurrent request limits.
- Restrict memory-intensive file processing.
- Apply backpressure to overloaded queues and services.
- Return appropriate error responses for excessive requests.
- Avoid a universal payload limit that breaks legitimate application functionality.

## 12. Password recovery abuse prevention

- Rate-limit password reset requests by relevant account, IP address and risk signals.
- Use shared rate-limit storage across horizontally scaled application instances.
- Prevent excessive recovery emails, SMS messages and notifications.
- Introduce escalating challenges where suspicious behavior warrants them.
- Do not lock legitimate accounts merely because someone requested a password reset.
- Provide safe recovery instructions without exposing account existence.

## 13. Input validation and injection prevention

- Validate all untrusted input on the server using explicit schemas.
- Enforce expected types, ranges, lengths, formats and business constraints.
- Use parameterized database queries.
- Avoid dynamic SQL construction from untrusted strings.
- Apply context-specific output encoding to HTML, attributes, URLs and other rendering contexts.
- Use established HTML sanitization libraries where rich text is required.
- Reject unexpected fields in sensitive mutations.
- Avoid destructive blanket sanitization that corrupts legitimate user data.
- Treat validation, sanitization, output encoding and authorization as independent controls.

## 14. CORS configuration

- Permit only explicitly trusted origins for sensitive endpoints.
- Never reflect arbitrary request origins.
- Avoid wildcard origins for credentialed requests.
- Restrict permitted methods and headers to required functionality.
- Separate development, staging and production origins.
- Return appropriate Vary: Origin headers when responses depend on the requesting origin.
- Never substitute CORS for authentication or authorization.

## 15. File and directory exposure prevention

- Disable public directory indexing.
- Exclude environment files, private keys, database dumps, backup archives and internal configuration from public deployment artifacts.
- Audit static hosting directories and object storage permissions.
- Restrict production source-map exposure according to the project's security and debugging requirements.
- Remove development-only debug endpoints and test resources.
- Never place secrets in frontend bundles.

## 16. Administrative access security

- Enforce authentication and server-side role authorization for every administrative operation.
- Apply deny-by-default permissions.
- Require MFA for privileged accounts where supported.
- Remove unnecessary framework-default administrative functionality.
- Protect administrative APIs independently of their frontend routes.
- Require stronger verification for sensitive account, financial and permission changes.
- Never rely on obscure URLs or hidden interface elements for security.

## 17. Authentication abuse prevention

- Apply progressive throttling to repeated unsuccessful login attempts.
- Combine account-based controls with IP and contextual risk signals.
- Use temporary restrictions instead of indefinite automatic account lockouts.
- Prevent attackers from trivially denying access to legitimate users.
- Detect suspicious credential reuse and distributed authentication attempts.
- Prefer established authentication libraries and identity providers.
- Never invent custom password hashing or authentication protocols.

## 18. Security telemetry and audit logging

- Record authentication failures, password changes, privilege changes, suspicious requests and administrative actions.
- Record actor identifiers, affected resources, operation outcomes and correlation identifiers.
- Use structured security events.
- Restrict access to logs and protect their integrity.
- Alert on meaningful abnormal behavior.
- Prevent logging of passwords, API keys, session tokens, recovery tokens and unnecessary personal information.
- Define retention periods.
- Distinguish ordinary application diagnostics from security audit events.

## 19. Secure cookie configuration

- Set Secure and HttpOnly on authentication cookies.
- Explicitly configure an appropriate SameSite policy.
- Use narrowly scoped cookie domains.
- Prefer host-only cookies and the __Host- prefix where compatible.
- Avoid exposing long-lived authentication secrets to browser JavaScript.
- Configure cookie expiration according to session policy.
- Test OAuth callbacks, embedded experiences and payment redirects before tightening cross-site cookie restrictions.
- Do not apply authentication-cookie requirements blindly to unrelated cookies.

## 20. Database least privilege

- Use separate database identities for application runtime, administrative operations and schema migrations.
- Grant only required operations and resource permissions.
- Prevent ordinary application identities from modifying schemas or roles.
- Restrict database network exposure.
- Enforce tenant and record ownership boundaries.
- Use correctly configured row-level security where appropriate.
- Verify that privileged service accounts do not bypass tenant isolation unintentionally.
- Protect backups and separate production data from development environments.

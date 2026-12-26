# Testing, severity and reporting

Sections 21 to 31 of the [website QA skill](../SKILL.md), with the definition of done.

## 21. Responsive Verification Matrix

Test representative viewport widths:

- 320px
- 360px
- 390px
- 430px
- 768px
- 1024px
- 1280px
- 1440px

Select additional widths based on actual component breakpoints.

Inspect immediately before and after important breakpoints.

Test narrow, short, landscape, and zoomed configurations where relevant.

Do not rely exclusively on device presets.

Check real browser engines and physical devices when available.

Distinguish emulation results from physical-device verification.

## 22. Automated Overflow Detection

Use browser-based tests to detect page-level horizontal overflow.

Illustrative Playwright assertion:

```js
const overflow = await page.evaluate(() => {
  return (
    document.documentElement.scrollWidth - document.documentElement.clientWidth
  );
});

expect(overflow).toBeLessThanOrEqual(1);
```

Run this assertion after relevant content has loaded.

Repeat after opening menus, dialogs, expanding panels, and changing responsive states.

Use element bounding rectangles and computed layout information to investigate failures.

Treat intentionally overflowing decorative elements and local scrolling containers according to their actual visual and functional behavior.

Do not suppress legitimate failures to make the test pass.

## 23. Deep-Link and Hard-Refresh Testing

Client-side navigation success does not prove that routes work independently.

Verify important routes through:

- Direct URL access.
- Hard refresh.
- Browser back.
- Browser forward.
- Opening in a new tab.
- Returning after authentication.
- Shared or bookmarked URLs.

Check dynamic route parameters and query strings.

Ensure deployment routing supports the application's actual architecture.

Preserve authentication and authorization requirements.

## 24. Network and Browser Error Audit

Inspect the browser during representative workflows.

Investigate:

- Uncaught exceptions.
- Hydration failures.
- Missing resources.
- Unexpected failed network requests.
- Invalid API responses.
- Repeated request loops.
- Broken font files.
- Missing image assets.
- Unhandled promise rejections.
- Unexpected redirects.

Distinguish expected application failures and harmless third-party diagnostics from actual regressions.

Do not suppress errors simply to produce a clean console.

## 25. Test Real User Outcomes

Do not verify functionality merely by checking that a button has an onClick handler or that a form changes its visual state.

Test the outcome.

Examples:

Navigation: The intended destination renders.

Authentication: The correct authenticated state is established.

Saving: The data reaches its intended persistence layer and survives reload.

Filtering: The displayed data matches the selected criteria.

Exporting: A valid file with the expected contents is produced.

Submission: The relevant backend records or delivers the request successfully.

Use test accounts, staging environments, mocks, and controlled test data.

Never generate real payments, emails, irreversible transactions, or destructive actions merely to test an interface.

## 26. Asynchronous Failure Testing

Test representative operations under:

- Slow responses.
- Failed requests.
- Timeouts.
- Interrupted connectivity.
- Repeated clicks.
- Duplicate submission attempts.
- Expired authentication.
- Unexpected but valid empty responses.

Ensure the UI cannot become permanently stuck in a loading state.

Prevent accidental duplicate operations where appropriate.

Use retry behavior carefully for non-idempotent requests.

Keep previously entered information available during recoverable failures.

## 27. Authentication and Permission State Verification

For applications with authentication, inspect:

- Unauthenticated sessions.
- Authenticated sessions.
- Expired sessions.
- Insufficient permissions.
- Role-specific navigation.
- Direct access to protected routes.

Do not expose protected data through client-side rendering, metadata, page source, or public routes.

Do not mistake hiding an interface control for authorization.

Enforce access restrictions at the appropriate trusted system boundary.

## 28. Production Build Verification

Use the project's existing validation mechanisms.

Where applicable, run:

- Type checking.
- Linting.
- Unit tests.
- Integration tests.
- Production build.
- End-to-end tests.

Inspect the actual production build or appropriate deployment preview.

Development mode alone is insufficient.

Check for:

- Missing production environment variables.
- Incorrect asset paths.
- Deployment-specific routing failures.
- Build-only rendering differences.

Do not disclose secrets in logs, reports, frontend code, or screenshots.

## 29. Regression Protection

Before changing an existing project, establish the relevant baseline.

After changes:

- Re-run affected tests.
- Re-check related routes.
- Inspect changed components visually.
- Verify unrelated shared components remain functional.
- Confirm existing navigation, permissions, and business logic remain intact.

Avoid broad unrelated refactoring during narrow QA fixes.

Add focused regression tests for significant corrected defects.

Do not rewrite the architecture merely to improve superficial consistency.

## 30. Severity-Based Remediation

Prioritize findings according to their actual impact.

P0: Security exposure, data loss, broken critical transactions, or unauthorized access.

P1: Broken primary workflows, inaccessible essential content, major navigation failures, or unusable mobile interfaces.

P2: Important responsiveness, performance, feedback, metadata, or secondary functionality defects.

P3: Minor visual inconsistencies, editorial polish, and cosmetic refinements.

Resolve higher-impact problems before decorative improvements.

Do not classify findings exclusively by visual prominence.

## 31. Evidence-Based Completion Report

After completing a substantial website or application change, report:

- Routes and workflows inspected.
- Relevant viewport sizes checked.
- Issues identified and corrected.
- Tests actually executed.
- Tests passed or failed.
- Remaining known issues.
- Features that could not be verified.
- Missing content, credentials, or environment dependencies.

Never describe an unexecuted test as passed.

Never claim production readiness based exclusively on static code review.

Separate verified results from assumptions.

## Definition of Done

A task is complete only when:

- Requested functionality operates correctly.
- Relevant layouts render without unintended overflow.
- Changed controls perform legitimate actions.
- Essential feedback and failure states exist.
- Relevant accessibility behavior is preserved.
- Existing functionality remains intact.
- Applicable validation checks have been executed.
- Remaining limitations are disclosed.

Do not confuse successful code generation with successful software delivery.

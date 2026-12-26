# Production Readiness, Functional Integrity, and Website QA

## Core Objective

Never deliver a website or web application that looks complete but
contains unfinished functionality, broken navigation, missing states,
responsive defects, or development artifacts.

Perform a production-readiness review after substantial frontend changes.

Verify behavior in a running application, not exclusively through
source-code inspection.

## 1. Eliminate Unintended Horizontal Overflow

Identify and correct the actual causes of page-level horizontal scrolling.

Inspect:
- Fixed-width containers.
- Oversized images and videos.
- Flex and grid children with restrictive minimum widths.
- Long unbroken strings.
- Absolute positioning.
- Transformed decorative elements.
- Incorrect viewport width calculations.
- Negative margins.
- Tables and embedded content.

Use appropriate layout corrections such as:

min-width: 0;
max-width: 100%;
minmax(0, 1fr);
overflow-wrap: anywhere;

Apply these selectively according to the affected element.

Do not globally apply overflow-x: hidden merely to conceal a layout defect.

Preserve intentional local horizontal scrolling for carousels,
data tables, timelines, maps, and similar components.

## 2. Find and Repair Broken Links

Audit every meaningful navigation destination.

Inspect:
- Header links.
- Footer links.
- Sidebar navigation.
- Breadcrumbs.
- Content links.
- CTA links.
- Legal pages.
- Download links.
- Internal anchor links.
- External destinations.

Reject unfinished navigation such as:

href="#"
href=""
href="javascript:void(0)"

when these values substitute for missing destination functionality.

Verify that internal links resolve to the intended route and content.

Check external destinations without treating temporary outages,
authentication requirements, or automated-request blocking as definitive
evidence of broken links.

Do not invent replacement URLs.

## 3. Complete Mobile Navigation

Ensure necessary navigation remains available at narrow viewport widths.

If desktop navigation no longer fits, implement an appropriate responsive## 3. Copy-paste-ready coding agent rules

<CodeBlock language="markdown"># Production Readiness, Functional QA, and Responsive Reliability

## Core Objective

Never deliver a website or web application that only appears finished.

Verify that its navigation, interactions, metadata, responsive layouts,
asynchronous states, and real user workflows operate correctly.

A successful build or visually attractive screenshot is not sufficient
evidence of production readiness.

## 1. Eliminate Unintended Horizontal Overflow

Inspect every relevant page at narrow and intermediate viewport widths.

Identify the actual elements responsible for unintended overflow.

Common causes:
- Fixed-width containers.
- Incorrect use of 100vw.
- Flex children without min-width: 0.
- Oversized grid tracks.
- Unbreakable text.
- Negative margins.
- Transformed decorative elements.
- Oversized images.
- Incorrect absolute positioning.
- Tables and code blocks without local overflow management.

Prefer correcting the underlying layout.

Do not hide the problem through a global overflow-x: hidden rule.

Preserve intentional horizontal scrolling for suitable tables,
carousels, maps, and other genuinely two-dimensional interfaces.

Keep intentional scrolling inside the relevant component.

## 2. Validate Every Navigation Destination

Inventory navigational elements across:

- Headers.
- Footers.
- Sidebars.
- Mobile navigation.
- Breadcrumbs.
- Cards.
- Text links.
- Context menus.
- Calls to action.

Verify internal destinations exist and render correctly.

Check:
- Broken URLs.
- Invalid anchors.
- Incorrect route parameters.
- Missing trailing-slash handling where relevant.
- Redirect loops.
- Incorrect query parameters.
- Unintended placeholder destinations.

Do not treat href="#" or javascript:void(0) as completed navigation.

Distinguish genuine broken links from expected authentication redirects
or externally restricted destinations.

Never invent external URLs to complete an interface.

## 3. Mobile Navigation

Provide complete, accessible navigation at mobile viewport sizes.

Use a mobile menu when the desktop navigation no longer fits.

Requirements:
- Visible and understandable menu trigger.
- Correct aria-expanded state.
- Appropriate keyboard navigation.
- Predictable dismissal behavior.
- Focus management.
- Proper scrolling for long menus.
- No unintended background interaction for modal menus.
- Menu closure after successful navigation when appropriate.

Preserve all essential destinations available on desktop.

Avoid unnecessary nested navigation levels.

Test menus with short and tall mobile viewports.

## 4. Brand Favicon and Browser Identity

Replace default framework favicons with the project's genuine brand identity.

Verify:
- Correct favicon resource references.
- Appropriate icon dimensions and formats.
- No missing asset requests.
- Readability at small sizes.
- Appearance in browser tabs.
- Light and dark background compatibility where relevant.

Provide Apple touch icons or web app manifest icons when applicable.

Do not invent a new brand symbol when an approved identity already exists.

## 5. Route-Specific Page Titles

Assign descriptive page titles for meaningful routes.

Example:

Home:
Product Name — Core Product Purpose

Dashboard:
Overview | Product Name

Project:
Project Name | Product Name

Settings:
Account Settings | Product Name

Avoid:
- Default framework titles.
- Generic "Home" titles.
- Identical titles across unrelated routes.
- Repeated keyword stuffing.
- Stale titles after client-side navigation.

Use the framework's established metadata mechanism.

Do not expose sensitive user or account information in browser titles.

## 6. Metadata Completeness

Provide accurate metadata for public pages intended for discovery.

Inspect:
- Page title.
- Meta description.
- Canonical URL.
- Indexing directives.
- Open Graph metadata.
- Social preview images.
- Relevant structured data when justified.

Do not invent company claims, pricing, reviews, or product capabilities.

Keep route-specific metadata consistent with the actual page content.

Do not index private dashboards, account information, or sensitive
application routes.

Remember that noindex is not an access-control mechanism.

Preserve authentication and authorization independently of SEO settings.

## 7. Footer Integrity

Audit every footer element.

Verify:
- Navigation destinations.
- Contact information.
- Social links.
- Company identity.
- Privacy and terms links where applicable.
- Copyright information.

Remove unfinished links rather than directing users to fake destinations.

Do not create fabricated policies or business details.

If necessary legal or company information is missing, report it as
a content dependency requiring owner review.

Do not silently delete existing legal documents.

## 8. Real 404 and Error Pages

Provide a branded, understandable not-found experience.

Include:
- A clear explanation.
- Navigation back to an appropriate destination.
- Search or relevant alternatives when useful.
- Consistency with the existing visual system.

Return HTTP 404 for nonexistent routes when the architecture permits it.

Use an appropriate permanent redirect when an equivalent replacement
route exists.

Avoid redirecting every unknown URL to the homepage.

For client-rendered applications, implement an appropriate strategy
to avoid indexing soft 404 pages.

Distinguish between:
- Page not found.
- Unauthorized.
- Forbidden.
- Server failure.
- Offline or disconnected.
- Temporarily unavailable.

Do not display internal stack traces or sensitive debugging information.

## 9. Copyright and Company Information

Keep displayed ownership information accurate.

Where appropriate, generate the current year dynamically using the
project's rendering architecture.

Preserve an established first-publication year or year range when required
by the owner's preferred notice.

Do not automatically alter legal entity names.

Avoid disagreements between server-rendered and client-rendered year values.

Do not add unsupported legal claims or assume a footer notice proves
ownership of every site asset.

## 10. Image Optimization

Serve images at dimensions appropriate to the rendered surface.

Use:
- Responsive image sources.
- Appropriate modern formats such as WebP or AVIF.
- Correct width and height attributes.
- Suitable compression settings.
- Correct object fitting.
- Meaningful alternative text.
- Lazy loading for appropriate below-the-fold images.

Do not lazy-load the primary LCP image.

Prioritize the critical image when justified.

Avoid assigning high fetch priority to many competing images.

Do not compress images until text, product details, or photographic
quality become visibly degraded.

Inspect actual transferred asset sizes.

Use the existing framework's image optimization utilities where appropriate.

## 11. Interactive Element Integrity

Every visible interactive control must have a legitimate purpose.

Verify that each control:
- Performs its stated action.
- Has the correct semantic element.
- Supports keyboard interaction.
- Has an understandable accessible name.
- Handles loading and failure where relevant.
- Respects disabled and permission states.

Use native links for navigation and native buttons for actions where
appropriate.

Remove decorative elements that falsely resemble interactive controls.

Do not add empty event handlers to claim that a button is functional.

Do not simulate successful operations when no backend integration exists.

Clearly identify genuine demonstration functionality.

## 12. Meaningful Success Feedback

Confirm meaningful completed operations.

Examples:
- Message sent.
- Changes saved.
- Report exported.
- Project created.
- File uploaded.
- Account updated.

Use inline confirmation, a status message, or an appropriate toast.

Keep feedback proportional to the action.

Where applicable, expose dynamic success messages through an accessible
status region without unnecessarily moving focus.

Do not report success before the operation reaches the appropriate
confirmed state.

Never use fictional confirmation messages to mask missing functionality.

## 13. Actionable Error Feedback

Handle failures at the appropriate interaction level.

For validation errors:
- Identify the affected field.
- Explain the problem in understandable language.
- Describe the necessary correction.
- Preserve valid input.
- Provide appropriate accessible associations.

For application errors:
- Explain what failed.
- Preserve existing work where possible.
- Offer retry or recovery when appropriate.
- Avoid exposing sensitive server details.

For consequential or blocking failures, ensure users notice the message.

Do not rely solely on color, a shaking animation, or a short-lived toast.

Distinguish technical failures from incorrect user input.

## 14. Remove Production Placeholders

Inspect visible production content for:

- Lorem ipsum.
- Template company names.
- Placeholder prices.
- Fake testimonials.
- Example emails.
- Dummy telephone numbers.
- Sample social profiles.
- Fabricated usage statistics.
- Temporary images.
- Generic default page titles.
- Visible debugging content.
- TODO text.

Replace placeholders only with verified, approved, or supplied content.

Do not fabricate real-looking information to remove a placeholder.

Preserve intentional example content in documentation, sandbox environments,
and clearly identified demonstrations.

Report unresolved content dependencies.

Functional input placeholders remain appropriate when they supplement
rather than replace necessary field labels.

## 15. Remove Dead-End Navigation

Do not expose menu items for unavailable or nonexistent functionality.

Use one of the following when a feature is genuinely incomplete:

- Remove its entry from ordinary navigation.
- Clearly identify it as unavailable or forthcoming when approved.
- Route users to a meaningful, genuine alternative.
- Gate it behind an appropriate feature flag.

Do not delete existing functionality solely because it appears unused.

Inspect routing, permissions, feature flags, and existing behavior first.

Preserve legitimate role-specific and conditional navigation.

## 16. Component-Level Mobile Overflow

Inspect individual components independently of overall page width.

Pay particular attention to:
- Long URLs.
- Tables.
- Code blocks.
- Form controls.
- Chart labels.
- Dialogs.
- Toast notifications.
- Segmented controls.
- Navigation menus.
- Long user names.
- Unbroken identifiers.

Depending on context, use:
- min-width: 0
- max-width: 100%
- minmax(0, 1fr)
- overflow-wrap: anywhere
- Responsive wrapping.
- Appropriate local overflow containers.

Do not indiscriminately truncate essential information.

Provide a way to access complete values when truncation is necessary.

## 17. Clickable Brand Logo

Make the primary navigation logo link to a meaningful default destination.

For public websites, this is usually the homepage.

For authenticated applications, it is often the main dashboard or workspace.

Use an actual accessible link.

Provide an understandable accessible name when the logo is image-only.

Do not create redundant adjacent focus stops for the same destination.

Preserve special contexts where unintended navigation would disrupt an
important workflow.

## 18. Telephone Links

Use tel: links for appropriate contact telephone numbers.

Example:

<a href="tel:+995XXXXXXXXX">+995 XXX XX XX XX</a>

Keep the dialable number correctly formatted.

Preserve a readable visible representation.

Do not invent contact numbers.

Verify that displayed contact information matches the actual destination.

## 19. Email Links

Use mailto: links for appropriate public contact addresses.

Example:

<a href="mailto:contact@example.com">contact@example.com</a>

Use genuine approved addresses.

Do not invent support, sales, or legal contact details.

Avoid placing sensitive or unnecessary information in prefilled email
subjects or bodies.

Ensure contact forms provide an appropriate alternative when relying
on an installed email client would create unnecessary friction.

## 20. Genuine Mobile Optimization

Do not consider a website mobile-ready merely because its layout stacks
into a single column.

Test actual mobile interaction requirements:

- Touch target size.
- Thumb reach.
- Navigation.
- Native scrolling.
- Form input behavior.
- Software keyboard appearance.
- Dialog sizing.
- Orientation changes.
- Long content.
- Responsive typography.
- Viewport height changes.
- Image loading.
- Performance.

Use appropriate dynamic viewport units and safe-area insets where relevant.

Do not prevent browser zoom.

Avoid relying on hover to expose essential functionality.

# Advanced Production Quality Requirements

## 21. Responsive Verification Matrix

Test representative viewport widths:

320px
360px
390px
430px
768px
1024px
1280px
1440px

Select additional widths based on actual component breakpoints.

Inspect immediately before and after important breakpoints.

Test narrow, short, landscape, and zoomed configurations where relevant.

Do not rely exclusively on device presets.

Check real browser engines and physical devices when available.

Distinguish emulation results from physical-device verification.

## 22. Automated Overflow Detection

Use browser-based tests to detect page-level horizontal overflow.

Illustrative Playwright assertion:

const overflow = await page.evaluate(() => {
  return document.documentElement.scrollWidth -
    document.documentElement.clientWidth;
});

expect(overflow).toBeLessThanOrEqual(1);

Run this assertion after relevant content has loaded.

Repeat after opening menus, dialogs, expanding panels, and changing
responsive states.

Use element bounding rectangles and computed layout information to
investigate failures.

Treat intentionally overflowing decorative elements and local scrolling
containers according to their actual visual and functional behavior.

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

Distinguish expected application failures and harmless third-party
diagnostics from actual regressions.

Do not suppress errors simply to produce a clean console.

## 25. Test Real User Outcomes

Do not verify functionality merely by checking that a button has
an onClick handler or that a form changes its visual state.

Test the outcome.

Examples:

Navigation:
The intended destination renders.

Authentication:
The correct authenticated state is established.

Saving:
The data reaches its intended persistence layer and survives reload.

Filtering:
The displayed data matches the selected criteria.

Exporting:
A valid file with the expected contents is produced.

Submission:
The relevant backend records or delivers the request successfully.

Use test accounts, staging environments, mocks, and controlled test data.

Never generate real payments, emails, irreversible transactions,
or destructive actions merely to test an interface.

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

Do not expose protected data through client-side rendering,
metadata, page source, or public routes.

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

P0:
Security exposure, data loss, broken critical transactions,
or unauthorized access.

P1:
Broken primary workflows, inaccessible essential content,
major navigation failures, or unusable mobile interfaces.

P2:
Important responsiveness, performance, feedback, metadata,
or secondary functionality defects.

P3:
Minor visual inconsistencies, editorial polish, and cosmetic refinements.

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

Do not confuse successful code generation with successful software
delivery.

# Release audit

Section 23 of the [technical SEO skill](../SKILL.md), with severity levels and exceptions.

## 23. Mandatory SEO Release Audit

After implementation:

1. Run production build and relevant automated tests.
2. Crawl intended public routes.
3. Validate robots.txt and sitemap.xml.
4. Check real HTTP status codes.
5. Review indexing directives and canonical targets.
6. Detect missing or duplicate metadata.
7. Inspect semantic headings and image alternatives.
8. Validate internal links and structured data.
9. Compare initial HTML with rendered content.
10. Test responsive behavior.
11. Run representative performance audits.
12. Inspect social-preview configuration.
13. Review authorized Search Console evidence when available.

Prioritize remediation:

P0: Accidental indexing restrictions, private-content exposure, unavailable public routes, or broken canonical and redirect configuration.

P1: Rendering failures, major performance defects, inaccessible navigation, and significant metadata problems.

P2: Content refinement, image optimization, structured-data improvements, and additional discoverability features.

Record findings with:

- Affected URL.
- Issue.
- Severity.
- Evidence.
- Implemented correction.
- Verification outcome.

Never fabricate audit results or claim search rankings, indexing, or performance improvements without supporting measurements.

## Exception Policy

Apply SEO rules to relevant public-facing pages.

Do not compromise authentication, privacy, application security, brand accuracy, or working functionality in pursuit of search visibility.

Technical SEO prepares a website for discovery. It does not guarantee crawling, indexing, ranking, or inclusion in AI-generated answers.

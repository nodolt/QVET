# Crawling, indexing and URLs

Sections 1 to 5, 12, 16, 17, 19 and 21 of the [technical SEO skill](../SKILL.md).

## Goal

Ensure public-facing websites are crawlable, indexable, performant, accessible, technically consistent, and useful to both human visitors and automated information retrieval systems.

Preserve private application routes, authentication boundaries, existing infrastructure, and intentional indexing restrictions.

## 1. Inventory and Classify Routes

Before modifying SEO infrastructure, classify routes into:

- Public and indexable.
- Public but intentionally excluded from indexing.
- Private or authenticated.
- Staging and development.
- Redirected, removed, or deprecated.

Never assume every application route belongs in search engine results.

## 2. XML Sitemap

- Generate and maintain a valid sitemap.xml.
- Include only intended indexable, canonical production URLs.
- Exclude authenticated routes, staging pages, redirects, errors, and duplicate URLs.
- Generate sitemap entries programmatically from authoritative application data where appropriate.
- Use absolute HTTPS URLs.
- Include accurate lastmod values only when meaningful modification dates are available.
- Reference the sitemap from robots.txt.
- Split large sitemaps into multiple files when required.
- Verify that sitemap URLs resolve successfully.

Do not assume sitemap submission guarantees indexing.

## 3. Robots.txt Configuration

- Provide a valid robots.txt at the production domain root.
- Permit crawling of intended public pages and required rendering resources.
- Avoid accidentally blocking necessary JavaScript, CSS, or image resources.
- Preserve intentional crawler restrictions.
- Reference the production sitemap.
- Verify robots.txt separately for production and nonproduction environments.
- Never treat robots.txt as an authentication or confidentiality mechanism.
- Never include secrets or sensitive internal route information unnecessarily.

## 4. Indexing Directive Audit

Inspect both HTML robots metadata and HTTP X-Robots-Tag headers.

- Remove accidental noindex directives from pages explicitly intended for public indexing.
- Preserve intentional noindex restrictions.
- Maintain authentication for private pages.
- Prevent indexing of staging and development environments.
- Ensure robots.txt does not prevent crawlers from reading intended noindex directives on otherwise accessible pages.
- Verify that framework defaults and deployment configuration do not conflict.
- Never remove indexing restrictions globally without reviewing route classification.

## 5. Canonical URL Management

- Assign a consistent canonical URL to every appropriate indexable page.
- Use absolute production URLs.
- Align canonical tags, sitemap entries, redirects, and internal links.
- Prevent conflicts between server-rendered and client-rendered canonical tags.
- Consolidate duplicate URL variants where appropriate.
- Preserve meaningful query parameters when they represent distinct content.
- Avoid pointing every page's canonical tag to the homepage.
- Avoid canonical targets that return errors or redirect unnecessarily.

Treat canonical tags as preferred URL signals, not guaranteed indexing directives.

## 12. Broken Links and HTTP Status Codes

Audit internal routes, external references, and important assets.

- Return HTTP 200 for successful content pages.
- Use appropriate permanent redirects for genuinely moved content.
- Return HTTP 404 or 410 for removed or nonexistent content where appropriate.
- Avoid soft 404 pages that return HTTP 200 while displaying an error.
- Detect unnecessary redirect chains and loops.
- Replace outdated internal links with their final destinations.
- Distinguish temporarily unavailable external links from verified broken links.
- Preserve intentional authentication and authorization responses.

Do not redirect every nonexistent URL to the homepage.

## 16. HTTPS and Domain Consistency

- Serve public production pages over HTTPS.
- Redirect HTTP traffic to the intended HTTPS equivalent.
- Resolve mixed-content problems.
- Use a consistent preferred production hostname.
- Preserve intended paths and query parameters during redirects.
- Align sitemap, canonical, internal-link, and social-preview URLs.
- Verify certificate validity and deployment configuration where authorized.
- Do not change security headers, DNS, certificate infrastructure, or deployment settings without understanding the operational consequences.

## 17. Clean URL Architecture

- Prefer descriptive and stable URL paths.
- Use readable slugs and consistent naming conventions.
- Avoid unnecessary parameters and duplicate URL variants.
- Avoid hash-based routing for distinct indexable content.
- Maintain permanent redirects when established public URLs change.
- Update internal links and sitemap entries after URL migrations.
- Preserve existing backlinks and meaningful integration endpoints.
- Do not rename working URLs merely for aesthetic consistency.

## 19. Search Console Integration

- Verify whether the production domain already has an authorized Google Search Console property.
- Preserve existing verification mechanisms.
- Submit the sitemap when authorized.
- Inspect representative public URLs using URL Inspection.
- Review indexing and crawling reports.
- Investigate canonical disagreements, soft 404s, and blocked pages.
- Review Core Web Vitals and applicable structured-data reports.
- Report missing access or required owner actions.

Do not claim Search Console verification or submission succeeded unless the action was actually completed.

## 21. JavaScript Rendering and Crawlability

For websites built using JavaScript frameworks:

- Inspect the initial HTML response and the fully rendered page.
- Verify critical content, metadata, and navigation are discoverable.
- Prefer server rendering or static generation for suitable public pages.
- Do not migrate the entire application framework solely for theoretical SEO benefits.
- Ensure meaningful content does not depend on hover, scrolling, authentication, or unnecessary interactions.
- Preserve correct HTTP status codes for client-side routes.
- Verify that rendering resources are accessible to permitted crawlers.
- Avoid disconnected loading screens that never expose meaningful content.

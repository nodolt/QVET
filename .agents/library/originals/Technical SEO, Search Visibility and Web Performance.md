## Technical SEO, Search Visibility and Web Performance

### Core Objective

Ensure public-facing websites are crawlable, indexable, performant, accessible, technically consistent, and useful to both human visitors and automated information retrieval systems.

Preserve private application routes, authentication boundaries, existing infrastructure, and intentional indexing restrictions.

### 1. Inventory and Classify Routes

Before modifying SEO infrastructure, classify routes into:

- Public and indexable.
- Public but intentionally excluded from indexing.
- Private or authenticated.
- Staging and development.
- Redirected, removed, or deprecated.

Never assume every application route belongs in search engine results.

### 2. XML Sitemap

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

### 3. Robots.txt Configuration

- Provide a valid robots.txt at the production domain root.
- Permit crawling of intended public pages and required rendering resources.
- Avoid accidentally blocking necessary JavaScript, CSS, or image resources.
- Preserve intentional crawler restrictions.
- Reference the production sitemap.
- Verify robots.txt separately for production and nonproduction environments.
- Never treat robots.txt as an authentication or confidentiality mechanism.
- Never include secrets or sensitive internal route information unnecessarily.

### 4. Indexing Directive Audit

Inspect both HTML robots metadata and HTTP X-Robots-Tag headers.

- Remove accidental noindex directives from pages explicitly intended for public indexing.
- Preserve intentional noindex restrictions.
- Maintain authentication for private pages.
- Prevent indexing of staging and development environments.
- Ensure robots.txt does not prevent crawlers from reading intended noindex directives on otherwise accessible pages.
- Verify that framework defaults and deployment configuration do not conflict.
- Never remove indexing restrictions globally without reviewing route classification.

### 5. Canonical URL Management

- Assign a consistent canonical URL to every appropriate indexable page.
- Use absolute production URLs.
- Align canonical tags, sitemap entries, redirects, and internal links.
- Prevent conflicts between server-rendered and client-rendered canonical tags.
- Consolidate duplicate URL variants where appropriate.
- Preserve meaningful query parameters when they represent distinct content.
- Avoid pointing every page's canonical tag to the homepage.
- Avoid canonical targets that return errors or redirect unnecessarily.

Treat canonical tags as preferred URL signals, not guaranteed indexing directives.

### 6. Page Titles

- Provide descriptive and distinct title tags for meaningful public pages.
- Include relevant product, page, or topic information.
- Remove development placeholders and framework-default titles.
- Avoid keyword stuffing and repetitive branding.
- Keep titles concise enough to communicate their main purpose.
- Use the framework's established metadata system.
- Verify titles in rendered HTML.

Do not impose arbitrary universal character limits or promise exact search-result presentation.

### 7. Meta Descriptions

- Write accurate, concise, page-specific summaries.
- Communicate the actual purpose and value of the page.
- Avoid duplicate descriptions across unrelated pages.
- Avoid generic marketing filler.
- Never invent product capabilities or quantitative claims.
- Keep important information near the beginning.

Search engines determine their own displayed snippets.

### 8. Semantic Heading Hierarchy

- Prefer one clear primary H1 per ordinary content page.
- Use H2 and H3 headings to represent meaningful subsections.
- Preserve a logical document outline.
- Never select heading levels solely for visual font size.
- Style headings independently from their semantic HTML level.
- Avoid decorative headings that convey no information.
- Do not mechanically rewrite valid document structures merely to satisfy an H1 count.

Treat a single H1 as a clarity convention rather than a universal ranking requirement.

### 9. Image Alternative Text

- Provide meaningful alternative text for informative images.
- Describe the relevant image content in its page context.
- Use empty alt attributes for purely decorative images.
- Describe the purpose of functional image controls.
- Provide textual equivalents for complex technical diagrams where appropriate.
- Avoid keyword stuffing in alt attributes.
- Do not generate inaccurate image descriptions.

### 10. Structured Data

Use structured data when the website contains information eligible for an appropriate schema type.

Potential types:

- Organization.
- WebSite.
- BreadcrumbList.
- Article.
- SoftwareApplication.
- Product.

Rules:

- Prefer JSON-LD where suitable.
- Validate against current Schema.org definitions.
- Verify current search-engine eligibility requirements.
- Mark up genuine information present on the associated page.
- Never fabricate ratings, reviews, prices, partnerships, authors, or product data.
- Use stable entity identifiers where appropriate.
- Validate using the Rich Results Test and Schema Markup Validator.
- Distinguish schema validity from rich-result eligibility.

Do not generate irrelevant schema merely to increase the amount of markup.

### 11. Internal Linking

- Ensure important public pages are reachable through meaningful internal links.
- Use semantic anchor elements with real href destinations.
- Avoid navigation implemented exclusively through JavaScript click handlers.
- Use descriptive link text where context requires it.
- Connect related product, documentation, article, and company pages.
- Identify orphaned public pages.
- Avoid excessive, repetitive, or artificially keyword-optimized links.
- Ensure navigation remains usable on mobile devices.

### 12. Broken Links and HTTP Status Codes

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

### 13. Image Optimization

- Deliver appropriately sized image variants.
- Use WebP or AVIF where compatible and beneficial.
- Preserve SVG for suitable vector graphics.
- Compress images without introducing unacceptable visual degradation.
- Use responsive srcset and sizes where appropriate.
- Specify intrinsic dimensions or aspect ratios to prevent layout shifts.
- Lazy-load suitable below-the-fold imagery.
- Never lazy-load the primary LCP image.
- Apply high fetch priority selectively to genuinely critical resources.
- Avoid downloading oversized desktop imagery on mobile devices.
- Preserve the quality of product photography and detailed technical diagrams.

### 14. Core Web Vitals

Target the following field-performance thresholds:

- Largest Contentful Paint: 2.5 seconds or less.
- Interaction to Next Paint: 200 milliseconds or less.
- Cumulative Layout Shift: 0.1 or less.

Evaluate the 75th percentile of actual user experiences, segmented by device type where data is available.

Optimization priorities:

- Reduce unnecessary JavaScript execution.
- Eliminate render-blocking resource bottlenecks.
- Optimize the actual LCP element.
- Avoid long main-thread tasks.
- Reserve space for dynamic content and media.
- Optimize font delivery and rendering behavior.
- Reduce unnecessary third-party scripts.
- Split application code appropriately.
- Defer nonessential assets.
- Avoid animation-related performance regressions.

Use Lighthouse and browser profiling for laboratory diagnostics.

Use available CrUX and real-user monitoring data for field validation.

Do not confuse a Lighthouse score with measured field Core Web Vitals.

### 15. Mobile Responsiveness

- Maintain equivalent meaningful content and metadata across device sizes.
- Preserve mobile access to navigation, links, forms, and primary actions.
- Prevent accidental horizontal overflow.
- Avoid hiding essential content solely to simplify mobile layouts.
- Ensure appropriate viewport configuration.
- Preserve accessible text sizing and interaction targets.
- Test representative mobile dimensions and actual device behavior.
- Follow the existing responsive and viewport engineering rules.

### 16. HTTPS and Domain Consistency

- Serve public production pages over HTTPS.
- Redirect HTTP traffic to the intended HTTPS equivalent.
- Resolve mixed-content problems.
- Use a consistent preferred production hostname.
- Preserve intended paths and query parameters during redirects.
- Align sitemap, canonical, internal-link, and social-preview URLs.
- Verify certificate validity and deployment configuration where authorized.
- Do not change security headers, DNS, certificate infrastructure, or deployment settings without understanding the operational consequences.

### 17. Clean URL Architecture

- Prefer descriptive and stable URL paths.
- Use readable slugs and consistent naming conventions.
- Avoid unnecessary parameters and duplicate URL variants.
- Avoid hash-based routing for distinct indexable content.
- Maintain permanent redirects when established public URLs change.
- Update internal links and sitemap entries after URL migrations.
- Preserve existing backlinks and meaningful integration endpoints.
- Do not rename working URLs merely for aesthetic consistency.

### 18. Open Graph and Social Sharing

Follow the Website Metadata rule from the Production-Ready Design Polish section.

- Provide relevant page-level Open Graph metadata.
- Use a valid and publicly accessible preview image.
- Maintain readable preview-image composition across platform crops.
- Remove framework-generated placeholder imagery.
- Inspect actual previews where possible.
- Never expose private user data through social metadata.

### 19. Search Console Integration

- Verify whether the production domain already has an authorized Google Search Console property.
- Preserve existing verification mechanisms.
- Submit the sitemap when authorized.
- Inspect representative public URLs using URL Inspection.
- Review indexing and crawling reports.
- Investigate canonical disagreements, soft 404s, and blocked pages.
- Review Core Web Vitals and applicable structured-data reports.
- Report missing access or required owner actions.

Do not claim Search Console verification or submission succeeded unless the action was actually completed.

### 20. Optional llms.txt Support

Consider an llms.txt file when a website provides useful public documentation, technical resources, product descriptions, or other material intended for compatible AI information-retrieval workflows.

Suggested content:

- Organization or product name.
- Concise factual description.
- Important public documentation links.
- Product and technical reference pages.
- Relevant public resources.

Rules:

- Treat llms.txt as an optional information-discovery convention.
- Do not represent it as an established Google ranking factor.
- Do not assume every AI system reads or supports the file.
- Include only verified public information.
- Never disclose proprietary architecture, secrets, private endpoints, customer information, or internal documentation.
- Keep the file synchronized with published content.
- Do not confuse llms.txt with robots.txt or an access-control policy.

### 21. JavaScript Rendering and Crawlability

For websites built using JavaScript frameworks:

- Inspect the initial HTML response and the fully rendered page.
- Verify critical content, metadata, and navigation are discoverable.
- Prefer server rendering or static generation for suitable public pages.
- Do not migrate the entire application framework solely for theoretical SEO benefits.
- Ensure meaningful content does not depend on hover, scrolling, authentication, or unnecessary interactions.
- Preserve correct HTTP status codes for client-side routes.
- Verify that rendering resources are accessible to permitted crawlers.
- Avoid disconnected loading screens that never expose meaningful content.

### 22. Content Quality and Entity Consistency

- Create pages around genuine audience needs and search intent.
- Use established product terminology consistently.
- Provide original product information, expertise, supporting evidence, and useful explanations.
- Maintain consistent organization naming and official website references.
- Distinguish verified facts from planned capabilities and illustrative content.
- Avoid automatically generating large quantities of low-value pages.
- Avoid keyword stuffing, hidden search-engine text, and misleading structured data.
- Do not manufacture authority signals or citations.

### 23. Mandatory SEO Release Audit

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

### Exception Policy

Apply SEO rules to relevant public-facing pages.

Do not compromise authentication, privacy, application security, brand accuracy, or working functionality in pursuit of search visibility.

Technical SEO prepares a website for discovery. It does not guarantee crawling, indexing, ranking, or inclusion in AI-generated answers.
# Content, metadata and speed

Sections 6 to 11, 13 to 15, 18, 20 and 22 of the [technical SEO skill](../SKILL.md).

## 6. Page Titles

- Provide descriptive and distinct title tags for meaningful public pages.
- Include relevant product, page, or topic information.
- Remove development placeholders and framework-default titles.
- Avoid keyword stuffing and repetitive branding.
- Keep titles concise enough to communicate their main purpose.
- Use the framework's established metadata system.
- Verify titles in rendered HTML.

Do not impose arbitrary universal character limits or promise exact search-result presentation.

## 7. Meta Descriptions

- Write accurate, concise, page-specific summaries.
- Communicate the actual purpose and value of the page.
- Avoid duplicate descriptions across unrelated pages.
- Avoid generic marketing filler.
- Never invent product capabilities or quantitative claims.
- Keep important information near the beginning.

Search engines determine their own displayed snippets.

## 8. Semantic Heading Hierarchy

- Prefer one clear primary H1 per ordinary content page.
- Use H2 and H3 headings to represent meaningful subsections.
- Preserve a logical document outline.
- Never select heading levels solely for visual font size.
- Style headings independently from their semantic HTML level.
- Avoid decorative headings that convey no information.
- Do not mechanically rewrite valid document structures merely to satisfy an H1 count.

Treat a single H1 as a clarity convention rather than a universal ranking requirement.

## 9. Image Alternative Text

- Provide meaningful alternative text for informative images.
- Describe the relevant image content in its page context.
- Use empty alt attributes for purely decorative images.
- Describe the purpose of functional image controls.
- Provide textual equivalents for complex technical diagrams where appropriate.
- Avoid keyword stuffing in alt attributes.
- Do not generate inaccurate image descriptions.

## 10. Structured Data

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

## 11. Internal Linking

- Ensure important public pages are reachable through meaningful internal links.
- Use semantic anchor elements with real href destinations.
- Avoid navigation implemented exclusively through JavaScript click handlers.
- Use descriptive link text where context requires it.
- Connect related product, documentation, article, and company pages.
- Identify orphaned public pages.
- Avoid excessive, repetitive, or artificially keyword-optimized links.
- Ensure navigation remains usable on mobile devices.

## 13. Image Optimization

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

## 14. Core Web Vitals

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

## 15. Mobile Responsiveness

- Maintain equivalent meaningful content and metadata across device sizes.
- Preserve mobile access to navigation, links, forms, and primary actions.
- Prevent accidental horizontal overflow.
- Avoid hiding essential content solely to simplify mobile layouts.
- Ensure appropriate viewport configuration.
- Preserve accessible text sizing and interaction targets.
- Test representative mobile dimensions and actual device behavior.
- Follow the existing responsive and viewport engineering rules in [CSS craft](../../css-craft/SKILL.md) and [website QA](../../website-qa/SKILL.md).

## 18. Open Graph and Social Sharing

Follow the Website Metadata rule from the Production-Ready Design Polish section, now in [design polish](../../design-polish/references/rules.md#2-complete-website-metadata).

- Provide relevant page-level Open Graph metadata.
- Use a valid and publicly accessible preview image.
- Maintain readable preview-image composition across platform crops.
- Remove framework-generated placeholder imagery.
- Inspect actual previews where possible.
- Never expose private user data through social metadata.

## 20. Optional llms.txt Support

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

## 22. Content Quality and Entity Consistency

- Create pages around genuine audience needs and search intent.
- Use established product terminology consistently.
- Provide original product information, expertise, supporting evidence, and useful explanations.
- Maintain consistent organization naming and official website references.
- Distinguish verified facts from planned capabilities and illustrative content.
- Avoid automatically generating large quantities of low-value pages.
- Avoid keyword stuffing, hidden search-engine text, and misleading structured data.
- Do not manufacture authority signals or citations.

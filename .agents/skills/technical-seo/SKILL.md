---
name: technical-seo
description: "Audit technical SEO: indexing, sitemap, canonicals, metadata, structured data and Web Vitals."
metadata:
  group: seo
---

# Technical SEO

Make public pages crawlable, indexable, fast and accurately described.

## Use it when

- You add, move or launch public pages, or search visibility drops.
- For page copy use [headline copy](../headline-copy/SKILL.md). For general release checks use [website QA](../website-qa/SKILL.md).

## Steps

1. Classify every route: indexable, public but excluded, private, staging, redirected or removed.
2. Check robots.txt, the sitemap, robots meta tags, `X-Robots-Tag`, canonicals and status codes against that list.
3. Check titles, descriptions, headings, alt text, structured data and internal links on each page.
4. Compare the initial HTML with the rendered page.
5. Measure Web Vitals in the field where data exists. Use Lighthouse for diagnosis.
6. Run the thirteen-step audit and fix by severity.
7. Record URL, issue, severity, evidence, correction and result.

## Firm rules

- Never remove indexing limits across the site without the route list. Keep private pages behind authentication.
- robots.txt is not access control, and must not list secrets or block a page whose `noindex` needs reading.
- The sitemap holds canonical, indexable, working HTTPS URLs only. `lastmod` must be true.
- Do not canonicalise every page, or redirect every unknown URL, to the homepage.
- LCP 2.5 seconds, INP 200 milliseconds, CLS 0.1 or less, at the 75th percentile.
- Never invent ratings, reviews, prices, authors, partners or results.
- `llms.txt` is optional, public-only and not a ranking factor.
- Search Console actions need authorisation, and are not claimed unless done.
- Do not change DNS, certificates, headers or deployment settings without understanding the effect.

## Final check

- [ ] No private content is exposed and no public page is blocked by accident.
- [ ] Canonicals, sitemap, redirects, links and previews agree.
- [ ] Moved URLs redirect permanently, and internal links point at final URLs.
- [ ] No ranking or indexing gain is claimed without measurement.

## Read more

- [Crawling, indexing and URLs](references/crawl-and-index.md)
- [Content, metadata and speed](references/content-and-speed.md)
- [Release audit](references/audit.md): steps, P0 to P2 and exceptions.

Related: [design polish](../design-polish/SKILL.md) for social previews, [perceived speed](../perceived-speed/SKILL.md).

Origin: the owner's note "Technical SEO, Search Visibility and Web Performance", 2026-12-26. It names no author, source or licence.

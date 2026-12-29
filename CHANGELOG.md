# Changelog

## 2.1.0 — unreleased
- New check **SHP-11: dead product URLs with backlinks**. It reads Search Console 404 and Top linked pages exports, Ahrefs/Semrush/Moz CSVs or plain lists (`--old-urls`, columns found by header name). It finds old product URLs that now return 404 or 410, ranks them by linking sites, suggests a live replacement product or collection with a confidence level and reason, and writes `redirects.csv` (Shopify import format) plus `redirects-review.csv`. Idea by Andrew Blase Obrigewitsch.
- New check **SHP-12**: existing redirects on old URLs that loop, chain or end in a 404.
- 429, 5xx and timeouts are retried with backoff and reported as unverified, never as dead. A password-protected store stops the check.
- If no export is given, the check is reported as "not run", never as passed.
- 20 new offline tests with mocked HTTP.

## 2.0.0 — 2026-12-21
- Renamed to **shopify-seo-audit**.
- Site crawler: sitemap index + internal-link spider, robots.txt-aware, threaded and throttled.
- Added technical (TEC), performance (PRF), Core Web Vitals via PageSpeed/CrUX (CWV), structured-data validation (SCH), hreflang (INT), Open Graph (SOC), site-level (SIT), AI crawler (AI) and Shopify (SHP) rules.
- Markdown client report (`--md`) with scores and fixes.
- Offline unit tests and GitHub Actions release workflow.

## 1.0.0
- Google SEO Starter Guide checks, sitemap crawl, robots.txt CSS/JS check.

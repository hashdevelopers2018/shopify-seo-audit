# Advanced rules

Beyond the Starter Guide. `auto` = checked by `scripts/seo_audit.py`.

## TEC — Technical & security
| ID | Check | Threshold / logic | Fix |
|---|---|---|---|
| TEC-1 | HTTPS + mixed content | page not https = high; any `http://` img/script/iframe/stylesheet = med | Serve all resources over HTTPS |
| TEC-2 | Redirect chains | >1 hop = med | Link/redirect straight to final URL, one 301 |
| TEC-3 | HSTS | header missing = low | `Strict-Transport-Security: max-age=31536000` |
| TEC-4 | Compression | HTML >10 KB without gzip/br = med | Enable compression at server/CDN |
| TEC-5 | Internal links to redirects | crawl: any = low | Update links to final URL |
| TEC-6 | Temporary redirects | 302/307 in chain = low | Use 301/308 for permanent moves |
| TEC-7 | Cloudflare Email Obfuscation links to `/cdn-cgi/l/email-protection` | info | Harmless; crawler skips `/cdn-cgi/` |

## PRF — Performance heuristics (HTML-level)
| ID | Check | Threshold | Fix |
|---|---|---|---|
| PRF-1 | TTFB from auditor | >0.8 s med, >1.8 s high | Caching, fewer apps, lighter Liquid |
| PRF-2 | HTML weight | >500 KB low, >1 MB med | Trim inline JSON/SVG, remove unused sections |
| PRF-3 | Render-blocking `<head>` scripts | any low; >2 med | `defer`/`async` |
| PRF-4 | Third-party script hosts | >6 low, >12 med | Remove unused apps/pixels; delay non-critical |
| PRF-5 | Images without width/height | any = low | Set dimensions / aspect-ratio (CLS) |
| PRF-6 | First large image lazy / no fetchpriority | lazy = low, no priority = info | Eager + `fetchpriority="high"` on LCP image |
| PRF-7 | Images without srcset | >50% = low | Responsive `srcset`/`sizes` |
| PRF-8 | No preconnect with >3 third parties | info | `<link rel=preconnect>` for critical origins |

## CWV — Core Web Vitals (with `--psi`)
Uses PageSpeed Insights API v5 (mobile). Field data = CrUX p75 for URL, falling back to origin.
| ID | Metric | Good | Poor |
|---|---|---|---|
| CWV-1 | LCP | ≤2500 ms | >4000 ms (also lab score <50 = med) |
| CWV-2 | INP | ≤200 ms | >500 ms |
| CWV-3 | CLS (API ×100) | ≤10 (0.10) | >25 (0.25) |
No field data = low-traffic page; rely on lab and say so.

## SCH — Structured data
| ID | Check |
|---|---|
| SCH-1 | JSON-LD must parse. Trailing commas/control chars = med (Google may still drop it), unparseable = high |
| SCH-2 | Required properties per type (Product: name; Offer in product context: price + priceCurrency; AggregateRating: ratingValue + reviewCount/ratingCount; Review: author, reviewRating; BreadcrumbList: itemListElement w/ position+name; Article/BlogPosting: headline; Organization: name; LocalBusiness & subtypes: name, address; VideoObject: name, thumbnailUrl, uploadDate; WebSite: name, url) |
| SCH-3 | Recommended properties (info) — image, brand, sku/gtin, availability, datePublished, author, logo, sameAs… |
| SCH-4 | Structured-data price ≠ `product:price:amount` meta → med (misleading markup risk) |
| SCH-5 | >1 Product entity on a product page (theme + review app both output) → med |
| SCH-6 | availability not a schema.org URL → low |
| SCH-7 | FAQPage present → info: FAQ rich results limited to authoritative gov/health sites since 2023 |
Service/catalog Offers (no Product on page) don't need price.

## INT — International
| ID | Check |
|---|---|
| INT-1 | hreflang codes valid ISO 639-1 (+ ISO 3166-1 region), e.g. `en-GB` not `en-UK`; absolute URLs |
| INT-2 | Set includes self-reference (med); x-default recommended (info) |
| INT-3 | Crawl: reciprocity — every alternate links back (med) |
Shopify Markets generates hreflang automatically when subfolders/domains are set; problems usually come from apps or hard-coded tags.

## SOC — Social previews
SOC-1: og:title, og:description, og:image, og:url (low), twitter:card (info). Not a ranking factor; affects CTR on shares.

## SIT — Site-level (crawl mode)
| ID | Check |
|---|---|
| SIT-1 | Broken internal links (4xx/5xx targets with inlinks) — high |
| SIT-2 | Orphans: indexable pages unreachable from homepage link graph — med |
| SIT-3 | Sitemap hygiene: sitemap URLs that error, redirect, are noindex or canonicalise elsewhere |
| SIT-4 | Indexable self-canonical pages missing from sitemap — low |
| SIT-5 | Duplicate title / description (med) / h1 on >2 pages (low) across site |
| SIT-6 | Click depth >3 from homepage — low |
| SIT-7 | Canonical targets not returning 200 — high |

## AI — AI crawlers
AI-1 (info): lists AI user agents blocked at `/` in robots.txt (GPTBot, OAI-SearchBot, ChatGPT-User, ClaudeBot, Claude-SearchBot, PerplexityBot, Google-Extended, CCBot, Applebot-Extended, Bytespider). Blocking Google-Extended does not affect Google Search or AI Overviews eligibility via Googlebot. Business decision, not an error.

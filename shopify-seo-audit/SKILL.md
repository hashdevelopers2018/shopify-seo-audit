---
name: shopify-seo-audit
description: Run technical SEO audits on Shopify stores and any website using Google's SEO Starter Guide plus advanced checks (schema, hreflang, redirects, Core Web Vitals, crawl/orphans, Shopify duplicates and apps). Use for SEO audits, client SEO reports, or fixing SEO issues in Liquid/HTML.
---

# Shopify SEO Audit

Built on Google's SEO Starter Guide (https://developers.google.com/search/docs/fundamentals/seo-starter-guide)
plus advanced technical, structured-data, international, performance and Shopify-specific rules.

References (read the ones relevant to the findings before writing the report):
- `references/starter-guide.md` — Google Starter Guide rules (FIND, REN, BLK, ORG, DUP, CON, LNK, SRP, IMG, VID, PRO, MYT, NXT)
- `references/advanced.md` — TEC, PRF, CWV, SCH, INT, SOC, SIT, AI rules + thresholds
- `references/shopify.md` — SHP rules, how Shopify generates duplicates, Liquid fixes

Core stance (Google): no secret trick ranks #1. Fix what blocks crawling, indexing and understanding first; changes take weeks to show.

## Workflow

1. **Scope** — get the domain or URLs, platform, goal (full audit, single page, pre-launch, migration check). For a client report, ask whether to include Core Web Vitals (needs PageSpeed API access).
2. **Run the script** (Python 3.9+, stdlib only):
   ```bash
   S=scripts/seo_audit.py
   python3 $S https://store.com --crawl --limit 300 --md report.md --json report.json   # full site
   python3 $S https://store.com/products/x https://store.com/collections/y             # specific pages
   python3 $S ./theme-preview.html                                                     # local file
   python3 $S https://store.com --crawl --psi --psi-limit 5                             # + CrUX/Lighthouse
   ```
   `--crawl` = sitemap (follows Shopify's sitemap index) + spider of internal links, respecting robots.txt.
   Options: `--no-spider`, `--include-query`, `--workers 4`, `--delay 0.2`, `--detail`, `--psi-key` (or `PSI_API_KEY`).
   If the sandbox can't reach the site (proxy 403), say so and ask the user to allow the domain, run the script locally, or paste/save HTML and audit the file. Don't guess results.
3. **Read the output** — findings are `[SEVERITY] RULE xCOUNT message <example url>`. Severity: high (blocks indexing/serious), med, low, info (review, not necessarily wrong). Page score = 100 − 10·high − 4·med − 1·low.
4. **Triage false positives** before reporting. Common ones:
   - PRF-6 lazy "hero" may be below the fold — check the layout.
   - LNK-3 external followed links to the business's own clients/partners are fine.
   - SCH-3 recommended props are optional; mention only where rich results matter (Product, Article).
   - TTFB (PRF-1) is measured from the sandbox, not the user's market — confirm with `--psi`.
   - MYT-2 repetition on topic pages is often natural.
5. **Manual checks** the script can't do: `site:` query & Search Console indexing report, URL Inspection rendering, content quality/originality/freshness (CON-2..5), image quality, promotion. See `references/starter-guide.md`.
6. **Report** — prioritise: (1) indexing blockers, (2) duplicates/canonicals, (3) structured data errors, (4) page signals, (5) performance, (6) enhancements. Each item: rule ID, affected URLs/count, why it matters, exact fix. Use `report.md` as the base for client deliverables; add a short executive summary at top.
7. **Fix** when asked — give complete paste-ready Liquid/HTML/JSON-LD. Shopify fixes usually go in `layout/theme.liquid`, `snippets/card-product.liquid`, `sections/main-product.liquid`, `templates/robots.txt.liquid`. See `references/shopify.md`.
8. **Verify** — re-run the script on the changed URLs; recommend URL Inspection → Request indexing and Rich Results Test.

## Myth filter — never sell these as ranking fixes
Meta keywords, keyword stuffing, keywords in domain/URL, TLD choice, word-count targets, subdomain vs subdirectory, PageRank chasing, "duplicate content penalty", heading count/order, E-E-A-T as a direct ranking factor. Google says not to focus on these (MYT-1..10).

## Writing rules
- Title: unique, accurate, ~50-60 chars, `Topic – Brand` (+ city for local).
- Meta description: 1-2 sentences, ~120-155 chars, unique, specific to the page.
- Alt text: what the image shows in context; `alt=""` only for decorative images.
- Anchor text: describes the target page; never bare "click here".
- Structured data must match visible content (price, availability, ratings).

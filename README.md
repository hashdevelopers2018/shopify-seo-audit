# Shopify SEO Audit — Claude skill + CLI

Audit any website, especially **Shopify stores**, against **Google's official SEO Starter Guide**, plus advanced checks for technical SEO, structured data, hreflang, performance and Shopify-specific issues.

Works two ways:
- **As a Claude skill**: ask Claude to "audit store.com for SEO" and it runs the crawl, filters out false positives, and writes a prioritised report with paste-ready Liquid fixes.
- **As a standalone CLI**: a single Python file using only the standard library, so there is nothing to install.

```bash
python3 shopify-seo-audit/scripts/seo_audit.py https://yourstore.com --crawl --md report.md
```

## What it checks (95+ rules)

| Area | Highlights |
|---|---|
| **Google Starter Guide** | titles, meta descriptions, canonical, noindex, descriptive URLs, h1/readability, alt text, anchor text, nofollow, video, structured data presence, viewport, lang, a myth filter for things Google says not to focus on |
| **Technical** | HTTPS & mixed content, redirect chains, 302 vs 301, HSTS, compression, TTFB, HTML weight |
| **Performance** | render-blocking scripts, third-party script count, lazy-loaded hero image, fetchpriority, missing width/height (CLS), srcset, preconnect, **Core Web Vitals from CrUX** via PageSpeed Insights (`--psi`) |
| **Structured data** | JSON-LD syntax, required/recommended properties for Product, Offer, AggregateRating, Review, BreadcrumbList, Article, Organization, LocalBusiness, VideoObject, FAQPage, WebSite; **price mismatch** against page meta; duplicate Product markup |
| **International** | hreflang code validity (`en-UK` ✗), self-reference, x-default, reciprocity |
| **Site crawl** | broken internal links, orphan pages, click depth, sitemap hygiene (non-200 / redirected / noindex / non-canonical URLs), pages missing from the sitemap, duplicate titles/descriptions/h1, canonical targets |
| **Shopify** | collection-aware product links, canonical test on `/collections/all/products/…` and `?variant=`, pagination canonicals, indexable filter/tag pages, legacy ScriptTag apps (`asyncLoad`), Product JSON-LD on product pages, unsized CDN images, default robots.txt.liquid rules, sitemap index children, `.myshopify.com` → primary domain redirect |
| **Dead product URLs** | deleted/archived products still linked from other sites, ranked by linking sites, existing redirect chains/loops, plus a ready-to-import Shopify `redirects.csv` (needs your Search Console or backlink export) |
| **AI crawlers** | which AI bots robots.txt blocks (GPTBot, ClaudeBot, PerplexityBot, Google-Extended…) |

Full rule list with IDs, thresholds and fixes: [`starter-guide.md`](shopify-seo-audit/references/starter-guide.md) · [`advanced.md`](shopify-seo-audit/references/advanced.md) · [`shopify.md`](shopify-seo-audit/references/shopify.md)

## Install as a Claude skill
1. Download `shopify-seo-audit.skill` from [Releases](../../releases).
2. Add it to Claude:
   - **Claude app**: upload the file in your skills settings (if your plan or organization allows custom skills).
   - **Claude Code**: unzip it into `~/.claude/skills/`.
3. Ask: *"Run a full SEO audit on mystore.com and give me a prioritised fix list."*

If Claude's sandbox blocks the site, allow the domain in your network settings, or run the CLI locally and share the report with Claude.

## CLI usage
```bash
S=shopify-seo-audit/scripts/seo_audit.py
python3 $S https://store.com/products/x                    # single page
python3 $S https://store.com --crawl --limit 500 \
        --md report.md --json report.json                  # full site
python3 $S https://store.com --crawl --psi --psi-limit 5   # + Core Web Vitals (set PSI_API_KEY)
python3 $S ./page.html                                     # local HTML
```
### Dead product URLs with backlinks
A crawl can't find deleted pages, so give the tool your old URLs:

```bash
# 1. Search Console → Pages → "Not found (404)" → Export
# 2. Search Console → Links → Top linked pages → Export   (adds linking-site counts)
python3 $S https://store.com --old-urls gsc-404.csv --old-urls top-linked.csv --redirects-dir out --md report.md
```
Ahrefs, Semrush and Moz CSVs and plain URL lists work too, because columns are detected by header name. You get:
- a report section ranking dead product URLs by linking sites, with a suggested target, confidence and reason for each
- `out/redirects.csv` (`Redirect from,Redirect to`, high-confidence rows only), to import in **Shopify admin → Content → Menus → URL redirects → Import**
- `out/redirects-review.csv` for medium, low and no-match rows to check by hand

The check is read-only, so the store is never changed. Shopify redirects only take effect when the old URL no longer loads a page, and archived or draft products need redirects just like deleted ones. *Idea by Andrew Blase Obrigewitsch.*

| Flag | Meaning |
|---|---|
| `--crawl` | sitemap (incl. Shopify sitemap index) + follow internal links |
| `--no-spider` | sitemap URLs only |
| `--include-query` | also crawl URLs with `?query` |
| `--limit N` | max URLs (default 300) |
| `--workers N` / `--delay S` | concurrency / politeness (default 4 / 0.2 s) |
| `--psi` `--psi-key` `--psi-limit` | PageSpeed Insights v5 (mobile) |
| `--old-urls FILE` | old URL export for the dead product URL check (repeatable) |
| `--redirects-dir DIR` | where `redirects.csv` and `redirects-review.csv` are written (default: current folder) |
| `--md` / `--json` | write a Markdown report / raw JSON |
| `--detail` | per-page findings in the console |

The crawler respects robots.txt, identifies itself with its own user agent, and throttles its requests. Only audit sites you own or have permission to audit.

**Scoring:** each page starts at 100. A high-severity issue costs 10 points, medium costs 4 and low costs 1. Info items are suggestions to review, not errors.

Sample report: [`examples/sample-report.md`](examples/sample-report.md)

## Tests
```bash
python3 -m unittest discover -s tests -v
```
Offline fixtures cover a deliberately broken Shopify product page, a clean article page, and mocked stores and exports for the dead product URL check: every input format, duplicates, 404/410/429, timeouts, existing redirects, loops, no-match URLs, missing link counts and the exact CSV headers.

## Credits & license
- Rules follow Google Search Central's [SEO Starter Guide](https://developers.google.com/search/docs/fundamentals/seo-starter-guide) (paraphrased; see Google's site for the original, licensed CC BY 4.0). This project is **not affiliated with or endorsed by Google or Shopify**.
- Dead product URLs with backlinks check (SHP-11): idea by Andrew Blase Obrigewitsch.
- Code: MIT © 2026 Hash Developers.

Built by **[Hash Developers](https://hashdevelopers.com)**, a Shopify development studio with 8+ years and 560+ stores built. Need the issues fixed? [Get in touch](https://hashdevelopers.com/contact.html).

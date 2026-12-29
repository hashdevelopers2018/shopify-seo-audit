# Shopify rules (SHP)

Detected automatically (`cdn.shopify.com`, `/cdn/shop/`, `Shopify.shop`).

## How Shopify creates duplicates
- Same product at `/products/handle`, `/collections/<any>/products/handle`, and `?variant=<id>`. Shopify canonicalises all to `/products/handle` — but only if the theme outputs `{{ canonical_url }}`.
- Collection filters (`?filter.v.*`, `?sort_by=`), tag pages (`/collections/x/tag`), paginated `?page=N`, `/collections/all`, `/collections/vendors?q=`, `/collections/types?q=`.
- `<shop>.myshopify.com` must 301 to the primary domain (Settings → Domains).

## Rules
| ID | Check | Sev | Fix |
|---|---|---|---|
| SHP-1 | Internal links to `/collections/x/products/y` | med | In `card-product.liquid` use `{{ card_product.url }}` without `\| within: collection` |
| SHP-2 | Crawl test: `/collections/all/products/<h>` and `?variant=` canonical must equal `/products/<h>` | high | `<link rel="canonical" href="{{ canonical_url }}">` in `theme.liquid` |
| SHP-3 | `?page=N` canonical → page 1 | low | Let `canonical_url` self-reference paginated pages |
| SHP-4 | Filter/sort/tag URLs indexable | low/info | `{% if current_tags %}<meta name="robots" content="noindex,follow">{% endif %}` for tag pages; add `Disallow: /collections/*?*filter*` and `/*sort_by*` in robots.txt.liquid for filters |
| SHP-5 | Legacy ScriptTag apps in `asyncLoad` | info/low (≥5) | Uninstall unused apps; ask vendors for app-embed blocks |
| SHP-6 | Product page without Product JSON-LD or price | high/med | Dawn: `{{ product \| structured_data }}` or custom JSON-LD |
| SHP-7 | Shopify CDN images without width | low | `{{ image \| image_url: width: 800 \| image_tag: widths: '400,800,1200', sizes: '(min-width: 990px) 50vw, 100vw' }}` |
| SHP-8 | Default robots rules missing / sitemap children missing | low/info | `robots.txt.liquid` must keep `{%- for group in robots.default_groups -%}{{ group.user_agent }}{%- for rule in group.rules -%}{{ rule }}{%- endfor -%}…` |
| SHP-9 | `.myshopify.com` not 301 to primary | high | Settings → Domains → set primary, redirect all |
| SHP-10 | No BreadcrumbList on product/collection | low | Add BreadcrumbList JSON-LD in `main-product` / `main-collection` |

## Dead product URLs with backlinks (SHP-11, SHP-12)
Idea by Andrew Blase Obrigewitsch.

Deleted, archived, draft or unpublished products return 404, but other sites keep linking to them. A crawl can't find
those pages, so the check reads old URLs the user exports (`--old-urls`, repeatable):

| Source | Where | Gives |
|---|---|---|
| Search Console 404s | Indexing → Pages → Not found (404) → Export | URLs |
| Search Console links | Links → External links → Top linked pages → Export | URLs + linking sites |
| Ahrefs / Semrush / Moz | Best by links, Broken backlinks, Indexed pages, Backlinks, Top pages | URLs + referring domains (or per-link rows) |
| Plain list | .txt/.csv, one URL per line | URLs |

Columns are found by header name (URL: `URL`, `Target page`, `Page URL`, `Target url`…; sites: `Linking sites`,
`Referring domains`…; per-link exports with `Source url` are counted as distinct linking domains). Missing counts are
reported as **unknown**, never 0.

How it works (read-only):
1. Strip domain, query, fragment, trailing slash; de-duplicate; keep the audited domain; product URLs only
   (`/collections/x/products/y` keeps its own row but is matched as `/products/y`). Other URLs are counted as skipped.
2. Request each URL hop by hop: 200 live (ignored) · 301/302/308 already redirected (SHP-12: loop or target 404 = high,
   chain = med) · 404/410 dead · 429/5xx/timeout retried with backoff, then **unverified** (never counted dead) ·
   password page = stop.
3. Suggest a target from live products/collections (`/products.json`, `/collections.json`, sitemap fallback):
   replacement product = **high**; closest collection by handle/title words, brand or product type = **medium/low**;
   otherwise blank. Never the homepage or `/collections/all`. Every target must return 200.
4. Severity: dead URL with external links = high, unknown links = med, no links = low.

Outputs: `redirects.csv` (`Redirect from,Redirect to`, relative paths, high only) and `redirects-review.csv`
(+ Confidence, Reason, Linking sites). Import: **Shopify admin → Content → Menus → URL redirects → Import**.
A Shopify redirect only works when the old URL no longer loads a page. Archived and draft products are hidden from the
storefront too, so they need redirects just like deleted ones.

## Snippets

**Canonical + pagination-safe robots (layout/theme.liquid `<head>`):**
```liquid
<link rel="canonical" href="{{ canonical_url }}">
{%- if template contains 'search' or current_tags or request.path contains '/collections/vendors' -%}
  <meta name="robots" content="noindex,follow">
{%- endif -%}
```

**Product JSON-LD with variants (sections/main-product.liquid):**
```liquid
<script type="application/ld+json">
{
  "@context": "https://schema.org",
  "@type": "Product",
  "name": {{ product.title | json }},
  "url": {{ request.origin | append: product.url | json }},
  "image": [{% for m in product.images limit: 5 %}{{ m | image_url: width: 1200 | prepend: 'https:' | json }}{% unless forloop.last %},{% endunless %}{% endfor %}],
  "description": {{ product.description | strip_html | strip_newlines | truncate: 500 | json }},
  "brand": {"@type": "Brand", "name": {{ product.vendor | json }}},
  "sku": {{ product.selected_or_first_available_variant.sku | json }},
  "offers": [{% for v in product.variants %}{
    "@type": "Offer",
    "sku": {{ v.sku | json }},
    "price": {{ v.price | divided_by: 100.0 | json }},
    "priceCurrency": {{ cart.currency.iso_code | json }},
    "availability": "https://schema.org/{% if v.available %}InStock{% else %}OutOfStock{% endif %}",
    "url": {{ request.origin | append: v.url | json }}
  }{% unless forloop.last %},{% endunless %}{% endfor %}]
}
</script>
```
If a reviews app (Judge.me, Loox, Yotpo…) also outputs Product JSON-LD, disable one (SCH-5) or merge ratings via the app's metafields.

**BreadcrumbList (product):**
```liquid
<script type="application/ld+json">
{"@context":"https://schema.org","@type":"BreadcrumbList","itemListElement":[
 {"@type":"ListItem","position":1,"name":"Home","item":{{ request.origin | json }}},
 {%- if collection -%}{"@type":"ListItem","position":2,"name":{{ collection.title | json }},"item":{{ request.origin | append: collection.url | json }}},{%- endif -%}
 {"@type":"ListItem","position":{% if collection %}3{% else %}2{% endif %},"name":{{ product.title | json }}}
]}
</script>
```

**Hero image (LCP) eager:**
```liquid
{{ section.settings.image | image_url: width: 1600 | image_tag: loading: 'eager', fetchpriority: 'high', widths: '600,1000,1600', sizes: '100vw' }}
```

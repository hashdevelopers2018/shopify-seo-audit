# Google SEO Starter Guide — Rule Checklist

`auto` = checked by `scripts/seo_audit.py`. `manual` = needs human/Claude judgment or Search Console.

## FIND — Help Google find your content
| ID | Rule | Check |
|---|---|---|
| FIND-1 | Site is indexed — test with `site:yourdomain.com` | manual |
| FIND-2 | Pages are reachable via links from already-known pages (internal links, promotion) | auto (internal link count) + manual |
| FIND-3 | Sitemap optional but useful; list URLs you care about. Most CMSes (Shopify, WP) auto-generate | auto (`--site`) |
| FIND-4 | Promotion matters more than a sitemap for discovery | manual |

## RENDER — Google sees the page like a user
| ID | Rule | Check |
|---|---|---|
| REN-1 | Do not block CSS/JS/images in robots.txt | auto (`--site`) |
| REN-2 | Verify with URL Inspection Tool in Search Console (rendered HTML + screenshot) | manual |
| REN-3 | Location-varying content: Googlebot crawls mostly from the US — confirm US visitors see key content (geo-redirects, region popups) | manual |

## BLOCK — Keep unwanted pages out
| ID | Rule | Check |
|---|---|---|
| BLK-1 | Use `noindex` (meta/X-Robots-Tag), password protection, or removal for pages that must not appear. robots.txt blocks crawling, not indexing | auto (flags noindex/nofollow meta + header) |

## ORG — Organize the site
| ID | Rule | Check |
|---|---|---|
| ORG-1 | Descriptive URLs with readable words, not random IDs (`/products/linen-kurta`, not `/p?id=8823`) | auto |
| ORG-2 | Large sites (thousands of URLs): group topics in directories (`/policies/`, `/blog/`) | manual |
| ORG-3 | Don't rush a restructure just for SEO | manual |
| ORG-4 | Breadcrumbs can derive from URL path | auto (BreadcrumbList schema presence) |

## DUP — Reduce duplicate content
| ID | Rule | Check |
|---|---|---|
| DUP-1 | One URL per piece of content | manual (variants, params, `/collections/x/products/y` on Shopify) |
| DUP-2 | 301-redirect non-preferred URLs; else `rel="canonical"` | auto (canonical present, absolute, single) |
| DUP-3 | Duplicates aren't a penalty, but waste crawl; Google picks a canonical if you don't | info |

## CONTENT — Make it interesting and useful
| ID | Rule | Check |
|---|---|---|
| CON-1 | Easy to read: clear writing, good spelling/grammar, paragraphs, headings | auto (h1 present, paragraph count) + manual |
| CON-2 | Unique/original — don't copy or lightly rehash others | manual |
| CON-3 | Up to date — refresh or remove stale pages | manual |
| CON-4 | Helpful, reliable, people-first; show expertise/experience, cite sources | manual |
| CON-5 | Anticipate varied search terms readers use | manual |
| CON-6 | No ads/interstitials that block or overwhelm content | auto (heuristic: modal/popup markers) + manual |

## LINK — Links
| ID | Rule | Check |
|---|---|---|
| LNK-1 | Link to relevant internal and external resources | auto (counts) |
| LNK-2 | Descriptive anchor text, not "click here" / empty / bare URL | auto |
| LNK-3 | `rel="nofollow"` (or `sponsored`/`ugc`) on untrusted/paid outbound links | manual (script lists external links) |
| LNK-4 | UGC (comments, forum posts): CMS should auto-add `nofollow`/`ugc` | manual |

## SERP — Title links & snippets
| ID | Rule | Check |
|---|---|---|
| SRP-1 | Every page has a `<title>` — unique, clear, concise, accurate | auto (present, length ~10–65 chars, duplicates across audited pages) |
| SRP-2 | Include brand/site name (and location for local) where useful | auto (heuristic) + manual |
| SRP-3 | Snippets mostly come from body text — write it well | manual |
| SRP-4 | Meta description: short (1–2 sentences), unique, page-specific | auto (present, ~50–160 chars, duplicates) |

## IMG — Images
| ID | Rule | Check |
|---|---|---|
| IMG-1 | High-quality, sharp images | manual |
| IMG-2 | Place images near relevant text | manual |
| IMG-3 | Descriptive `alt` text | auto (missing / empty / filename-like alt) |

## VID — Videos
| ID | Rule | Check |
|---|---|---|
| VID-1 | High-quality video on a standalone page, near relevant text | auto (detect video/iframe embeds) + manual |
| VID-2 | Descriptive video title and description | manual (VideoObject schema check auto) |

## PROMO — Promotion
| ID | Rule | Check |
|---|---|---|
| PRO-1 | Social, community, ads, word of mouth, print, newsletters (opt-in) | manual |
| PRO-2 | Don't overpromote — fatigue and may look manipulative | manual |

## MYTH — Don't focus on (flag, don't "fix")
| ID | Item | Check |
|---|---|---|
| MYT-1 | `meta keywords` — unused by Google | auto (info) |
| MYT-2 | Keyword stuffing — harmful, spam policy | auto (top-term density heuristic) |
| MYT-3 | Keywords in domain/URL — tiny effect | info |
| MYT-4 | TLD — only slight for country targeting | info |
| MYT-5 | Word count — no min/max | info |
| MYT-6 | Subdomain vs subdirectory — business choice | info |
| MYT-7 | PageRank — one signal of many | info |
| MYT-8 | Duplicate "penalty" — doesn't exist | info |
| MYT-9 | Heading count/order — no ranking effect; keep semantic for a11y | info |
| MYT-10 | E-E-A-T — not a ranking factor | info |

## NEXT — Next steps
| ID | Rule | Check |
|---|---|---|
| NXT-1 | Set up Search Console, monitor reports | manual |
| NXT-2 | Structured data (JSON-LD) to qualify for rich results; must be valid | auto (presence + JSON parse + @type list) |
| NXT-3 | Maintain over time: site moves, multilingual/hreflang | auto (hreflang presence) + manual |
| NXT-4 | Stay informed: Search Central blog, forum, YouTube | info |

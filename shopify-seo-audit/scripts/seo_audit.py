#!/usr/bin/env python3
"""
shopify-seo-audit — SEO audit based on Google's SEO Starter Guide, plus advanced
technical, structured-data, international, performance and Shopify-specific checks.
Python 3.9+, standard library only.

Examples
  seo_audit.py https://example.com/page                       # one page
  seo_audit.py ./page.html                                    # local file
  seo_audit.py https://store.com --crawl --limit 200 --md report.md --json report.json
  seo_audit.py https://store.com --crawl --psi --psi-limit 5  # + PageSpeed / CrUX field data

Rule IDs are documented in references/*.md.
"""
import argparse, csv, gzip, io, json, os, re, sys, time, zlib, threading
import urllib.request, urllib.parse, urllib.robotparser, urllib.error
from collections import Counter, defaultdict, deque
from concurrent.futures import ThreadPoolExecutor
from html.parser import HTMLParser

VERSION = "2.1.0"
UA_DEFAULT = f"Mozilla/5.0 (compatible; ShopifySEOAudit/{VERSION}; +https://github.com/hashdevelopers2018/shopify-seo-audit)"
SEV_W = {"high": 10, "med": 4, "low": 1, "info": 0}
ORDER = {"high": 0, "med": 1, "low": 2, "info": 3}
GENERIC_ANCHORS = {"click here", "here", "read more", "more", "learn more", "link", "this", "this page",
                   "go", "details", "continue", "view", "shop now", "click"}
STOP = set("""a an the and or of to in on for with by at from is are was were be been it this that these those
as your you our we i my me us they them their its not no but if then so than can will just all any some more
most other into over under about up out new also has have had do does did how what when where which who why
per via vs get one two""".split())
SKIP_EXT = re.compile(r"\.(jpe?g|png|gif|webp|avif|svg|ico|pdf|zip|mp4|webm|mp3|css|js|json|xml|txt|woff2?|ttf)$", re.I)
SCHEMA_RULES = {  # type: (required, recommended); "a|b" = either
    "Product": (["name"], ["image", "offers", "description", "brand", "sku|gtin|gtin13|gtin12|mpn"]),
    "Offer": (["price|priceSpecification", "priceCurrency|priceSpecification"], ["availability", "url"]),
    "AggregateOffer": (["lowPrice", "priceCurrency"], ["highPrice", "offerCount"]),
    "AggregateRating": (["ratingValue", "reviewCount|ratingCount"], []),
    "Review": (["author", "reviewRating"], []),
    "BreadcrumbList": (["itemListElement"], []),
    "Article": (["headline"], ["image", "datePublished", "dateModified", "author"]),
    "BlogPosting": (["headline"], ["image", "datePublished", "dateModified", "author"]),
    "NewsArticle": (["headline"], ["image", "datePublished", "dateModified", "author"]),
    "Organization": (["name"], ["url", "logo", "sameAs"]),
    "LocalBusiness": (["name", "address"], ["telephone", "openingHoursSpecification", "geo", "url"]),
    "VideoObject": (["name", "thumbnailUrl", "uploadDate"], ["description", "contentUrl|embedUrl", "duration"]),
    "FAQPage": (["mainEntity"], []),
    "WebSite": (["name", "url"], []),
}
LOCAL_SUBTYPES = {"Store", "ClothingStore", "ProfessionalService", "Restaurant", "HomeAndConstructionBusiness",
                  "HealthAndBeautyBusiness", "AutomotiveBusiness", "FoodEstablishment", "JewelryStore"}
AI_BOTS = ["GPTBot", "OAI-SearchBot", "ChatGPT-User", "ClaudeBot", "Claude-SearchBot", "PerplexityBot",
           "Google-Extended", "CCBot", "Applebot-Extended", "Bytespider"]
HREFLANG_RE = re.compile(r"^(x-default|[a-z]{2,3}(-[a-z]{4})?(-([a-z]{2}|\d{3}))?)$", re.I)

FIX = {
    "SRP-1": "Write a unique, specific <title> per page (~50-60 chars): 'Primary topic – Brand'.",
    "SRP-2": "Append the brand (and city for local businesses) to titles where it fits.",
    "SRP-4": "Write a unique 1-2 sentence meta description (~120-155 chars) summarising this page.",
    "BLK-1": "Remove noindex/nofollow unless the page must stay out of Search.",
    "DUP-1": "Serve each piece of content on one URL; 301 the variants.",
    "DUP-2": "Add one absolute self-referencing rel=canonical (or 301 duplicates).",
    "ORG-1": "Use readable, hyphenated words in URLs.",
    "CON-1": "Give the page one clear <h1> and break text into paragraphs/headings.",
    "CON-6": "Make sure popups don't cover main content on load, especially on mobile.",
    "LNK-2": "Replace generic anchors with text describing the target page; add alt to linked images.",
    "LNK-3": "Add rel=nofollow/sponsored/ugc to untrusted, paid or user-generated outbound links.",
    "IMG-3": "Write descriptive alt text; use alt=\"\" only for decorative images.",
    "VID-2": "Add VideoObject JSON-LD with name, thumbnailUrl, uploadDate, description.",
    "MYT-1": "Optional: remove meta keywords (Google ignores it).",
    "MYT-2": "Rewrite naturally; vary vocabulary instead of repeating the keyword.",
    "NXT-2": "Add valid JSON-LD for the page type; validate in the Rich Results Test.",
    "NXT-3": "Set <html lang> and hreflang for language/region variants.",
    "REN-1": "Allow Googlebot to fetch CSS/JS/images in robots.txt.",
    "REN-3": "Add <meta name=viewport content='width=device-width, initial-scale=1'>.",
    "FIND-2": "Link to this page from relevant pages (nav, collections, related content).",
    "FIND-3": "Publish an XML sitemap and submit it in Search Console.",
    "TEC-1": "Serve every resource over HTTPS.",
    "TEC-2": "Point links/redirects straight at the final URL (single 301 hop).",
    "TEC-3": "Send Strict-Transport-Security header.",
    "TEC-4": "Enable gzip or Brotli compression for HTML.",
    "TEC-5": "Update internal links to the final destination URL instead of redirecting URLs.",
    "TEC-6": "Use 301/308 for permanent moves; 302/307 only for temporary ones.",
    "PRF-1": "Reduce server response time (caching, fewer apps, lighter Liquid loops).",
    "PRF-2": "Shrink HTML: trim inline JSON/SVG, remove unused sections and app snippets.",
    "PRF-3": "Add defer/async to non-critical <head> scripts.",
    "PRF-4": "Audit third-party scripts; remove unused apps/pixels, load the rest after interaction.",
    "PRF-5": "Add width/height (or aspect-ratio) to images to prevent layout shift.",
    "PRF-6": "Don't lazy-load the hero/LCP image; give it fetchpriority=high.",
    "PRF-7": "Serve responsive images with srcset/sizes (Shopify: image_url + image_tag widths).",
    "PRF-8": "Add preconnect for critical third-party origins (fonts, CDN).",
    "CWV-1": "Improve LCP: optimise hero image, cut render-blocking JS/CSS, faster TTFB.",
    "CWV-2": "Improve INP: break up long JS tasks, defer app scripts, reduce DOM size.",
    "CWV-3": "Improve CLS: reserve space for images, embeds, banners and fonts.",
    "SOC-1": "Add og:title, og:description, og:image, og:url and twitter:card.",
    "INT-1": "Use valid ISO codes in hreflang (e.g. en-GB not en-UK) with absolute URLs.",
    "INT-2": "Each hreflang set must include a self-reference (and ideally x-default).",
    "INT-3": "hreflang must be reciprocal: every alternate must link back.",
    "SCH-1": "Fix JSON-LD syntax errors.",
    "SCH-2": "Add the required properties for this schema type.",
    "SCH-3": "Add recommended properties to improve rich-result eligibility.",
    "SCH-4": "Keep structured-data price/availability identical to what the page shows.",
    "SCH-5": "Output one Product entity per product page (remove duplicate theme/app markup).",
    "SCH-6": "Use schema.org URLs for availability, e.g. https://schema.org/InStock.",
    "SCH-7": "FAQ rich results only show for well-known gov/health sites; keep FAQ markup only if useful.",
    "SHP-1": "In product cards use {{ product.url }} not '| within: collection' so links hit /products/handle.",
    "SHP-2": "Canonical on collection-aware and ?variant= URLs must be the clean /products/handle URL.",
    "SHP-3": "Paginated collections (?page=N) should self-canonicalise, not point to page 1.",
    "SHP-4": "noindex or canonicalise filter/sort URLs; keep tag pages out of the index unless curated.",
    "SHP-5": "Remove leftover ScriptTag apps (asyncLoad); uninstall unused apps fully.",
    "SHP-6": "Product pages need Product + Offer JSON-LD (price, currency, availability).",
    "SHP-7": "Request sized images from Shopify CDN (image_url: width:) instead of originals.",
    "SHP-8": "Restore Shopify default robots rules in robots.txt.liquid (keep {{ group.rules }}).",
    "SHP-9": "The .myshopify.com domain must 301 to the primary domain.",
    "SHP-10": "Add BreadcrumbList JSON-LD on product and collection pages.",
    "SHP-11": "Review redirects.csv / redirects-review.csv, then import: Content → Menus → URL redirects → Import.",
    "SHP-12": "Edit the existing redirect so it points straight at a live page (one hop, no loop).",
    "SIT-1": "Fix or remove broken internal links.",
    "SIT-2": "Link orphan pages from navigation, collections or related content.",
    "SIT-3": "Sitemap should only list 200, indexable, self-canonical URLs.",
    "SIT-4": "Add important indexable pages to the sitemap.",
    "SIT-5": "Make each title/description/h1 unique across the site.",
    "SIT-6": "Keep key pages within 3 clicks of the homepage.",
    "SIT-7": "Canonical targets must return 200.",
    "TEC-7": "Optional: turn off Cloudflare Email Obfuscation or exclude /cdn-cgi/ from crawl reports.",
    "AI-1": "Decide per AI crawler whether to allow; Google-Extended doesn't affect Google Search.",
}


# ---------------------------------------------------------------- fetching
class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


OPENER = urllib.request.build_opener(_NoRedirect)


def fetch(url, ua, max_redirects=10, timeout=25, read=True):
    """GET with manual redirects. Returns dict: url, status, headers, body, chain, ttfb, total, wire_bytes."""
    chain, cur = [], url
    for _ in range(max_redirects + 1):
        req = urllib.request.Request(cur, headers={"User-Agent": ua, "Accept-Encoding": "gzip, deflate",
                                                   "Accept": "text/html,application/xhtml+xml,*/*;q=0.8"})
        t0 = time.time()
        try:
            r = OPENER.open(req, timeout=timeout)
            code = r.status
        except urllib.error.HTTPError as e:
            r, code = e, e.code
        ttfb = time.time() - t0
        hdrs = {k.lower(): v for k, v in r.headers.items()}
        if code in (301, 302, 303, 307, 308) and "location" in hdrs:
            chain.append((code, cur))
            cur = urllib.parse.urljoin(cur, hdrs["location"])
            r.close()
            continue
        raw = r.read() if read else b""
        total = time.time() - t0
        wire = len(raw)
        enc = hdrs.get("content-encoding", "")
        try:
            if "gzip" in enc: raw = gzip.decompress(raw)
            elif "deflate" in enc: raw = zlib.decompress(raw)
        except Exception:
            pass
        cs = r.headers.get_content_charset() or "utf-8"
        return {"url": cur, "status": code, "headers": hdrs, "body": raw.decode(cs, "replace"), "chain": chain,
                "ttfb": ttfb, "total": total, "wire_bytes": wire}
    raise RuntimeError(f"Too many redirects from {url}")


def load_target(t, ua):
    if re.match(r"https?://", t):
        return fetch(t, ua)
    with open(t, encoding="utf-8", errors="replace") as fh:
        body = fh.read()
    return {"url": t, "status": None, "headers": {}, "body": body, "chain": [], "ttfb": None, "total": None,
            "wire_bytes": len(body.encode())}


# ---------------------------------------------------------------- parsing
class Parser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.title = None; self._in_title = False; self.in_head = True
        self.metas, self.links, self.imgs, self.anchors, self.scripts = [], [], [], [], []
        self.headings, self._h, self._a = [], None, None
        self.jsonld, self._in_ld, self._ld = [], False, ""
        self.text, self._skip, self.paragraphs = [], 0, 0
        self.videos, self.iframes, self.html_lang, self.popup_hints = 0, [], None, 0
        self.mixed = []

    def handle_starttag(self, tag, attrs):
        a = {k.lower(): (v or "") for k, v in attrs}
        cls = (a.get("class", "") + " " + a.get("id", "")).lower()
        if re.search(r"popup|interstitial|newsletter-modal|modal-overlay|exit-intent", cls):
            self.popup_hints += 1
        if tag == "body": self.in_head = False
        for attr in ("src", "href"):
            v = a.get(attr, "")
            if v.startswith("http://") and (tag in ("img", "script", "iframe", "source", "video", "audio") or
                                            (tag == "link" and "stylesheet" in a.get("rel", ""))):
                self.mixed.append(v)
        if tag == "html": self.html_lang = a.get("lang")
        elif tag == "title" and self.title is None: self._in_title = True; self.title = ""
        elif tag == "meta": self.metas.append(a)
        elif tag == "link": a["_head"] = self.in_head; self.links.append(a)
        elif tag == "img": a["_idx"] = len(self.imgs); self.imgs.append(a)
        elif tag == "a":
            self._a = {"href": a.get("href", ""), "rel": a.get("rel", ""), "text": "",
                       "aria": a.get("aria-label", ""), "title": a.get("title", ""), "img_alt": None}
        elif tag in ("h1", "h2", "h3", "h4", "h5", "h6"): self._h = [tag, ""]
        elif tag == "p": self.paragraphs += 1
        elif tag == "video": self.videos += 1
        elif tag == "iframe": self.iframes.append(a.get("src", "") or a.get("data-src", ""))
        elif tag == "script":
            typ = a.get("type", "").lower()
            if "ld+json" in typ: self._in_ld = True; self._ld = ""
            else:
                self._skip += 1
                if a.get("src"):
                    self.scripts.append({"src": a["src"], "async": "async" in a, "defer": "defer" in a,
                                         "module": typ == "module", "head": self.in_head})
        elif tag in ("style", "noscript", "template", "svg"): self._skip += 1
        if tag == "img" and self._a is not None:
            self._a["img_alt"] = a.get("alt", "")

    def handle_endtag(self, tag):
        if tag == "title": self._in_title = False
        elif tag == "head": self.in_head = False
        elif tag == "a" and self._a is not None: self.anchors.append(self._a); self._a = None
        elif self._h and tag == self._h[0]:
            self.headings.append((self._h[0], re.sub(r"\s+", " ", self._h[1]).strip())); self._h = None
        elif tag == "script":
            if self._in_ld: self.jsonld.append(self._ld); self._in_ld = False
            elif self._skip: self._skip -= 1
        elif tag in ("style", "noscript", "template", "svg") and self._skip: self._skip -= 1

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag in ("svg",) and self._skip: self._skip -= 1

    def handle_data(self, d):
        if self._in_ld: self._ld += d; return
        if self._in_title: self.title += d
        if self._skip: return
        if self._a is not None: self._a["text"] += d
        if self._h: self._h[1] += d
        self.text.append(d)


def add(out, rid, sev, msg):
    out.append({"rule": rid, "severity": sev, "msg": msg})


def norm(u):
    u = u.split("#")[0]
    p = urllib.parse.urlparse(u)
    return urllib.parse.urlunparse((p.scheme.lower(), p.netloc.lower(), p.path or "/", "", p.query, ""))


def jsonld_entities(blocks, f):
    ents = []
    for raw in blocks:
        raw = raw.strip()
        if not raw: continue
        try:
            d = json.loads(raw)
        except Exception as e:
            try:  # tolerate trailing commas/control chars common in themes
                d = json.loads(re.sub(r",\s*([}\]])", r"\1", re.sub(r"[\x00-\x1f]", " ", raw)))
                add(f, "SCH-1", "med", f"JSON-LD only parses after cleanup (trailing comma/control chars): {e}")
            except Exception:
                add(f, "SCH-1", "high", f"Invalid JSON-LD: {e}")
                continue
        stack = [d]
        while stack:
            x = stack.pop()
            if isinstance(x, dict):
                if "@type" in x: ents.append(x)
                stack += [v for v in x.values() if isinstance(v, (dict, list))]
            elif isinstance(x, list):
                stack += x
    return ents


def types_of(e):
    t = e.get("@type")
    return t if isinstance(t, list) else [t]


def has(e, spec):
    return any(e.get(k) not in (None, "", [], {}) for k in spec.split("|"))


# ---------------------------------------------------------------- page audit
def analyze(resp, opts):
    html, final_url, headers, status = resp["body"], resp["url"], resp["headers"], resp["status"]
    f = []
    is_url = final_url.startswith("http")
    up = urllib.parse.urlparse(final_url)
    host, path = up.netloc.lower(), up.path or "/"
    ctype = headers.get("content-type", "text/html")
    page = {"url": final_url, "requested": resp.get("requested", final_url), "status": status,
            "chain": resp["chain"], "ttfb": resp["ttfb"], "findings": f, "links": [], "html": "html" in ctype}
    if status and status >= 400:
        add(f, "FIND-2", "high", f"HTTP {status}")
        return page
    if "html" not in ctype:
        return page

    p = Parser()
    try:
        p.feed(html)
    except Exception as e:
        add(f, "CON-1", "low", f"HTML parse problem: {e}")

    def meta(n):
        n = n.lower()
        for m in p.metas:
            if m.get("name", "").lower() == n or m.get("property", "").lower() == n:
                return m.get("content", "")
        return None

    shopify = "cdn.shopify.com" in html or "Shopify.shop" in html or "/cdn/shop/" in html
    shop_m = re.search(r'Shopify\.shop\s*=\s*"([^"]+)"', html)
    page.update(shopify=shopify, shop=shop_m.group(1) if shop_m else None)
    site_name = meta("og:site_name") or ""

    # ---- Starter guide: title & snippet
    title = re.sub(r"\s+", " ", p.title or "").strip()
    desc = meta("description")
    if not title: add(f, "SRP-1", "high", "Missing <title>")
    else:
        if len(title) < 10: add(f, "SRP-1", "med", f"Title very short ({len(title)} chars): {title!r}")
        if len(title) > 65: add(f, "SRP-1", "low", f"Title long ({len(title)} chars), may be truncated: {title!r}")
        if not site_name and not re.search(r"[|\-–—:·]", title):
            add(f, "SRP-2", "info", f"Title has no brand separator: {title!r}")
    if desc is None: add(f, "SRP-4", "med", "Missing meta description")
    elif not desc.strip(): add(f, "SRP-4", "med", "Empty meta description")
    else:
        L = len(desc.strip())
        if L < 50: add(f, "SRP-4", "low", f"Meta description short ({L} chars)")
        if L > 160: add(f, "SRP-4", "low", f"Meta description long ({L} chars)")
    if meta("keywords") is not None: add(f, "MYT-1", "info", "meta keywords present — Google ignores it")

    # ---- Indexing directives
    robots = ((meta("robots") or "") + " " + (meta("googlebot") or "")).lower()
    xrt = headers.get("x-robots-tag", "").lower()
    noindex = "noindex" in robots or "noindex" in xrt or "none" in robots.split(",")
    if noindex: add(f, "BLK-1", "high", f"noindex (meta='{robots.strip()}' header='{xrt}') — intended?")
    if re.search(r"\bnofollow\b", robots): add(f, "BLK-1", "med", "Page-level meta nofollow")

    # ---- Canonical
    canon = [urllib.parse.urljoin(final_url, l.get("href", "")) for l in p.links
             if "canonical" in l.get("rel", "").lower().split()]
    canon_raw = [l.get("href", "") for l in p.links if "canonical" in l.get("rel", "").lower().split()]
    canonical = canon[0] if canon else None
    if not canon: add(f, "DUP-2", "med", "No rel=canonical")
    elif len(set(canon)) > 1: add(f, "DUP-2", "high", f"Multiple different canonicals: {canon}")
    else:
        if not canon_raw[0].startswith("http"): add(f, "DUP-2", "low", f"Canonical not absolute: {canon_raw[0]}")
        if is_url and norm(canonical) != norm(final_url):
            add(f, "DUP-2", "info", f"Canonical points elsewhere: {canonical}")
            if noindex: add(f, "DUP-2", "low", "noindex + canonical to another URL = mixed signals; pick one")
    page.update(canonical=canonical, noindex=noindex)

    # ---- URL structure
    if is_url:
        segs = [s for s in path.split("/") if s]
        if any(re.fullmatch(r"[0-9a-f]{12,}|\d{6,}", s, re.I) for s in segs) or re.search(r"[?&](id|pid)=", final_url):
            add(f, "ORG-1", "low", f"URL looks ID-based: {path}")
        if "_" in path: add(f, "ORG-1", "info", "Underscores in URL; hyphens separate words better")
        if re.search(r"[A-Z]", path): add(f, "ORG-1", "info", "Uppercase in URL path; risk of duplicate case variants")

    # ---- Content
    h1 = [h[1] for h in p.headings if h[0] == "h1"]
    if not h1: add(f, "CON-1", "low", "No <h1>")
    elif len(h1) > 1: add(f, "CON-1", "info", f"{len(h1)} <h1> elements (fine for Search, check it reads well): {h1[:3]}")
    if p.paragraphs == 0: add(f, "CON-1", "low", "No <p> paragraphs")
    body = re.sub(r"https?://\S+|\b[\w-]+(\.[\w-]+)*\.(com|in|co|net|org|io|store|shop|app)\b", " ",
                  " ".join(p.text).lower())
    words = re.findall(r"[a-zA-Z\u00C0-\u024F]{3,}", body)
    content = [w for w in words if w not in STOP]
    if len(content) > 150:
        top, n = Counter(content).most_common(1)[0]
        dens = n / len(content)
        if dens > 0.08: add(f, "MYT-2", "med", f"Possible keyword stuffing: '{top}' = {dens:.1%} of content words")
        elif dens > 0.06: add(f, "MYT-2", "info", f"High repetition: '{top}' = {dens:.1%}")
    if p.popup_hints: add(f, "CON-6", "info", f"{p.popup_hints} popup/modal markers — check they don't block content")

    # ---- Links
    internal, external, bad_anchor, ext_follow, coll_prod = [], 0, [], [], set()
    for a in p.anchors:
        href = a["href"].strip()
        if not href or href.startswith(("#", "javascript:", "mailto:", "tel:", "sms:", "whatsapp:")): continue
        absu = urllib.parse.urljoin(final_url, href) if is_url else href
        h = urllib.parse.urlparse(absu).netloc.lower()
        if is_url and h and h != host and not h.endswith("." + host.removeprefix("www.")):
            external += 1
            if not re.search(r"nofollow|sponsored|ugc", a["rel"]): ext_follow.append(absu)
        else:
            internal.append(norm(absu))
            if re.search(r"/collections/[^/]+/products/", absu): coll_prod.add(urllib.parse.urlparse(absu).path)
        label = re.sub(r"\s+", " ", a["text"]).strip().lower() or a["aria"].strip().lower() \
            or a["title"].strip().lower() or (a["img_alt"] or "").strip().lower()
        if not label: bad_anchor.append((href, "(empty — no text, aria-label or img alt)"))
        elif label in GENERIC_ANCHORS or re.fullmatch(r"https?://\S+", label): bad_anchor.append((href, label))
    page["links"] = sorted(set(internal))
    if any("/cdn-cgi/l/email-protection" in l for l in internal):
        add(f, "TEC-7", "info", "Cloudflare Email Obfuscation rewrites mailto links to /cdn-cgi/ (404 without JS)")
    if not internal: add(f, "FIND-2", "med", "No internal links on page")
    for h_, t in bad_anchor[:10]: add(f, "LNK-2", "low", f"Non-descriptive anchor '{t}' -> {h_}")
    if len(bad_anchor) > 10: add(f, "LNK-2", "low", f"...and {len(bad_anchor) - 10} more non-descriptive anchors")
    if ext_follow: add(f, "LNK-3", "info", f"{len(ext_follow)} followed external links — confirm trusted: {ext_follow[:4]}")

    # ---- Images
    miss = [i.get("src") or i.get("data-src", "") for i in p.imgs if "alt" not in i]
    fname = [i.get("alt") for i in p.imgs if re.search(
        r"\.(jpe?g|png|webp|gif|avif)$|^(img|image|dsc|photo|untitled)[-_ ]?\d*$", i.get("alt", ""), re.I)]
    if miss: add(f, "IMG-3", "med", f"{len(miss)} images missing alt: {miss[:4]}")
    if fname: add(f, "IMG-3", "low", f"Filename-like alt text: {fname[:4]}")
    real = [i for i in p.imgs if not (i.get("src", "").startswith("data:") or i.get("src", "").endswith(".svg"))]
    nodim = [i.get("src") or i.get("data-src", "") for i in real
             if not (i.get("width") and i.get("height")) and "aspect-ratio" not in i.get("style", "")]
    if nodim: add(f, "PRF-5", "low", f"{len(nodim)} images without width/height (CLS risk): {nodim[:3]}")
    hero = next((i for i in real[:3] if not re.search(r"logo|icon|badge|payment|flag", (i.get("src", "") + i.get("alt", "")
                + i.get("class", "")).lower()) and (not i.get("width") or int(re.sub(r"\D", "", i.get("width")) or 0) >= 300)), None)
    if hero is not None:
        if hero.get("loading", "").lower() == "lazy":
            add(f, "PRF-6", "low", f"First large image is lazy-loaded — if above the fold, load it eagerly: "
                                   f"{(hero.get('src') or '')[:100]}")
        elif hero.get("fetchpriority", "").lower() != "high":
            add(f, "PRF-6", "info", "First large image lacks fetchpriority=high (if it is the LCP element)")
    nosrcset = [i for i in real if not i.get("srcset") and not i.get("data-srcset")]
    if len(real) >= 3 and len(nosrcset) / len(real) > 0.5:
        add(f, "PRF-7", "low", f"{len(nosrcset)}/{len(real)} images without srcset (not responsive)")
    if shopify:
        big = [i.get("src", "") for i in real if "/cdn/shop/" in i.get("src", "") or "cdn.shopify.com" in i.get("src", "")]
        unsized = [s for s in big if not re.search(r"[?&]width=|_\d+x\d*[._]|_\d*x\d+[._]", s)]
        if unsized: add(f, "SHP-7", "low", f"{len(unsized)} Shopify CDN images requested without a width: {unsized[:2]}")

    # ---- Video
    vids = p.videos + sum(1 for s in p.iframes if re.search(r"youtube|vimeo|wistia|loom", s))

    # ---- Structured data
    ents = jsonld_entities(p.jsonld, f)
    tset = Counter(t for e in ents for t in types_of(e) if t)
    page["schema_types"] = sorted(tset)
    for e in ents:
        for t in types_of(e):
            key = "LocalBusiness" if t in LOCAL_SUBTYPES else t
            if key not in SCHEMA_RULES: continue
            req, rec = SCHEMA_RULES[key]
            missing = [r for r in req if not has(e, r)]
            if key in ("Offer", "AggregateOffer") and not ({"Product", "ProductGroup"} & set(tset)):
                continue  # service/catalog offers: price not required
            if key == "Offer" and missing and "AggregateOffer" in tset: missing = []
            if missing: add(f, "SCH-2", "med", f"{t} missing required: {missing}")
            mrec = [r for r in rec if not has(e, r)]
            if mrec: add(f, "SCH-3", "info", f"{t} missing recommended: {mrec}")
            if key in ("Offer", "AggregateOffer") and e.get("availability") and \
                    not re.match(r"https?://schema\.org/", str(e["availability"])):
                add(f, "SCH-6", "low", f"availability not a schema.org URL: {e['availability']}")
            if key == "BreadcrumbList":
                items = e.get("itemListElement") or []
                items = items if isinstance(items, list) else [items]
                bad = [i for i in items[:-1] if isinstance(i, dict) and not (i.get("position") and i.get("name") or
                       isinstance(i.get("item"), dict)) ]
                if bad: add(f, "SCH-2", "low", f"BreadcrumbList has {len(bad)} items missing position/name")
            if key == "FAQPage": add(f, "SCH-7", "info", "FAQPage rich results are limited to authoritative gov/health sites")
    if p.jsonld == [] and not ents: add(f, "NXT-2", "low", "No JSON-LD structured data")
    if vids and "VideoObject" not in tset: add(f, "VID-2", "info", f"{vids} video embed(s) without VideoObject schema")
    is_product = bool(re.search(r"/products/[^/]+/?$", path))
    products = [e for e in ents if "Product" in types_of(e) or "ProductGroup" in types_of(e)]
    if is_product and len([e for e in products if "Product" in types_of(e)]) > 1 and "ProductGroup" not in tset:
        add(f, "SCH-5", "med", f"{len(products)} Product entities on one product page (theme + app duplicate?)")
    offer_prices = set()
    for e in ents:
        if set(types_of(e)) & {"Offer", "AggregateOffer"}:
            for k in ("price", "lowPrice", "highPrice"):
                try: offer_prices.add(round(float(str(e.get(k)).replace(",", "")), 2))
                except Exception: pass
    og_price = meta("product:price:amount") or meta("og:price:amount")
    if og_price and offer_prices:
        try:
            op = round(float(og_price.replace(",", "")), 2)
            if op not in offer_prices:
                add(f, "SCH-4", "med", f"Page price meta {op} not found in JSON-LD offers {sorted(offer_prices)[:5]}")
        except ValueError:
            pass

    # ---- Social / international / mobile
    og_missing = [k for k in ("og:title", "og:description", "og:image", "og:url") if not meta(k)]
    if og_missing: add(f, "SOC-1", "low", f"Missing Open Graph tags: {og_missing}")
    if not meta("twitter:card"): add(f, "SOC-1", "info", "No twitter:card")
    if not p.html_lang: add(f, "NXT-3", "low", "<html> has no lang attribute")
    alts = {l.get("hreflang"): urllib.parse.urljoin(final_url, l.get("href", "")) for l in p.links
            if l.get("hreflang") and "alternate" in l.get("rel", "")}
    page["hreflang"] = alts
    if alts:
        badc = [c for c in alts if not HREFLANG_RE.match(c) or c.lower() in ("en-uk",)]
        if badc: add(f, "INT-1", "med", f"Invalid hreflang codes: {badc} (e.g. use en-GB, not en-UK)")
        rel = [l.get("href", "") for l in p.links if l.get("hreflang") and not l.get("href", "").startswith("http")]
        if rel: add(f, "INT-1", "low", f"Relative hreflang URLs: {rel[:3]}")
        selfref = {norm(u) for u in alts.values()} & {norm(final_url), norm(canonical or final_url)}
        if not selfref: add(f, "INT-2", "med", "hreflang set has no self-reference")
        if "x-default" not in {c.lower() for c in alts}: add(f, "INT-2", "info", "hreflang set without x-default")
    if not meta("viewport"): add(f, "REN-3", "med", "No meta viewport")

    # ---- Technical / security
    if is_url:
        if up.scheme != "https": add(f, "TEC-1", "high", "Page not served over HTTPS")
        if p.mixed: add(f, "TEC-1", "med", f"{len(p.mixed)} mixed-content (http://) resources: {p.mixed[:3]}")
        if up.scheme == "https" and "strict-transport-security" not in headers:
            add(f, "TEC-3", "low", "No Strict-Transport-Security header")
        if len(resp["chain"]) > 1: add(f, "TEC-2", "med", f"Redirect chain ({len(resp['chain'])} hops): "
                                     + " -> ".join(f"{c}:{u}" for c, u in resp["chain"]) + f" -> {final_url}")
        temp = [u for c, u in resp["chain"] if c in (302, 307)]
        if temp: add(f, "TEC-6", "low", f"Temporary redirect (302/307) from {temp[0]}")
        size = len(html.encode())
        if size > 10_000 and not headers.get("content-encoding"):
            add(f, "TEC-4", "med", "HTML not compressed (no gzip/br)")
        if resp["ttfb"] is not None:
            if resp["ttfb"] > 1.8: add(f, "PRF-1", "high", f"Slow server response: TTFB ~{resp['ttfb']:.2f}s")
            elif resp["ttfb"] > 0.8: add(f, "PRF-1", "med", f"TTFB ~{resp['ttfb']:.2f}s (aim < 0.8s)")
        if size > 1_000_000: add(f, "PRF-2", "med", f"HTML is {size/1e6:.1f} MB uncompressed")
        elif size > 500_000: add(f, "PRF-2", "low", f"HTML is {size/1e3:.0f} KB uncompressed")
        page["html_kb"] = round(size / 1000)

    # ---- Scripts / third parties
    blocking = [s["src"] for s in p.scripts if s["head"] and not (s["async"] or s["defer"] or s["module"])]
    if blocking: add(f, "PRF-3", "med" if len(blocking) > 2 else "low",
                     f"{len(blocking)} render-blocking scripts in <head>: {blocking[:3]}")
    fp_hosts = {host, "cdn.shopify.com", "monorail-edge.shopifysvc.com"}
    tp = Counter()
    for s in p.scripts:
        h = urllib.parse.urlparse(urllib.parse.urljoin(final_url, s["src"])).netloc.lower()
        if h and h not in fp_hosts and not h.endswith(host.removeprefix("www.")): tp[h] += 1
    app_urls = []
    m = re.search(r"function asyncLoad\(\)\s*\{\s*var urls = (\[.*?\]);", html, re.S)
    if m:
        try: app_urls = json.loads(m.group(1).replace("\\/", "/"))
        except Exception: app_urls = re.findall(r'"(https?:[^"]+)"', m.group(1))
        for u in app_urls:
            h = urllib.parse.urlparse(u.replace("\\/", "/")).netloc.lower()
            if h: tp[h] += 1
    page["third_party"] = dict(tp)
    if len(tp) > 12: add(f, "PRF-4", "med", f"{len(tp)} third-party script hosts: {list(tp)[:8]}")
    elif len(tp) > 6: add(f, "PRF-4", "low", f"{len(tp)} third-party script hosts: {list(tp)[:8]}")
    preconnect = [l for l in p.links if re.search(r"preconnect|dns-prefetch", l.get("rel", ""))]
    if len(tp) > 3 and not preconnect: add(f, "PRF-8", "info", "No preconnect/dns-prefetch hints")

    # ---- Shopify specifics
    if shopify:
        if coll_prod: add(f, "SHP-1", "med", f"{len(coll_prod)} internal links use collection-aware product URLs: "
                          f"{sorted(coll_prod)[:2]}")
        if app_urls: add(f, "SHP-5", "info" if len(app_urls) < 5 else "low",
                         f"{len(app_urls)} legacy ScriptTag app scripts via asyncLoad: "
                         f"{[urllib.parse.urlparse(u).netloc for u in app_urls][:6]}")
        if is_product:
            if not products: add(f, "SHP-6", "high", "Product page without Product JSON-LD")
            elif not offer_prices: add(f, "SHP-6", "med", "Product JSON-LD without offer price")
        if (is_product or "/collections/" in path) and "BreadcrumbList" not in tset:
            add(f, "SHP-10", "low", "No BreadcrumbList JSON-LD")
        q = urllib.parse.parse_qs(up.query)
        if "page" in q and canonical and "page=" not in canonical:
            add(f, "SHP-3", "low", "Paginated URL canonicalises to page 1")
        if any(k.startswith("filter.") or k in ("sort_by", "q") for k in q) and not noindex and \
                (not canonical or norm(canonical) == norm(final_url)):
            add(f, "SHP-4", "low", "Filter/sort URL is indexable and self-canonical")
        if re.fullmatch(r"/collections/[^/]+/[^/]+/?", path) and "/products/" not in path and not noindex:
            add(f, "SHP-4", "info", "Tag-filtered collection page is indexable")

    page.update(title=title, description=desc, h1=h1, words=len(words), internal_links=len(set(internal)),
                external_links=external, images=len(p.imgs))
    return page


# ---------------------------------------------------------------- site-level
def read_robots(origin, ua):
    rp = urllib.robotparser.RobotFileParser()
    try:
        r = fetch(origin + "/robots.txt", ua)
        txt = r["body"] if r["status"] == 200 else ""
    except Exception:
        txt = ""
    rp.parse(txt.splitlines())
    return rp, txt


def sitemap_urls(origin, ua, robots_txt, limit, errors):
    queue = re.findall(r"(?im)^\s*sitemap:\s*(\S+)", robots_txt) or [origin + "/sitemap.xml"]
    seen, urls, children = set(), [], []
    while queue and len(urls) < limit * 3:
        sm = queue.pop(0)
        if sm in seen: continue
        seen.add(sm)
        try:
            r = fetch(sm, ua)
            if r["status"] != 200: errors.append(f"{sm} -> HTTP {r['status']}"); continue
            xml = r["body"]
        except Exception as e:
            errors.append(f"{sm}: {e}"); continue
        locs = [l.replace("&amp;", "&") for l in re.findall(r"<loc>\s*(.*?)\s*</loc>", xml, re.S)]
        if "<sitemapindex" in xml: children += locs; queue += locs
        else: urls += locs
    return list(dict.fromkeys(urls)), seen, children


def site_checks(origin, ua, pages, sm_set, sm_files, sm_children, sm_errors, robots_txt, rp, crawled):
    f = []
    # robots / rendering
    for probe in ["/assets/app.css", "/assets/theme.js", "/cdn/shop/t/1/assets/theme.css",
                  "/wp-content/themes/x/style.css", "/wp-includes/js/jquery/jquery.js"]:
        if robots_txt and not rp.can_fetch("Googlebot", origin + probe):
            add(f, "REN-1", "high", f"robots.txt blocks Googlebot from {probe}")
    if robots_txt and not rp.can_fetch("Googlebot", origin + "/"): add(f, "BLK-1", "high", "robots.txt blocks homepage")
    if not robots_txt: add(f, "REN-1", "info", "No robots.txt (fine, but no sitemap hint either)")
    blocked = [b for b in AI_BOTS if robots_txt and not rp.can_fetch(b, origin + "/")]
    if blocked: add(f, "AI-1", "info", f"AI crawlers blocked at /: {blocked}")
    if not sm_set: add(f, "FIND-3", "low", "No sitemap URLs found")
    for e in sm_errors[:5]: add(f, "SIT-3", "med", f"Sitemap fetch error: {e}")

    shopify = any(p.get("shopify") for p in pages)
    if shopify:
        if robots_txt and not re.search(r"(?im)^disallow:\s*/checkout", robots_txt):
            add(f, "SHP-8", "low", "Shopify default robots rules (/checkout, /cart) missing")
        kinds = {k for k in ("products", "collections", "pages", "blogs") if any(f"sitemap_{k}" in c for c in sm_children)}
        miss = {"products", "collections", "pages", "blogs"} - kinds
        if sm_children and miss: add(f, "SHP-8", "info", f"Sitemap index lacks child sitemaps for: {sorted(miss)}")
        prod = next((p for p in pages if re.search(r"/products/[^/]+/?$", urllib.parse.urlparse(p["url"]).path)
                     and p.get("status") == 200), None)
        if prod:
            handle = urllib.parse.urlparse(prod["url"]).path.rstrip("/").split("/")[-1]
            clean = norm(prod["url"].split("?")[0])
            for test in (f"{origin}/collections/all/products/{handle}", f"{clean}?variant=1"):
                try:
                    tp = analyze(fetch(test, ua), {})
                    if not tp.get("canonical") or norm(tp["canonical"]) != clean:
                        add(f, "SHP-2", "high", f"{test} canonical = {tp.get('canonical')} (expected {clean})")
                except Exception as e:
                    add(f, "SHP-2", "info", f"Could not test {test}: {e}")
        shop = next((p["shop"] for p in pages if p.get("shop")), None)
        if shop and shop not in origin:
            try:
                r = OPENER.open(urllib.request.Request(f"https://{shop}/", headers={"User-Agent": ua}), timeout=20)
                add(f, "SHP-9", "high", f"https://{shop}/ returns {r.status} instead of redirecting to primary domain")
            except urllib.error.HTTPError as e:
                loc = e.headers.get("location", "")
                if e.code not in (301, 308): add(f, "SHP-9", "med", f"{shop} redirects with {e.code} (use 301)")
                elif origin.split("//")[1] not in loc: add(f, "SHP-9", "low", f"{shop} redirects to {loc}")
            except Exception:
                pass

    if not crawled:
        return f
    ok = [p for p in pages if p.get("status") == 200 and p.get("html") and not p.get("noindex")]
    by = {norm(p["requested"]): p for p in pages}
    by.update({norm(p["url"]): p for p in pages})
    # duplicates
    for key, label in (("title", "title"), ("description", "meta description")):
        c = defaultdict(list)
        for p in ok:
            if p.get(key) and (not p.get("canonical") or norm(p["canonical"]) == norm(p["url"])):
                c[p[key].strip().lower()].append(p["url"])
        for v, us in c.items():
            if len(us) > 1: add(f, "SIT-5", "med", f"Duplicate {label} on {len(us)} pages: {us[:3]}")
    c = defaultdict(list)
    for p in ok:
        if p.get("h1"): c[p["h1"][0].lower()].append(p["url"])
    for v, us in c.items():
        if len(us) > 2: add(f, "SIT-5", "low", f"Same h1 '{v[:50]}' on {len(us)} pages")
    # link graph
    inlinks = defaultdict(set)
    for p in pages:
        for l in p.get("links", []): inlinks[l].add(p["url"])
    for p in pages:
        key = norm(p["requested"])
        srcs = inlinks.get(key, set()) | inlinks.get(norm(p["url"]), set())
        if p.get("status") and p["status"] >= 400 and srcs:
            add(f, "SIT-1", "high", f"Broken internal link {p['requested']} ({p['status']}) linked from {sorted(srcs)[:3]}")
        if p.get("chain") and srcs and norm(p["requested"]) != norm(p["url"]):
            add(f, "TEC-5", "low", f"{len(srcs)} internal links point to redirecting {p['requested']} -> {p['url']}")
    home = norm(origin + "/")
    depth, dq = {home: 0}, deque([home])
    graph = {norm(p["url"]): p.get("links", []) for p in pages}
    graph.update({norm(p["requested"]): p.get("links", []) for p in pages})
    while dq:
        u = dq.popleft()
        for v in graph.get(u, []):
            if v not in depth: depth[v] = depth[u] + 1; dq.append(v)
    for p in ok:
        d = depth.get(norm(p["url"]), depth.get(norm(p["requested"])))
        p["depth"] = d
        if d is None and norm(p["url"]) != home:
            add(f, "SIT-2", "med", f"Orphan (not linked from crawled pages): {p['url']}")
        elif d is not None and d > 3: add(f, "SIT-6", "low", f"Click depth {d}: {p['url']}")
    # sitemap hygiene
    for u in list(sm_set)[:5000]:
        p = by.get(norm(u))
        if not p: continue
        if p.get("status") != 200: add(f, "SIT-3", "med", f"Sitemap URL returns {p.get('status')}: {u}")
        elif norm(p["url"]) != norm(u): add(f, "SIT-3", "med", f"Sitemap URL redirects: {u} -> {p['url']}")
        elif p.get("noindex"): add(f, "SIT-3", "med", f"Sitemap URL is noindex: {u}")
        elif p.get("canonical") and norm(p["canonical"]) != norm(u):
            add(f, "SIT-3", "low", f"Sitemap URL canonicalises elsewhere: {u} -> {p['canonical']}")
    smn = {norm(u) for u in sm_set}
    if smn:
        notin = [p["url"] for p in ok if norm(p["url"]) not in smn and "?" not in p["url"]
                 and (not p.get("canonical") or norm(p["canonical"]) == norm(p["url"]))]
        if notin: add(f, "SIT-4", "low", f"{len(notin)} indexable pages not in sitemap: {notin[:4]}")
    # hreflang reciprocity
    for p in ok:
        for code, alt in (p.get("hreflang") or {}).items():
            q = by.get(norm(alt))
            if q and q is not p and q.get("hreflang") is not None:
                back = {norm(u) for u in q["hreflang"].values()}
                if norm(p["url"]) not in back:
                    add(f, "INT-3", "med", f"hreflang not reciprocal: {p['url']} -> {alt} ({code})")
    # canonical targets
    targets = {norm(p["canonical"]) for p in ok if p.get("canonical")} - set(by)
    for t in list(targets)[:15]:
        try:
            r = fetch(t, ua, read=False)
            if r["status"] != 200 or r["chain"]:
                add(f, "SIT-7", "high", f"Canonical target {t} returns {r['status']} (chain {len(r['chain'])})")
        except Exception as e:
            add(f, "SIT-7", "med", f"Canonical target {t} unreachable: {e}")
    return f


def run_psi(url, key, strategy="mobile"):
    q = {"url": url, "strategy": strategy, "category": "PERFORMANCE"}
    if key: q["key"] = key
    r = urllib.request.urlopen("https://www.googleapis.com/pagespeedonline/v5/runPagespeed?" + urllib.parse.urlencode(q),
                               timeout=120)
    d = json.load(r)
    f, out = [], {}
    le = (d.get("loadingExperience") or {}).get("metrics") or {}
    src = "field (CrUX p75)"
    if not le:
        le = (d.get("originLoadingExperience") or {}).get("metrics") or {}
        src = "origin field (CrUX p75)" if le else src
    for m, rid, (good, poor), unit in (("LARGEST_CONTENTFUL_PAINT_MS", "CWV-1", (2500, 4000), "ms"),
                                       ("INTERACTION_TO_NEXT_PAINT", "CWV-2", (200, 500), "ms"),
                                       ("CUMULATIVE_LAYOUT_SHIFT_SCORE", "CWV-3", (10, 25), "/100")):
        if m in le:
            v = le[m]["percentile"]; out[m] = v
            if v > poor: add(f, rid, "high", f"{m} {v}{unit} poor — {src}")
            elif v > good: add(f, rid, "med", f"{m} {v}{unit} needs improvement — {src}")
    lh = d.get("lighthouseResult", {})
    score = (lh.get("categories", {}).get("performance", {}) or {}).get("score")
    out["lab_score"] = round(score * 100) if score is not None else None
    for a in ("largest-contentful-paint", "total-blocking-time", "cumulative-layout-shift"):
        dv = lh.get("audits", {}).get(a, {}).get("displayValue")
        if dv: out[a] = dv
    if not le: add(f, "CWV-1", "info", "No CrUX field data (low traffic); lab only")
    if out.get("lab_score") is not None and out["lab_score"] < 50:
        add(f, "CWV-1", "med", f"Lighthouse mobile performance {out['lab_score']}/100 (lab)")
    return out, f


# ---------------------------------------------------------------- crawl
def crawl(start, a):
    up = urllib.parse.urlparse(start)
    origin = f"{up.scheme}://{up.netloc}"
    rp, robots_txt = read_robots(origin, a.ua)
    sm_errors = []
    sm_list, sm_files, sm_children = sitemap_urls(origin, a.ua, robots_txt, a.limit, sm_errors) if a.crawl else ([], set(), [])
    seen, pages, lock = set(), [], threading.Lock()
    frontier = [norm(start)] + [norm(u) for u in sm_list]
    host = up.netloc.lower()

    def allowed(u):
        pu = urllib.parse.urlparse(u)
        if pu.path.startswith("/cdn-cgi/"): return False  # Cloudflare internals (email obfuscation etc.)
        if pu.netloc.lower() != host or SKIP_EXT.search(pu.path): return False
        if pu.query and not a.include_query: return False
        return not robots_txt or rp.can_fetch(a.ua, u) and rp.can_fetch("Googlebot", u)

    def one(u):
        if a.delay: time.sleep(a.delay)
        try:
            r = fetch(u, a.ua); r["requested"] = u
            pg = analyze(r, a)
        except Exception as e:
            pg = {"url": u, "requested": u, "status": None, "error": str(e), "findings": [], "links": []}
        return pg

    with ThreadPoolExecutor(max_workers=a.workers) as ex:
        while frontier and len(pages) < a.limit:
            batch = []
            while frontier and len(batch) < a.workers * 3 and len(pages) + len(batch) < a.limit:
                u = frontier.pop(0)
                if u in seen or not allowed(u): continue
                seen.add(u); batch.append(u)
            if not batch: break
            for pg in ex.map(one, batch):
                pages.append(pg)
                if a.crawl and not a.no_spider:
                    for l in pg.get("links", []):
                        if l not in seen: frontier.append(l)
                print(f"\r  crawled {len(pages)}", end="", file=sys.stderr)
    print(file=sys.stderr)
    site = site_checks(origin, a.ua, pages, set(sm_list), sm_files, sm_children, sm_errors, robots_txt, rp, a.crawl)
    return origin, pages, site, sm_list


# ---------------------------------------------------------------- dead product URLs (SHP-11 / SHP-12)
# Idea by Andrew Blase Obrigewitsch.
# Live crawls can't see deleted pages, so the user supplies old URLs (Search Console / backlink exports).
# Read-only: nothing here writes to the store.
URL_COLS = ["url", "urls", "page url", "page", "pages", "target url", "target page", "target pages", "top target pages",
            "top linked pages", "linked page", "address", "landing page", "landing pages", "target", "page address"]
SITES_COLS = ["linking sites", "referring domains", "ref domains", "ref. domains", "linking root domains",
              "root domains", "referring sites", "linking domains", "domains", "domain rating referring domains"]
LINKS_COLS = ["incoming links", "backlinks", "external links", "external backlinks", "links", "inbound links",
              "total backlinks", "linking pages"]
SOURCE_COLS = ["source url", "referring page url", "referring page", "source", "source page", "from url",
               "linking page", "linking url", "referring url"]
PRODUCT_PATH = re.compile(r"^(?P<loc>/[a-z]{2}(?:-[a-z]{2})?)?(?:/collections/[^/]+)?/products/(?P<handle>[^/]+)$")
BACKOFF = [2, 5, 10]          # seconds between retries for 429/5xx/timeouts (tests set to zeros)
MATCH_STOP = set("and the for with of a an in by on new sale shop buy product products item items set pack "
                 "collection collections all".split())
NO_TARGET_COLLECTIONS = {"all", "frontpage", "home", "all-products", "shop", "shop-all", "products"}
EXPORT_HELP = """How to get old URL exports for the dead product URL check (--old-urls):
  1. Search Console → Indexing → Pages → "Not found (404)" → Export (CSV)
  2. Search Console → Links → External links → Top linked pages → More → Export (CSV)  [has linking sites]
  3. Ahrefs (Best by links / Broken backlinks), Semrush (Indexed pages / Backlinks) or Moz (Top pages) → CSV
  4. Any text or CSV file with one old URL per line
Then run: seo_audit.py https://store.com --old-urls gsc-404.csv --old-urls top-linked.csv"""


class PasswordProtected(Exception):
    pass


def http_get(url, ua, timeout=20):
    """One request, no redirect following. Returns (status, headers_lower, body). Raises on network errors."""
    req = urllib.request.Request(url, headers={"User-Agent": ua, "Accept-Encoding": "gzip, deflate",
                                               "Accept": "text/html,application/json,*/*;q=0.8"})
    try:
        r = OPENER.open(req, timeout=timeout)
        code = r.status
    except urllib.error.HTTPError as e:
        r, code = e, e.code
    hdrs = {k.lower(): v for k, v in r.headers.items()}
    raw = b"" if code in (301, 302, 303, 307, 308) else r.read()
    try:
        if "gzip" in hdrs.get("content-encoding", ""): raw = gzip.decompress(raw)
        elif "deflate" in hdrs.get("content-encoding", ""): raw = zlib.decompress(raw)
    except Exception:
        pass
    r.close()
    return code, hdrs, raw.decode(r.headers.get_content_charset() or "utf-8", "replace")


def get_with_retry(url, ua, delay=0.0):
    """http_get with backoff on 429/5xx/network errors. Returns (status|None, headers, body, note)."""
    note = ""
    for attempt in range(len(BACKOFF) + 1):
        if delay: time.sleep(delay)
        try:
            st, h, b = http_get(url, ua)
        except Exception as e:
            st, h, b, note = None, {}, "", f"{type(e).__name__}: {e}"
        if st is not None and st != 429 and st < 500:
            return st, h, b, ""
        if st is not None: note = f"HTTP {st}"
        if attempt < len(BACKOFF):
            wait = BACKOFF[attempt]
            ra = (h or {}).get("retry-after", "")
            if st == 429 and ra.isdigit(): wait = max(wait, min(int(ra), 30))
            time.sleep(wait)
    return None, {}, "", note


def is_password_page(status, headers, body, location=""):
    if urllib.parse.urlparse(location).path.rstrip("/") == "/password": return True
    return status == 200 and bool(re.search(r'template-password|action="/password"|id="password-form"|'
                                            r'name="form_type" value="storefront_password"', body or ""))


def _num(v):
    v = (v or "").strip().replace(",", "").replace(" ", "")
    return int(float(v)) if re.fullmatch(r"\d+(\.\d+)?", v) else None


def _pick(header, names):
    norm_h = [re.sub(r"\s+", " ", h.strip().strip('"').lstrip("\ufeff").lower()) for h in header]
    for n in names:
        if n in norm_h: return norm_h.index(n)
    return None


def read_old_url_file(path):
    """Parse one export. Returns list of dicts: raw, sites (int|None), links (int|None), source. Columns by header name."""
    with open(path, encoding="utf-8-sig", errors="replace") as fh:
        text = fh.read()
    lines = [l for l in text.splitlines() if l.strip()]
    if not lines: return []
    try:
        dialect = csv.Sniffer().sniff(text[:4096], delimiters=",;\t")
    except csv.Error:
        dialect = csv.excel
    rows = list(csv.reader(io.StringIO(text), dialect))
    rows = [r for r in rows if any(c.strip() for c in r)]
    header = rows[0]
    ui = _pick(header, URL_COLS)
    if ui is None:  # plain list (no header we know): first URL-ish cell of each row
        out = []
        for r in rows:
            cell = next((c.strip() for c in r if re.match(r"(https?://|/)\S+", c.strip())), None)
            if cell: out.append({"raw": cell, "sites": None, "links": None, "source": None})
        return out
    si, li, src = _pick(header, SITES_COLS), _pick(header, LINKS_COLS), _pick(header, SOURCE_COLS)
    if src is not None and src == ui: src = None
    out = []
    for r in rows[1:]:
        if ui >= len(r) or not r[ui].strip(): continue
        out.append({"raw": r[ui].strip(),
                    "sites": _num(r[si]) if si is not None and si < len(r) else None,
                    "links": _num(r[li]) if li is not None and li < len(r) else None,
                    "source": r[src].strip() if src is not None and src < len(r) else None})
    return out


def _bare(host):
    return host.lower().split(":")[0].removeprefix("www.")


def normalise_old_urls(entries, origin):
    """Strip domain/query/fragment/trailing slash, keep audited domain, de-duplicate, merge link counts.
    Returns (rows dict path->row, stats)."""
    host = _bare(urllib.parse.urlparse(origin).netloc)
    rows, stats = {}, Counter()
    per_link = defaultdict(set)   # path -> linking domains, for per-backlink exports
    for e in entries:
        raw = e["raw"]
        u = urllib.parse.urlparse(raw if "://" in raw or raw.startswith("/") else "https://" + raw)
        if u.netloc and _bare(u.netloc) != host:
            stats["other_domain"] += 1; continue
        path = urllib.parse.unquote(u.path or "/").lower()
        path = re.sub(r"/{2,}", "/", path)
        if len(path) > 1: path = path.rstrip("/")
        m = PRODUCT_PATH.match(path)
        if not m:
            stats["not_product"] += 1; continue
        row = rows.setdefault(path, {"path": path, "match_path": (m.group("loc") or "") + "/products/" + m.group("handle"),
                                     "handle": m.group("handle"), "sites": None, "links": None, "inputs": 0})
        row["inputs"] += 1
        if row["inputs"] > 1: stats["duplicates"] += 1
        for k in ("sites", "links"):
            if e.get(k) is not None: row[k] = max(row[k] or 0, e[k])
        if e.get("source"):
            sh = _bare(urllib.parse.urlparse(e["source"] if "://" in e["source"] else "https://" + e["source"]).netloc)
            if sh: per_link[path].add(sh)
    for path, doms in per_link.items():
        rows[path]["sites"] = max(rows[path]["sites"] or 0, len(doms))
    stats["unique"] = len(rows)
    return rows, stats


def classify_url(origin, path, ua, delay=0.0, max_hops=10):
    """Request an old URL hop by hop. Returns dict: state live|redirected|dead|unverified, status, chain, issue, final."""
    url, seen, chain = origin + path, set(), []
    for _ in range(max_hops + 1):
        seen.add(url)
        st, h, body, note = get_with_retry(url, ua, delay)
        if st is None:
            return {"state": "unverified", "status": None, "chain": chain, "issue": None, "final": url, "note": note}
        loc = urllib.parse.urljoin(url, h.get("location", "")) if st in (301, 302, 303, 307, 308) else ""
        if is_password_page(st, h, body, loc):
            raise PasswordProtected(origin)
        if loc:
            chain.append((st, url))
            if loc in seen:
                return {"state": "redirected", "status": st, "chain": chain, "issue": "loop", "final": loc}
            url = loc
            continue
        if st == 200:
            if chain:
                return {"state": "redirected", "status": 200, "chain": chain,
                        "issue": "chain" if len(chain) > 1 else None, "final": url}
            return {"state": "live", "status": 200, "chain": [], "issue": None, "final": url}
        if st in (404, 410):
            if chain:
                return {"state": "redirected", "status": st, "chain": chain, "issue": "ends_404", "final": url}
            return {"state": "dead", "status": st, "chain": [], "issue": None, "final": url}
        return {"state": "unverified", "status": st, "chain": chain, "issue": None, "final": url, "note": f"HTTP {st}"}
    return {"state": "redirected", "status": None, "chain": chain, "issue": "loop", "final": url}


def _json_pages(origin, kind, ua, delay, max_pages=40):
    items = []
    for page in range(1, max_pages + 1):
        st, h, body, _ = get_with_retry(f"{origin}/{kind}.json?limit=250&page={page}", ua, delay)
        if st != 200: return items if items else None
        try:
            batch = json.loads(body).get(kind, [])
        except ValueError:
            return items if items else None
        items += batch
        if len(batch) < 250: break
    return items


def load_catalog(origin, ua, delay=0.0):
    """Live products and collections from /products.json and /collections.json, sitemap as fallback."""
    prods = _json_pages(origin, "products", ua, delay)
    colls = _json_pages(origin, "collections", ua, delay)
    src = "products.json/collections.json"
    if prods is None or colls is None:
        src = "sitemap"
        handles = {"products": set(), "collections": set()}
        queue, seen = [origin + "/sitemap.xml"], set()
        while queue and len(seen) < 200:
            sm = queue.pop(0)
            if sm in seen: continue
            seen.add(sm)
            st, h, xml, _ = get_with_retry(sm, ua, delay)
            if st != 200: continue
            for loc in re.findall(r"<loc>\s*(.*?)\s*</loc>", xml):
                loc = loc.replace("&amp;", "&")
                if "<sitemapindex" in xml:
                    if re.search(r"sitemap_(products|collections)", loc): queue.append(loc)
                    continue
                m = re.search(r"/(products|collections)/([^/?#]+)/?$", urllib.parse.urlparse(loc).path)
                if m: handles[m.group(1)].add(m.group(2))
        if prods is None: prods = [{"handle": x, "title": x.replace("-", " ")} for x in sorted(handles["products"])]
        if colls is None: colls = [{"handle": x, "title": x.replace("-", " ")} for x in sorted(handles["collections"])]
    return {"products": prods or [], "collections": colls or [], "source": src}


def _tokens(*parts):
    toks = set()
    for p in parts:
        for t in re.split(r"[^a-z0-9]+", (p or "").lower()):
            if t and t not in MATCH_STOP and not (t.isdigit() and len(t) < 2): toks.add(_singular(t))
    return toks


def _singular(t):
    if len(t) > 4 and re.search(r"(ss|x|ch|sh)es$", t): return t[:-2]
    if len(t) > 3 and t.endswith("s") and not t.endswith("ss"): return t[:-1]
    return t


def _base_handle(h):
    return re.sub(r"(-(\d{1,2}|new|v\d+|copy|old|20\d\d))+$", "", h)


def suggest_target(handle, catalog):
    """Return (target_path|None, confidence high|medium|low|None, reason). Never homepage or /collections/all."""
    old = _tokens(handle)
    base = _base_handle(handle)
    best_p, best_ps = None, 0.0
    for p in catalog["products"]:
        ph = p.get("handle", "")
        if not ph: continue
        if ph != handle and (_base_handle(ph) == base or ph == base):
            return f"/products/{ph}", "high", f"live product '{ph}' is the same item under a new handle"
        pt = _tokens(ph, p.get("title"))
        if not old or not pt: continue
        j = len(old & pt) / len(old | pt)
        brand = _tokens(p.get("vendor"))
        if brand and brand <= old: j += 0.1
        if j > best_ps: best_p, best_ps = p, j
    if best_p and best_ps >= 0.75 and len(old & _tokens(best_p["handle"], best_p.get("title"))) >= 2:
        return f"/products/{best_p['handle']}", "high", f"live product '{best_p['handle']}' shares most words with the old handle"
    # signals from similar live products: brand and type
    votes = Counter()
    for p in catalog["products"]:
        pt = _tokens(p.get("handle"), p.get("title"))
        if old & pt and len(old & pt) / max(len(old), 1) >= 0.25:
            for k in ("vendor", "product_type"):
                if p.get(k): votes[(k, p[k])] += 1
    best_c, best_cs, best_reason = None, 0.0, ""
    for c in catalog["collections"]:
        ch = c.get("handle", "")
        if not ch or ch in NO_TARGET_COLLECTIONS: continue
        ct = _tokens(ch, c.get("title"))
        if not ct: continue
        shared = old & ct
        score = len(shared) / len(ct) if shared else 0.0
        reason = f"collection '{ch}' matches words {sorted(shared)}" if shared else ""
        for (k, v), n in votes.most_common(4):
            vt = _tokens(v)
            if vt and vt <= ct and score < 0.7:
                score, reason = 0.7, f"collection '{ch}' matches the {'brand' if k == 'vendor' else 'product type'} '{v}' of similar live products"
        if score > best_cs: best_c, best_cs, best_reason = ch, score, reason
    if best_c and best_cs >= 0.66:
        return f"/collections/{best_c}", "medium", best_reason
    if best_c and best_cs >= 0.34:
        return f"/collections/{best_c}", "low", best_reason
    if best_p and best_ps >= 0.5:
        return f"/products/{best_p['handle']}", "medium", f"live product '{best_p['handle']}' is a partial word match"
    return None, None, "no live product or collection matches the old handle"


def dead_url_check(origin, files, ua, out_dir=".", delay=0.2, workers=2):
    """Run the SHP-11/SHP-12 check. Returns dict with rows, findings, totals, csv paths."""
    st, h, body, _ = get_with_retry(origin + "/", ua, delay)
    if is_password_page(st or 0, h, body, urllib.parse.urljoin(origin + "/", h.get("location", "")) if st in (301, 302, 303, 307, 308) else ""):
        raise PasswordProtected(origin)
    entries = []
    for fp in files:
        entries += read_old_url_file(fp)
    rows, stats = normalise_old_urls(entries, origin)
    with ThreadPoolExecutor(max_workers=max(1, workers)) as ex:
        results = list(ex.map(lambda p: classify_url(origin, p, ua, delay), list(rows)))
    for path, res in zip(list(rows), results):
        rows[path].update(res)
    dead = [r for r in rows.values() if r["state"] == "dead"]
    catalog = load_catalog(origin, ua, delay) if dead else {"products": [], "collections": [], "source": "-"}
    checked = {}
    for r in dead:
        tgt, conf, reason = suggest_target(r["handle"], catalog)
        if tgt:
            if tgt not in checked:
                checked[tgt] = classify_url(origin, tgt, ua, delay)["state"] == "live"
            if not checked[tgt]:
                tgt, conf, reason = None, None, f"suggested target {tgt} did not return 200"
        r.update(target=tgt, confidence=conf, reason=reason)
    f = []
    for r in sorted(dead, key=lambda r: (-(r["sites"] or 0), r["sites"] is None, r["path"])):
        known = r["sites"] is not None or r["links"] is not None
        has_links = (r["sites"] or 0) > 0 or (r["links"] or 0) > 0
        sev = "high" if has_links else ("low" if known else "med")
        n = "unknown" if r["sites"] is None else r["sites"]
        add(f, "SHP-11", sev, f"Dead product URL {r['path']} ({r['status']}) — linking sites: {n}")
    for r in rows.values():
        if r["state"] == "redirected" and r["issue"]:
            hops = " -> ".join(f"{c}:{urllib.parse.urlparse(u).path}" for c, u in r["chain"])
            if r["issue"] == "loop": add(f, "SHP-12", "high", f"Redirect loop on old URL {r['path']}: {hops}")
            elif r["issue"] == "ends_404": add(f, "SHP-12", "high", f"Old URL {r['path']} redirects to a {r['status']}: {hops} -> {urllib.parse.urlparse(r['final']).path}")
            else: add(f, "SHP-12", "med", f"Redirect chain ({len(r['chain'])} hops) on old URL {r['path']}: {hops}")
        if r["state"] == "unverified":
            add(f, "SHP-11", "info", f"Could not verify {r['path']} ({r.get('note') or r.get('status')}) — not counted as dead")
    os.makedirs(out_dir, exist_ok=True)
    main_csv, review_csv = os.path.join(out_dir, "redirects.csv"), os.path.join(out_dir, "redirects-review.csv")
    ordered = sorted(dead, key=lambda r: (-(r["sites"] or 0), r["path"]))
    with open(main_csv, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh); w.writerow(["Redirect from", "Redirect to"])
        for r in ordered:
            if r["confidence"] == "high": w.writerow([r["path"], r["target"]])
    with open(review_csv, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh); w.writerow(["Redirect from", "Redirect to", "Confidence", "Reason", "Linking sites"])
        for r in ordered:
            if r["confidence"] != "high":
                w.writerow([r["path"], r["target"] or "", r["confidence"] or "none", r["reason"],
                            "unknown" if r["sites"] is None else r["sites"]])
    totals = {"input_urls": len(entries), "unique_product_urls": stats["unique"], "duplicates": stats["duplicates"],
              "other_domain": stats["other_domain"], "not_product_skipped": stats["not_product"],
              "live": sum(r["state"] == "live" for r in rows.values()),
              "redirected": sum(r["state"] == "redirected" for r in rows.values()),
              "unverified": sum(r["state"] == "unverified" for r in rows.values()),
              "dead": len(dead), "dead_with_backlinks": sum(1 for r in dead if (r["sites"] or 0) > 0 or (r["links"] or 0) > 0),
              "linking_sites_affected": sum(r["sites"] or 0 for r in dead),
              "dead_unknown_links": sum(1 for r in dead if r["sites"] is None and r["links"] is None),
              "high": sum(r["confidence"] == "high" for r in dead)}
    return {"rows": list(rows.values()), "dead": ordered, "findings": f, "totals": totals, "catalog_source": catalog["source"],
            "csv": main_csv, "review_csv": review_csv}


def dead_markdown(d):
    if d is None: return []
    if d.get("not_run"):
        return ["", "## Dead product URLs with backlinks (SHP-11): not run", "",
                "This check needs old URLs, because a live crawl can't find deleted pages. It was skipped, **not passed**.", "",
                "```", EXPORT_HELP, "```"]
    t = d["totals"]
    L = ["", "## Dead product URLs with backlinks (SHP-11)", "",
         f"Old product URLs checked: {t['unique_product_urls']} · dead: **{t['dead']}** · dead with backlinks: "
         f"**{t['dead_with_backlinks']}** · linking sites affected: **{t['linking_sites_affected']}**"
         + (f" (+{t['dead_unknown_links']} dead URLs with unknown link counts)" if t['dead_unknown_links'] else ""), "",
         f"Also: {t['live']} live, {t['redirected']} already redirected, {t['unverified']} unverified (never counted as dead), "
         f"{t['duplicates']} duplicates merged, {t['not_product_skipped']} non-product URLs skipped, "
         f"{t['other_domain']} other-domain URLs ignored. Live catalogue from {d['catalog_source']}.", ""]
    if d["dead"]:
        L += ["| Dead URL | Status | Linking sites | Suggested target | Confidence | Reason |", "|---|---|---|---|---|---|"]
        for r in d["dead"]:
            L.append(f"| {r['path']} | {r['status']} | {'unknown' if r['sites'] is None else r['sites']} | "
                     f"{r['target'] or '— (manual review)'} | {r['confidence'] or 'none'} | {r['reason'].replace('|', '/')} |")
    L += ["", f"Files: `{d['csv']}` ({t['high']} high-confidence row{'s' if t['high'] != 1 else ''}, ready to import) and `{d['review_csv']}` "
              "(medium, low and no-match rows to check by hand).", "",
          "**Import:** Shopify admin → Content → Menus → URL redirects → Import → choose `redirects.csv`.", "",
          "- A Shopify redirect only works when the old URL no longer loads a page. If the product is back, the redirect is ignored.",
          "- Archived and draft products are hidden from the storefront too, so their URLs need redirects just like deleted ones.",
          "- This check is read-only. Nothing was changed on the store; you review and import the CSV."]
    return L


# ---------------------------------------------------------------- reporting
def page_score(p):
    return max(0, 100 - sum(SEV_W[x["severity"]] for x in p["findings"]))


def group(pages, site):
    agg = defaultdict(lambda: {"n": 0, "examples": []})
    allf = [(p["url"], x) for p in pages for x in p["findings"]] + [("(site)", x) for x in site]
    for url, x in allf:
        k = (x["severity"], x["rule"], re.split(r"['\"\d:(\[<]", x["msg"])[0].strip()[:50])
        g = agg[k]; g["n"] += 1
        if len(g["examples"]) < 3: g["examples"].append((url, x["msg"]))
    return sorted(agg.items(), key=lambda kv: (ORDER[kv[0][0]], -kv[1]["n"]))


def markdown(origin, pages, site, psi, sm_list, dead=None):
    html_pages = [p for p in pages if p.get("html") and p.get("status") == 200]
    scores = [page_score(p) for p in html_pages] or [0]
    sev = Counter(x["severity"] for p in pages for x in p["findings"]) + Counter(x["severity"] for x in site)
    L = [f"# SEO audit — {origin}", "",
         f"Generated {time.strftime('%Y-%m-%d %H:%M')} by shopify-seo-audit {VERSION} "
         f"(rules from Google's SEO Starter Guide + advanced checks).", "",
         f"**Score: {round(sum(scores) / len(scores))}/100** · pages crawled: {len(pages)} · sitemap URLs: {len(sm_list)} · "
         f"Shopify: {'yes' if any(p.get('shopify') for p in pages) else 'no'}", "",
         f"| High | Medium | Low | Info |", "|---|---|---|---|",
         f"| {sev['high']} | {sev['med']} | {sev['low']} | {sev['info']} |", ""]
    if psi:
        L += ["## Core Web Vitals (PageSpeed Insights, mobile)", "", "| URL | Lab score | LCP p75 | INP p75 | CLS p75 |",
              "|---|---|---|---|---|"]
        for u, d in psi.items():
            L.append(f"| {u} | {d.get('lab_score')} | {d.get('LARGEST_CONTENTFUL_PAINT_MS', '–')} | "
                     f"{d.get('INTERACTION_TO_NEXT_PAINT', '–')} | {d.get('CUMULATIVE_LAYOUT_SHIFT_SCORE', '–')} |")
        L.append("")
    names = {"high": "Fix first", "med": "Fix soon", "low": "Improve", "info": "Review"}
    cur = None
    for (s, rule, _), g in group(pages, site):
        if s != cur:
            cur = s; L += ["", f"## {names[s]} ({s})", "", "| Rule | Count | Example | Fix |", "|---|---|---|---|"]
        u, m = g["examples"][0]
        L.append(f"| {rule} | {g['n']} | {m[:140].replace('|', '/')}<br><sub>{u}</sub> | {FIX.get(rule, '')} |")
    L += dead_markdown(dead)
    L += ["", "## Pages", "", "| URL | Status | Score | Title chars | Desc chars | Words | Depth |", "|---|---|---|---|---|---|---|"]
    for p in sorted(pages, key=lambda p: page_score(p) if p.get("html") else 999)[:300]:
        L.append(f"| {p['url']} | {p.get('status')} | {page_score(p) if p.get('html') else '–'} | "
                 f"{len(p.get('title') or '')} | {len(p.get('description') or '')} | {p.get('words', '–')} | {p.get('depth', '–')} |")
    L += ["", "## Still check by hand", "",
          "- `site:` query and Search Console Page indexing report (FIND-1, NXT-1)",
          "- URL Inspection → rendered HTML & screenshot (REN-2); content visible from the US (REN-3)",
          "- Content originality, usefulness, freshness, expertise (CON-2..5)",
          "- Image quality and placement (IMG-1/2); trust of outbound links (LNK-3/4); promotion (PRO-*)"]
    return "\n".join(L) + "\n"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("targets", nargs="+")
    ap.add_argument("--crawl", action="store_true", help="crawl site: sitemap + followed internal links")
    ap.add_argument("--no-spider", action="store_true", help="with --crawl: sitemap URLs only, don't follow links")
    ap.add_argument("--include-query", action="store_true", help="also crawl URLs with query strings")
    ap.add_argument("--limit", type=int, default=300)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--delay", type=float, default=0.2, help="seconds between requests per worker")
    ap.add_argument("--psi", action="store_true", help="PageSpeed Insights + CrUX for top pages")
    ap.add_argument("--psi-key", default=os.environ.get("PSI_API_KEY"))
    ap.add_argument("--psi-limit", type=int, default=3)
    ap.add_argument("--detail", action="store_true", help="per-page findings in console output")
    ap.add_argument("--old-urls", action="append", default=[], metavar="FILE",
                    help="old URL export (GSC 404 / Top linked pages, Ahrefs/Semrush/Moz CSV, or a plain list); repeatable")
    ap.add_argument("--redirects-dir", default=".", help="where to write redirects.csv and redirects-review.csv")
    ap.add_argument("--json"); ap.add_argument("--md")
    ap.add_argument("--ua", default=UA_DEFAULT)
    ap.add_argument("--version", action="version", version=VERSION)
    a = ap.parse_args()

    all_pages, all_site, psi, origins = [], [], {}, []
    files = [t for t in a.targets if not re.match(r"https?://", t)]
    urls = [t for t in a.targets if re.match(r"https?://", t)]
    for t in files:
        pg = analyze(load_target(t, a.ua), a); pg["requested"] = t; all_pages.append(pg)
    if urls:
        if a.crawl:
            for u in urls:
                o, pages, site, sm = crawl(u, a)
                origins.append((o, sm)); all_pages += pages; all_site += site
        else:
            a_c = argparse.Namespace(**vars(a)); a_c.limit = len(urls)
            groups = defaultdict(list)
            for u in urls: groups["{0.scheme}://{0.netloc}".format(urllib.parse.urlparse(u))].append(u)
            for o, us in groups.items():
                rp, rtxt = read_robots(o, a.ua)
                errs = []
                sm, smf, smc = sitemap_urls(o, a.ua, rtxt, 1000, errs)
                for u in us:
                    try:
                        r = fetch(u, a.ua); r["requested"] = u; pg = analyze(r, a)
                    except Exception as e:
                        pg = {"url": u, "requested": u, "error": str(e), "findings": [], "links": []}
                    all_pages.append(pg)
                all_site += site_checks(o, a.ua, [p for p in all_pages if p["url"].startswith(o)], set(sm), smf, smc,
                                        errs, rtxt, rp, False)
                origins.append((o, sm))
        # cross-page duplicates for non-crawl multi-URL runs
        if not a.crawl:
            for key, rid in (("title", "SRP-1"), ("description", "SRP-4")):
                c = Counter(p.get(key) for p in all_pages if p.get(key))
                for p in all_pages:
                    if p.get(key) and c[p[key]] > 1:
                        add(p["findings"], rid, "med", f"Duplicate {key} across {c[p[key]]} audited pages")
        if a.psi:
            cand = [p["url"] for p in all_pages if p.get("status") == 200 and p.get("html")][:a.psi_limit]
            for u in cand:
                try:
                    d, fs = run_psi(u, a.psi_key); psi[u] = d
                    next(p for p in all_pages if p["url"] == u)["findings"] += fs
                except Exception as e:
                    print(f"PSI failed for {u}: {e}", file=sys.stderr)

    # dead product URLs (needs user-supplied exports)
    dead = None
    if urls:
        origin0 = "{0.scheme}://{0.netloc}".format(urllib.parse.urlparse(urls[0]))
        if a.old_urls:
            try:
                dead = dead_url_check(origin0, a.old_urls, a.ua, a.redirects_dir, a.delay, min(a.workers, 2))
                all_site += dead["findings"]
            except PasswordProtected:
                print(f"STOP: {origin0} shows a password page. Remove the storefront password (or audit after launch); "
                      "dead URL results would be wrong.", file=sys.stderr)
                sys.exit(2)
        else:
            dead = {"not_run": True}
    elif a.old_urls:
        print("--old-urls needs a store URL target, e.g. seo_audit.py https://store.com --old-urls gsc.csv", file=sys.stderr)

    # console
    html_pages = [p for p in all_pages if p.get("html") or not re.match(r"https?://", p["requested"])]
    for p in all_pages:
        if p.get("error"): print(f"ERROR {p['requested']}: {p['error']}")
    if a.detail or not a.crawl:
        for p in all_pages:
            if p.get("error"): continue
            print(f"\n=== {p['url']}  [{p.get('status')}]  score {page_score(p)} ===")
            print(f"  title: {p.get('title')!r}\n  h1: {p.get('h1')}  words: {p.get('words')}  links int/ext: "
                  f"{p.get('internal_links')}/{p.get('external_links')}  schema: {p.get('schema_types')}")
            for x in sorted(p["findings"], key=lambda x: ORDER[x["severity"]]):
                print(f"  [{x['severity'].upper():4}] {x['rule']:6} {x['msg'][:220]}")
    scores = [page_score(p) for p in html_pages if not p.get("error")] or [0]
    print(f"\nAudited {len(all_pages)} URLs · average score {round(sum(scores) / len(scores))}/100")
    for (s, rule, _), g in group(all_pages if a.crawl else [], all_site):
        u, m = g["examples"][0]
        print(f"  [{s.upper():4}] {rule:6} x{g['n']:<4} {m[:160]}  <{u}>")
    if dead and dead.get("not_run"):
        print("\nSHP-11 dead product URL check: NOT RUN (no --old-urls file) — skipped, not passed.\n" + EXPORT_HELP)
    elif dead:
        t = dead["totals"]
        print(f"\nSHP-11 dead product URLs: {t['dead']} dead ({t['dead_with_backlinks']} with backlinks, "
              f"{t['linking_sites_affected']} linking sites), {t['unverified']} unverified, {t['redirected']} already redirected")
        for r in dead["dead"][:15]:
            print(f"  {r['path']}  sites={'unknown' if r['sites'] is None else r['sites']}  -> "
                  f"{r['target'] or '(manual review)'}  [{r['confidence'] or 'none'}] {r['reason']}")
        print(f"  Wrote {dead['csv']} ({t['high']} rows) and {dead['review_csv']}. "
              "Import: Shopify admin → Content → Menus → URL redirects → Import.")
    print("\nManual: site: query, URL Inspection, content quality/originality/freshness, image quality, link trust.")
    if a.json:
        with open(a.json, "w") as fh:
            json.dump({"version": VERSION, "origins": [o for o, _ in origins], "pages": all_pages,
                       "site": all_site, "psi": psi, "dead_urls": dead}, fh, indent=1, default=str)
    if a.md:
        o = origins[0][0] if origins else "local files"
        sm = origins[0][1] if origins else []
        with open(a.md, "w") as fh: fh.write(markdown(o, all_pages, all_site, psi, sm, dead))
        print(f"Markdown report: {a.md}")


if __name__ == "__main__":
    main()

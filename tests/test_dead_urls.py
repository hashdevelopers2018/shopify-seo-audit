"""Offline tests for the SHP-11/SHP-12 dead product URL check (mocked HTTP, no live store)."""
import csv, json, os, sys, tempfile, unittest
HERE = os.path.dirname(__file__)
sys.path.insert(0, os.path.join(HERE, "..", "shopify-seo-audit", "scripts"))
import seo_audit as s

FX = os.path.join(HERE, "fixtures", "old_urls")
O = "https://demo.com"
PRODUCTS = [
    {"handle": "acme-linen-kurta-blue-1", "title": "Acme Linen Kurta Blue", "vendor": "Acme", "product_type": "Kurta"},
    {"handle": "acme-oxford-shirt", "title": "Acme Oxford Shirt", "vendor": "Acme", "product_type": "Shirts"},
    {"handle": "live-item", "title": "Live Item", "vendor": "Other", "product_type": "Misc"},
]
COLLECTIONS = [{"handle": "all", "title": "All"}, {"handle": "sarees", "title": "Silk Sarees"},
               {"handle": "shirts", "title": "Shirts"}, {"handle": "frontpage", "title": "Home page"}]


def site(extra=None):
    """path -> list of responses (status, headers, body); last one repeats. Exception instance = network error."""
    m = {
        "/": [(200, {}, "<html>store</html>")],
        "/products/live-item": [(200, {}, "ok")],
        "/products/acme-linen-kurta-blue": [(404, {}, "")],
        "/products/acme-linen-kurta-blue-1": [(200, {}, "ok")],
        "/products/silk-saree-red-2": [(410, {}, "")],
        "/collections/sale/products/acme-cotton-shirt": [(404, {}, "")],
        "/products/zorbo-widget": [(404, {}, "")],
        "/products/gone-item": [(404, {}, "")],
        "/products/rate-limited-item": [(429, {"retry-after": "0"}, "")],
        "/products/loop-item": [(301, {"location": "/products/loop-b"}, "")],
        "/products/loop-b": [(301, {"location": "/products/loop-item"}, "")],
        "/products/chain-item": [(301, {"location": "/products/hop-1"}, "")],
        "/products/hop-1": [(302, {"location": "/collections/shirts"}, "")],
        "/products/dead-redirect-item": [(301, {"location": "/products/nowhere"}, "")],
        "/products/nowhere": [(404, {}, "")],
        "/collections/sarees": [(200, {}, "ok")],
        "/collections/shirts": [(200, {}, "ok")],
        "/products.json": [(200, {}, json.dumps({"products": PRODUCTS}))],
        "/collections.json": [(200, {}, json.dumps({"collections": COLLECTIONS}))],
    }
    m.update(extra or {})
    return m


class Mock:
    def __init__(self, table):
        self.t, self.calls = table, []

    def __call__(self, url, ua, timeout=20):
        p = url[len(O):] if url.startswith(O) else url
        p = p.split("?")[0]
        self.calls.append(p)
        seq = self.t.get(p, [(404, {}, "")])
        n = sum(1 for c in self.calls if c == p) - 1
        r = seq[min(n, len(seq) - 1)]
        if isinstance(r, Exception): raise r
        return r


class Base(unittest.TestCase):
    def setUp(self):
        self._orig, s.BACKOFF = (s.http_get, s.BACKOFF), [0, 0, 0]
        self.mock = Mock(site()); s.http_get = self.mock
        self.tmp = tempfile.mkdtemp()

    def tearDown(self):
        s.http_get, s.BACKOFF = self._orig

    def run_check(self, *files, table=None):
        if table: self.mock.t = table
        return s.dead_url_check(O, [os.path.join(FX, f) for f in files], "test", self.tmp, delay=0, workers=1)

    def row(self, d, path):
        return next(r for r in d["rows"] if r["path"] == path)


class InputFormats(Base):
    def test_gsc_404_export(self):
        e = s.read_old_url_file(os.path.join(FX, "gsc_404.csv"))
        self.assertEqual(len(e), 5); self.assertIsNone(e[0]["sites"])

    def test_gsc_top_linked_pages(self):
        e = s.read_old_url_file(os.path.join(FX, "gsc_top_linked.csv"))
        self.assertEqual(e[0]["sites"], 1204); self.assertEqual(e[0]["links"], 120)

    def test_ahrefs_tsv_by_header_name(self):
        e = s.read_old_url_file(os.path.join(FX, "ahrefs_pages.tsv"))
        self.assertEqual([x["sites"] for x in e], [5, 9, 0])

    def test_semrush_per_link_counts_domains(self):
        rows, _ = s.normalise_old_urls(s.read_old_url_file(os.path.join(FX, "semrush_backlinks.csv")), O)
        self.assertEqual(rows["/products/chain-item"]["sites"], 2)   # blog-a twice + www.blog-b = 2 domains

    def test_plain_list(self):
        e = s.read_old_url_file(os.path.join(FX, "plain_list.txt"))
        self.assertEqual(len(e), 3)


class Normalise(Base):
    def test_duplicates_domain_and_scope(self):
        rows, st = s.normalise_old_urls(s.read_old_url_file(os.path.join(FX, "gsc_404.csv")), O)
        self.assertIn("/products/acme-linen-kurta-blue", rows)      # trailing slash dupe merged
        self.assertIn("/products/zorbo-widget", rows)               # query stripped
        self.assertEqual(st["duplicates"], 1); self.assertEqual(st["other_domain"], 1); self.assertEqual(st["not_product"], 1)

    def test_collection_scoped_keeps_own_row(self):
        rows, _ = s.normalise_old_urls(s.read_old_url_file(os.path.join(FX, "plain_list.txt")), O)
        r = rows["/collections/sale/products/acme-cotton-shirt"]   # www + fragment stripped
        self.assertEqual(r["match_path"], "/products/acme-cotton-shirt")


class Classify(Base):
    def test_404_410_429(self):
        d = self.run_check("gsc_top_linked.csv", "ahrefs_pages.tsv")
        self.assertEqual(self.row(d, "/products/acme-linen-kurta-blue")["status"], 404)
        self.assertEqual(self.row(d, "/products/silk-saree-red-2")["status"], 410)
        rl = self.row(d, "/products/rate-limited-item")
        self.assertEqual(rl["state"], "unverified")
        self.assertNotIn("/products/rate-limited-item", [r["path"] for r in d["dead"]])
        self.assertEqual(self.mock.calls.count("/products/rate-limited-item"), 4)   # 1 + 3 retries

    def test_429_then_ok_retries(self):
        t = site({"/products/rate-limited-item": [(429, {}, ""), (404, {}, "")]})
        d = self.run_check("ahrefs_pages.tsv", table=t)
        self.assertEqual(self.row(d, "/products/rate-limited-item")["state"], "dead")

    def test_timeout_is_unverified(self):
        t = site({"/products/gone-item": [TimeoutError("timed out")]})
        d = self.run_check("ahrefs_pages.tsv", table=t)
        self.assertEqual(self.row(d, "/products/gone-item")["state"], "unverified")

    def test_existing_redirect_chain_loop_and_404_target(self):
        d = self.run_check("semrush_backlinks.csv", "ahrefs_pages.tsv")
        self.assertEqual(self.row(d, "/products/chain-item")["issue"], "chain")
        self.assertEqual(self.row(d, "/products/loop-item")["issue"], "loop")
        self.assertEqual(self.row(d, "/products/dead-redirect-item")["issue"], "ends_404")
        msgs = {(f["rule"], f["severity"]) for f in d["findings"]}
        self.assertIn(("SHP-12", "high"), msgs); self.assertIn(("SHP-12", "med"), msgs)

    def test_live_is_ignored(self):
        d = self.run_check("plain_list.txt")
        self.assertEqual(self.row(d, "/products/live-item")["state"], "live")

    def test_password_page_stops(self):
        t = site({"/": [(302, {"location": "/password"}, "")]})
        with self.assertRaises(s.PasswordProtected):
            self.run_check("plain_list.txt", table=t)


class Suggest(Base):
    def test_targets_confidence_and_no_match(self):
        d = self.run_check("gsc_top_linked.csv", "gsc_404.csv", "ahrefs_pages.tsv")
        k = self.row(d, "/products/acme-linen-kurta-blue")
        self.assertEqual((k["target"], k["confidence"]), ("/products/acme-linen-kurta-blue-1", "high"))
        sr = self.row(d, "/products/silk-saree-red-2")
        self.assertEqual((sr["target"], sr["confidence"]), ("/collections/sarees", "medium"))   # saree ~ sarees
        z = self.row(d, "/products/zorbo-widget")
        self.assertIsNone(z["target"]); self.assertIsNone(z["confidence"])
        for r in d["dead"]:
            self.assertNotIn(r["target"], ("/", "/collections/all", "/collections/frontpage"))
            self.assertTrue(r["reason"])

    def test_target_must_return_200(self):
        t = site({"/collections/sarees": [(404, {}, "")]})
        d = self.run_check("gsc_top_linked.csv", table=t)
        self.assertNotEqual(self.row(d, "/products/silk-saree-red-2")["target"], "/collections/sarees")

    def test_sitemap_fallback(self):
        t = site({"/products.json": [(404, {}, "")], "/collections.json": [(404, {}, "")],
                  "/sitemap.xml": [(200, {}, "<sitemapindex><sitemap><loc>https://demo.com/sitemap_products_1.xml</loc></sitemap>"
                                                 "<sitemap><loc>https://demo.com/sitemap_collections_1.xml</loc></sitemap></sitemapindex>")],
                  "/sitemap_products_1.xml": [(200, {}, "<urlset><url><loc>https://demo.com/products/acme-linen-kurta-blue-1</loc></url></urlset>")],
                  "/sitemap_collections_1.xml": [(200, {}, "<urlset><url><loc>https://demo.com/collections/sarees</loc></url></urlset>")]})
        d = self.run_check("gsc_top_linked.csv", table=t)
        self.assertEqual(d["catalog_source"], "sitemap")
        self.assertEqual(self.row(d, "/products/acme-linen-kurta-blue")["target"], "/products/acme-linen-kurta-blue-1")


class Output(Base):
    def test_csv_headers_and_rows(self):
        d = self.run_check("gsc_top_linked.csv", "gsc_404.csv", "ahrefs_pages.tsv")
        with open(d["csv"], newline="") as fh:
            rows = list(csv.reader(fh))
        self.assertEqual(rows[0], ["Redirect from", "Redirect to"])
        with open(d["csv"]) as fh: self.assertEqual(fh.readline().strip(), "Redirect from,Redirect to")
        self.assertIn(["/products/acme-linen-kurta-blue", "/products/acme-linen-kurta-blue-1"], rows)
        for fr, to in rows[1:]:
            self.assertTrue(fr.startswith("/") and to.startswith("/"))         # relative paths only
        with open(d["review_csv"], newline="") as fh:
            rev = list(csv.reader(fh))
        self.assertEqual(rev[0], ["Redirect from", "Redirect to", "Confidence", "Reason", "Linking sites"])
        self.assertNotIn("high", [r[2] for r in rev[1:]])
        self.assertIn("none", [r[2] for r in rev[1:]])

    def test_unknown_link_counts_and_severity(self):
        d = self.run_check("gsc_404.csv", "ahrefs_pages.tsv")
        z = self.row(d, "/products/zorbo-widget")
        self.assertIsNone(z["sites"])
        sev = {f["msg"].split()[3]: f["severity"] for f in d["findings"] if f["rule"] == "SHP-11" and f["severity"] != "info"}
        self.assertEqual(sev["/products/zorbo-widget"], "med")        # unknown links
        self.assertEqual(sev["/products/gone-item"], "low")           # known zero
        md = "\n".join(s.dead_markdown(d))
        self.assertIn("unknown", md); self.assertIn("Content → Menus → URL redirects → Import", md)

    def test_sorted_by_linking_sites_and_totals(self):
        d = self.run_check("gsc_top_linked.csv", "gsc_404.csv")
        self.assertEqual(d["dead"][0]["path"], "/products/acme-linen-kurta-blue")
        t = d["totals"]
        self.assertEqual(t["linking_sites_affected"], 1204 + 12 + 3)
        self.assertEqual(t["dead_with_backlinks"], 3)
        sev = [f["severity"] for f in d["findings"] if "acme-linen-kurta-blue" in f["msg"]]
        self.assertEqual(sev, ["high"])

    def test_not_run_section(self):
        md = "\n".join(s.dead_markdown({"not_run": True}))
        self.assertIn("not passed", md); self.assertIn("Not found (404)", md)


if __name__ == "__main__":
    unittest.main()

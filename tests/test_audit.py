"""Offline tests: python3 -m unittest discover -s tests"""
import os, sys, unittest
HERE = os.path.dirname(__file__)
sys.path.insert(0, os.path.join(HERE, "..", "shopify-seo-audit", "scripts"))
import seo_audit as s


def run(name, url):
    r = s.load_target(os.path.join(HERE, "fixtures", name), s.UA_DEFAULT)
    r["url"] = url
    r["headers"] = {"content-type": "text/html; charset=utf-8", "content-encoding": "gzip",
                    "strict-transport-security": "max-age=31536000"}
    r["status"], r["ttfb"] = 200, 0.2
    return s.analyze(r, None)


class ShopifyBad(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.p = run("shopify_product_bad.html", "https://demo.com/products/linen-kurta")
        cls.rules = {f["rule"] for f in cls.p["findings"]}

    def test_detects_shopify(self):
        self.assertTrue(self.p["shopify"]); self.assertEqual(self.p["shop"], "demo-store.myshopify.com")

    def test_expected_rules(self):
        for r in ["SRP-4", "SHP-1", "SHP-5", "SHP-7", "SHP-10", "SCH-1", "SCH-4", "SCH-5", "SCH-6",
                  "INT-1", "INT-2", "PRF-3", "PRF-6", "IMG-3", "TEC-1", "REN-3", "NXT-3", "LNK-2", "LNK-3",
                  "DUP-2", "SOC-1"]:
            self.assertIn(r, self.rules, r)

    def test_price_mismatch(self):
        msg = next(f["msg"] for f in self.p["findings"] if f["rule"] == "SCH-4")
        self.assertIn("1499", msg.replace(".0", ""))


class CleanArticle(unittest.TestCase):
    def test_scores_high(self):
        p = run("clean_article.html", "https://demo.com/blogs/journal/wash-linen")
        bad = [f for f in p["findings"] if f["severity"] in ("high", "med")]
        self.assertEqual(bad, [], bad)
        self.assertGreaterEqual(s.page_score(p), 95)


if __name__ == "__main__":
    unittest.main()

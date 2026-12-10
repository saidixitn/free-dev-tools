"""SEO guards on the built site: titles, descriptions, one H1, sitemaps, honest status claims."""
import html
import os
import re
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest import mock

from freedevtools import catalog, site


def _get(pattern, text):
    m = re.search(pattern, text, re.S)
    return html.unescape(m.group(1)).strip() if m else ""


class BuiltSiteSeoTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.out = Path(cls.tmp.name)
        os.environ["FDT_NO_OG"] = "1"
        with mock.patch.object(site, "OUT", cls.out):
            s = site.Site(catalog.load_catalog(), catalog.load_status(), catalog.load_config(), base="")
            s.build()
        cls.pages = {}
        for p in cls.out.rglob("*.html"):
            t = p.read_text(encoding="utf-8")
            if "noindex" not in _get(r'<meta name="robots" content="(.*?)"', t):
                cls.pages[str(p.relative_to(cls.out))] = t

    @classmethod
    def tearDownClass(cls):
        os.environ.pop("FDT_NO_OG", None)
        cls.tmp.cleanup()

    def test_titles_short_and_unique(self):
        seen = {}
        for path, t in self.pages.items():
            title = _get(r"<title>(.*?)</title>", t)
            self.assertTrue(0 < len(title) <= 60, f"{path}: {title!r}")
            self.assertNotIn(title, seen, f"{path} duplicates {seen.get(title)}")
            seen[title] = path

    def test_descriptions_sized_and_unique(self):
        seen = set()
        for path, t in self.pages.items():
            d = _get(r'<meta name="description" content="(.*?)"', t)
            self.assertTrue(70 <= len(d) <= 160, f"{path}: {len(d)} {d!r}")
            self.assertNotIn("..", d.replace("...", ""), path)
            self.assertNotIn(d, seen, path)
            seen.add(d)

    def test_one_h1_per_page(self):
        for path, t in self.pages.items():
            self.assertEqual(len(re.findall(r"<h1[ >]", t)), 1, path)

    def test_no_false_verified_claim(self):
        status = catalog.load_status().get("tools", {})
        for path, t in self.pages.items():
            m = re.match(r"tool[\\/]([^\\/]+)[\\/]index\.html", path)
            if not m:
                continue
            state = (status.get(m.group(1)) or {}).get("verified")
            d = _get(r'<meta name="description" content="(.*?)"', t)
            if not state:
                self.assertNotIn("verified", d.lower(), path)

    def test_sitemap_index_lists_existing_sitemaps(self):
        ns = {"s": "http://www.sitemaps.org/schemas/sitemap/0.9"}
        idx = ET.parse(self.out / "sitemap.xml").getroot()
        locs = [e.text for e in idx.findall("s:sitemap/s:loc", ns)]
        self.assertGreaterEqual(len(locs), 5)
        for loc in locs:
            part = ET.parse(self.out / loc.rsplit("/", 1)[1]).getroot()
            self.assertTrue(part.findall("s:url/s:lastmod", ns), loc)
        robots = (self.out / "robots.txt").read_text(encoding="utf-8")
        self.assertIn("Sitemap:", robots)


if __name__ == "__main__":
    unittest.main()

#!/usr/bin/env python3
"""The link check of tools/docs finds what is wrong in a built manual, and nothing else.

It runs lychee, so this program has to be on the PATH. No program listens at HOST.
"""

import subprocess
import tempfile
import unittest
from pathlib import Path

LINKS = Path(__file__).resolve().parents[1] / "tools" / "docs" / "links.sh"
HOST = "http://localhost:1/"
HOME = HOST + "kit/"
PAGE = """\
<!doctype html><html><head><title>Kit</title>
<link rel="canonical" href="{address}"></head>
<body><h1 id="top">Kit</h1>{body}</body></html>
"""


class Manual(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.page("index.html")
        self.page("guide/index.html")

    def page(self, name, *links):
        path = self.root / "site" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        body = "".join(f'<a href="{link}">link</a>' for link in links)
        path.write_text(PAGE.format(address=HOME + name, body=body), encoding="utf-8")

    def links(self, which):
        done = subprocess.run(
            ["bash", str(LINKS), which, "site"],
            cwd=self.root,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )
        return done.returncode, done.stdout


class Inside(Manual):
    def test_pages_folders_and_places_are_found(self):
        self.page("index.html", "guide/index.html#top", "guide/", "/guide/", "#top", HOME + "gone")
        code, output = self.links("inside")
        self.assertEqual(code, 0, output)

    def test_what_is_missing_is_named(self):
        for link in ("gone.html", "guide/index.html#gone", "#gone", "guide/gone/"):
            with self.subTest(link):
                self.page("index.html", link)
                code, output = self.links("inside")
                self.assertEqual(code, 2, output)
                self.assertIn("gone", output)

    def test_a_range_of_lines_in_a_rust_source_is_left_out(self):
        self.page("api/src/kit/lib.rs.html")
        self.page("index.html", "api/src/kit/lib.rs.html#3-14", "api/src/kit/lib.rs.html#7")
        code, output = self.links("inside")
        self.assertEqual(code, 0, output)

    def test_the_page_for_a_wrong_address_is_left_out(self):
        self.page("404.html", "gone.html")
        code, output = self.links("inside")
        self.assertEqual(code, 0, output)


class Outside(Manual):
    def test_the_manual_itself_is_left_out(self):
        self.page("index.html", HOME + "new.html", "gone.html")
        code, output = self.links("outside")
        self.assertEqual(code, 0, output)

    def test_a_site_that_does_not_answer_is_named(self):
        self.page("index.html", HOST + "other/")
        code, output = self.links("outside")
        self.assertEqual(code, 2, output)
        self.assertIn(HOST + "other/", output)

        ignored = f"# It is always down.\n^{HOST}other/\n"
        (self.root / ".lycheeignore").write_text(ignored, encoding="utf-8")
        code, output = self.links("outside")
        self.assertEqual(code, 0, output)


if __name__ == "__main__":
    unittest.main()

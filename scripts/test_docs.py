#!/usr/bin/env python3
"""The scripts of tools/docs find what is wrong in a manual, and nothing else.

They run lychee and pandoc, so these programs have to be on the PATH. No program listens at HOST.
"""

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

TOOLS = Path(__file__).resolve().parents[1] / "tools" / "docs"
LINKS = TOOLS / "links.sh"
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
        self.page("index.html", "guide/index.html#top", "guide/", "/guide/", "#top", HOME + "guide/")
        code, output = self.links("inside")
        self.assertEqual(code, 0, output)

    def test_what_is_missing_is_named(self):
        for link in ("gone.html", "guide/index.html#gone", "#gone", "guide/gone/", HOME + "gone"):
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


    def test_a_link_into_the_manual_by_its_address_is_looked_up_in_the_site(self):
        for name in ("README.md", "skills/kit/SKILL.md"):
            with self.subTest(name):
                path = self.root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(f"[a]({HOME}guide/#top) [b]({HOME}guide/index)\n")
                code, output = self.links("inside")
                self.assertEqual(code, 0, output)
                path.write_text(f"[a]({HOME}guide/gone.html)\n")
                code, output = self.links("inside")
                self.assertEqual(code, 2, output)
                self.assertIn("guide/gone.html", output)
                path.write_text("")

    def test_a_file_that_the_readme_names_exists(self):
        (self.root / "README.md").write_text("[licence](LICENSE)\n")
        code, output = self.links("inside")
        self.assertEqual(code, 2, output)
        (self.root / "LICENSE").write_text("MIT\n")
        code, output = self.links("inside")
        self.assertEqual(code, 0, output)


class Outside(Manual):
    def test_the_manual_itself_is_left_out(self):
        self.page("index.html", HOME + "new.html", "gone.html")
        code, output = self.links("outside")
        self.assertEqual(code, 0, output)

    def test_a_link_from_the_root_of_the_site_belongs_to_the_manual(self):
        self.page("guide/index.html", "/llms.txt")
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


SESSION = """\
#+title: Kit

#+begin_src text :tangle notes.txt
three
,* lines
here
#+end_src

#+begin_src python
lines = open("notes.txt").read().splitlines()
print(lines[1])
#+end_src

#+begin_example
,* lines
#+end_example

#+begin_src python :eval no
import gone
#+end_src

#+BEGIN_SRC python
print(len(lines))
#+END_SRC

#+RESULTS:
#+BEGIN_EXAMPLE
3
#+END_EXAMPLE
"""


class Examples(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        subprocess.run(["git", "init", "-q", self.root], check=True)

    def run_page(self, text, *options):
        (self.root / "page.org").write_text(text, encoding="utf-8")
        done = subprocess.run(
            [sys.executable, str(TOOLS / "examples.py"), *options, "page.org"],
            cwd=self.root,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )
        return done.returncode, done.stdout

    def test_the_blocks_of_a_page_are_one_session(self):
        code, output = self.run_page(SESSION)
        self.assertEqual(code, 0, output)
        self.assertIn("2 example(s), 0 fault(s)", output)
        self.assertFalse((self.root / "notes.txt").exists())

    def test_a_page_can_use_the_current_folder(self):
        code, output = self.run_page(SESSION, "--here")
        self.assertEqual(code, 0, output)
        self.assertTrue((self.root / "notes.txt").exists())

    def test_what_a_page_shows_has_to_be_what_the_example_prints(self):
        code, output = self.run_page(SESSION.replace("\n3\n", "\n4\n"))
        self.assertEqual(code, 1, output)
        self.assertIn("page.org:22: FAILED", output)

    def test_an_example_that_stops_is_named(self):
        code, output = self.run_page(SESSION.replace(" :eval no", ""))
        self.assertEqual(code, 1, output)
        self.assertIn("No module named 'gone'", output)

    def test_a_page_without_an_example_is_a_fault(self):
        code, output = self.run_page("#+title: Kit\n")
        self.assertEqual(code, 1, output)
        self.assertIn("no example to run", output)

    def test_an_included_file_has_to_exist(self):
        code, output = self.run_page('#+include: "../kit/examples/a.rs" src rust\n')
        self.assertEqual(code, 1, output)
        self.assertIn("a.rs", output)


GUIDE = """\
#+title: Use the kit

#+begin_export rst
.. note:: For the manual only.
#+end_export

Read [[file:api.org::#top][the interface]], [[file:../LICENSE][the licence]] or [[https://example.org/a.org][a site]].

* First steps

#+begin_src bash
kit --help
#+end_src
"""


class Markdown(unittest.TestCase):
    def test_every_page_is_written_once(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for name, text in {
                "docs/guide.org": GUIDE,
                "docs/raw.org": "#+title: Raw\n\n#+begin_export rst\n.. toctree::\n#+end_export\n",
                "docs/newsfragments/1.org": "A change.\n",
                "README.md": "# Kit\n",
                "untracked.md": "",
            }.items():
                (root / name).parent.mkdir(parents=True, exist_ok=True)
                (root / name).write_text(text, encoding="utf-8")
            subprocess.run(["git", "init", "-q", root], check=True)
            subprocess.run(["git", "add", "README.md", "docs"], cwd=root, check=True)
            subprocess.run(["bash", str(TOOLS / "markdown.sh"), "out"], cwd=root, check=True)
            out = root / "out"
            pages = sorted(str(path.relative_to(out)) for path in out.rglob("*") if path.is_file())
            self.assertEqual(pages, ["README.md", "docs/guide.md"])
            text = (out / "docs" / "guide.md").read_text(encoding="utf-8")
        self.assertTrue(text.startswith("# Use the kit\n"), text)
        self.assertIn("\n## First steps\n", text)
        self.assertIn("(../LICENSE)", text)
        self.assertIn("(https://example.org/a.org)", text)
        self.assertIn("(api.md#top)", text)
        self.assertRegex(text, r"``` ?bash\nkit --help\n```")
        self.assertNotIn("For the manual only", text)

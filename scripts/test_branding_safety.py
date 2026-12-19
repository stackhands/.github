#!/usr/bin/env python3
"""ecosystem.json values cannot break out of generated Python or HTML."""
import ast
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

BRANDING = Path(__file__).resolve().parent.parent / "branding"


def load(name):
    path = BRANDING / f"{name}.py"
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class BrandingSafety(unittest.TestCase):
    def test_control_characters_are_refused(self):
        sync = load("sync")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "ecosystem.json"
            path.write_text(json.dumps([{"job": "ok\nid"}]), encoding="utf-8")
            with self.assertRaises(SystemExit):
                sync.load_tools(path)

    def test_nav_block_is_a_python_literal(self):
        sync = load("sync")
        entries = [{
            "name": "eb-local",
            "repo": "https://github.com/stackhands/eb-local",
            "docs": "https://stackhands.github.io/eb-local/",
            "job": 'say "hi" }, payload',
        }]
        sync.tools = lambda: entries
        text = sync.nav_block("other", 0)
        value = ast.literal_eval(text[text.index("{") : text.rindex("}") + 1])
        self.assertEqual(value["children"][-1]["summary"], 'say "hi" }, payload')
        self.assertNotIn("payload',", text)

    def test_antics_token_is_rejected_outside_the_alphabet(self):
        sync = load("sync")
        sync.tools = lambda: [{"name": "eb-local", "antics_token": 'x"></script>'}]
        with self.assertRaises(SystemExit):
            sync.antics_head_block("eb-local")

    def test_conf_quotes_docs_and_repo(self):
        scaffold = load("scaffold_docs")
        text = scaffold.render_conf(
            "eb-local",
            "https://stackhands.github.io/eb-local/",
            "https://github.com/stackhands/eb-local",
        )
        self.assertIn('html_baseurl = "https://stackhands.github.io/eb-local/"', text)
        self.assertIn('"github_url": "https://github.com/stackhands/eb-local"', text)
        with self.assertRaises(SystemExit):
            scaffold.require_safe("docs", 'x"\nimport os')


if __name__ == "__main__":
    unittest.main()

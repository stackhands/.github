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
        self.assertIn('html_css_files = ["stackhands.css"]', text)
        self.assertIn('html_extra_path = ["_extra"]', text)
        with self.assertRaises(SystemExit):
            scaffold.require_safe("docs", 'x"\nimport os')

    def test_css_self_hosts_fonts_without_external_cdns(self):
        css = (BRANDING / "stackhands.css").read_text(encoding="utf-8")
        self.assertIn("Atkinson Hyperlegible Next", css)
        self.assertIn("JetBrains Mono", css)
        self.assertNotIn("fonts.googleapis.com", css)
        self.assertNotIn("fonts.gstatic.com", css)
        self.assertNotIn("cdn.jsdelivr.net", css)
        fonts_dir = BRANDING / "fonts"
        expected = {
            "atkinson-hyperlegible-next-latin-wght-normal.woff2",
            "atkinson-hyperlegible-next-latin-wght-italic.woff2",
            "atkinson-hyperlegible-next-latin-ext-wght-normal.woff2",
            "atkinson-hyperlegible-next-latin-ext-wght-italic.woff2",
            "jetbrains-mono-latin-wght-normal.woff2",
            "jetbrains-mono-latin-ext-wght-normal.woff2",
            "OFL-atkinson-hyperlegible-next.txt",
            "OFL-jetbrains-mono.txt",
        }
        for name in expected:
            self.assertTrue((fonts_dir / name).is_file(), f"missing font asset: {name}")

    def test_scaffold_docs_writes_sota_artifacts_and_passes_check(self):
        import hashlib
        import subprocess
        import sys

        scaffold = load("scaffold_docs")
        with tempfile.TemporaryDirectory() as tmp:
            checkout = Path(tmp)
            (checkout / "README.md").write_text("# eb-local\n<!-- docs:start -->\nHello\n", encoding="utf-8")
            scaffold.main("eb-local", str(checkout))

            head = (checkout / "docs" / "_templates" / "partials" / "extra-head.html").read_text(encoding="utf-8")
            self.assertIn('<meta name="color-scheme" content="light dark">', head)
            self.assertIn('rel="alternate" type="text/markdown"', head)
            self.assertIn('rel="service-doc" type="application/json"', head)
            self.assertIn("stackhands-webmcp.js", head)
            webfonts = (checkout / "docs" / "_templates" / "partials" / "webfonts.html").read_text(encoding="utf-8")
            self.assertIn("atkinson-hyperlegible-next-latin-wght-normal.woff2", webfonts)
            self.assertNotIn("fonts.googleapis.com", webfonts)

            self.assertTrue((checkout / "docs" / "_static" / "stackhands-webmcp.js").is_file())
            self.assertTrue((checkout / "docs" / "_static" / "fonts" / "atkinson-hyperlegible-next-latin-wght-normal.woff2").is_file())
            self.assertTrue((checkout / "docs" / "_static" / "fonts" / "jetbrains-mono-latin-wght-normal.woff2").is_file())

            extra = checkout / "docs" / "_extra"
            robots = (extra / "robots.txt").read_text(encoding="utf-8")
            self.assertIn("Content-Signal: ai-train=yes, search=yes, ai-input=yes", robots)
            self.assertIn("Sitemap: https://stackhands.github.io/eb-local/sitemap.xml", robots)

            summary_md = (extra / "llms.txt").read_text(encoding="utf-8")
            self.assertIn("# eb-local", summary_md)
            self.assertIn("https://stackhands.github.io/eb-local/.well-known/agent-skills/index.json", summary_md)

            skill_md = (extra / ".well-known" / "agent-skills" / "eb-local" / "SKILL.md").read_text(encoding="utf-8")
            index = json.loads((extra / ".well-known" / "agent-skills" / "index.json").read_text(encoding="utf-8"))
            self.assertEqual(index["$schema"], "https://schemas.agentskills.io/discovery/0.2.0/schema.json")
            self.assertEqual(len(index["skills"]), 1)
            skill = index["skills"][0]
            self.assertEqual(skill["name"], "eb-local")
            self.assertEqual(skill["type"], "skill-md")
            expected_digest = "sha256:" + hashlib.sha256(skill_md.encode("utf-8")).hexdigest()
            self.assertEqual(skill["digest"], expected_digest)

            sec = (extra / ".well-known" / "security.txt").read_text(encoding="utf-8")
            self.assertIn("Contact: mailto:security@turtletech.us", sec)
            self.assertIn("Canonical: https://stackhands.github.io/eb-local/.well-known/security.txt", sec)

            res = subprocess.run(
                [
                    sys.executable,
                    str(BRANDING / "sync.py"),
                    "eb-local",
                    str(checkout),
                    "--static",
                    "docs/_static",
                    "--templates",
                    "docs/_templates",
                    "--sync-css",
                    "--sync-analytics",
                    "--extra",
                    "docs/_extra",
                    "--check",
                ],
                capture_output=True,
                text=True,
            )
            self.assertEqual(res.returncode, 0, res.stderr)

    def test_extract_clearsigned_body_skips_armor_headers(self):
        sync = load("sync")
        body = sync.security_txt_body("eb-local")
        signed = (
            "-----BEGIN PGP SIGNED MESSAGE-----\n"
            "Hash: SHA512\n\n"
            + body
            + "\n-----BEGIN PGP SIGNATURE-----\nfake-sig\n-----END PGP SIGNATURE-----\n"
        )
        self.assertEqual(sync._extract_clearsigned_body(signed), body)


if __name__ == "__main__":
    unittest.main()

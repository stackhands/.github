#!/usr/bin/env python3
"""The org SBOM keeps a 40-hex fragment even when the URL also names a tag."""
import hashlib
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent / "tools" / "sbom.py"


def load():
    spec = importlib.util.spec_from_file_location("stackhands_sbom", ROOT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class SbomPin(unittest.TestCase):
    def test_tag_plus_commit_uses_the_commit(self):
        sbom = load()
        sha = "0123456789abcdef0123456789abcdef01234567"
        zon = (
            ".{\n"
            "  .name = .eb_keep_logs,\n"
            '  .version = "0.4.0",\n'
            "  .dependencies = .{\n"
            "    .zig_common = .{\n"
            f'      .url = "git+https://github.com/stackhands/zig-common?ref=v1.2.3#{sha}",\n'
            '      .hash = "zig_common-1.2.3-abcdefghijklmnopqrstuvwxyz",\n'
            "    },\n"
            "  },\n"
            "}\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            binary = Path(tmp) / "eb-keep-logs-0.4.0-x86_64-linux-musl"
            binary.write_bytes(b"\x7fELF")
            doc = sbom.sbom(binary, zon, "0.17.1", sha, name="eb-keep-logs")
        dep = next(item for item in doc["components"] if item["name"] == "zig-common")
        self.assertEqual(dep["version"], sha)
        self.assertTrue(dep["purl"].endswith("@" + sha))
        self.assertEqual(dep["bom-ref"], dep["purl"])
        self.assertIn({"alg": "SHA-1", "content": sha}, dep["hashes"])
        self.assertIn({"name": "git:tag", "value": "v1.2.3"}, dep["properties"])
        self.assertTrue(doc["metadata"]["component"]["purl"].endswith("@" + sha))
        self.assertEqual(doc["metadata"]["component"]["version"], "0.4.0")
        self.assertEqual(
            hashlib.sha256(b"\x7fELF").hexdigest(),
            doc["metadata"]["component"]["hashes"][0]["content"],
        )


if __name__ == "__main__":
    unittest.main()

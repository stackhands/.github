#!/usr/bin/env python3
"""published.py accepts a folder that a registry holds byte for byte, and names each difference."""

import hashlib
import http.server
import json
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "tools" / "release" / "published.py"
FILES = {"demo-1.2.3-py3-none-any.whl": b"wheel", "demo-1.2.3.tar.gz": b"source"}


def digest(content):
    return hashlib.sha256(content).hexdigest()


class Registry(unittest.TestCase):
    """A registry on this machine answers as PyPI and crates.io do, from the folder `site`."""

    registry = "pypi"

    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.dist = self.root / "dist"
        self.dist.mkdir()
        for name, content in FILES.items():
            (self.dist / name).write_bytes(content)
        site = self.root / "site"

        class Handler(http.server.SimpleHTTPRequestHandler):
            def __init__(self, *arguments, **options):
                super().__init__(*arguments, directory=str(site), **options)

            def log_message(self, *arguments):
                pass

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def publish(self, files, version="1.2.3"):
        page = self.root / "site" / "pypi" / "demo" / version / "json"
        page.parent.mkdir(parents=True, exist_ok=True)
        urls = [{"filename": name, "digests": {"sha256": digest(content)}} for name, content in files.items()]
        page.write_text(json.dumps({"urls": urls}))

    def run_script(self, wait="0"):
        self.host = f"127.0.0.1:{self.server.server_address[1]}"
        command = [sys.executable, str(SCRIPT), self.registry, str(self.dist)]
        command += ["--index", f"http://{self.host}", "--wait", wait]
        return subprocess.run(command, capture_output=True, text=True, check=False)


class PyPI(Registry):
    def test_the_same_files_pass(self):
        self.publish(FILES)
        done = self.run_script()
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn(f"{self.host} has every file of", done.stdout)

    def test_an_index_with_more_files_passes(self):
        self.publish(FILES | {"demo-1.2.3-cp312-cp312-win_amd64.whl": b"other"})
        self.assertEqual(self.run_script().returncode, 0)

    def test_another_digest_is_named(self):
        self.publish(FILES | {"demo-1.2.3.tar.gz": b"an earlier build"})
        done = self.run_script()
        self.assertEqual(done.returncode, 1)
        self.assertIn("::error::demo-1.2.3.tar.gz has the digest", done.stdout)
        self.assertNotIn("any.whl", done.stdout)

    def test_a_missing_file_is_named(self):
        self.publish({"demo-1.2.3.tar.gz": FILES["demo-1.2.3.tar.gz"]})
        done = self.run_script()
        self.assertEqual(done.returncode, 1)
        self.assertIn(f"::error::{self.host} has no file demo-1.2.3-py3-none-any.whl.", done.stdout)

    def test_a_missing_version_is_named(self):
        self.publish(FILES, version="1.2.2")
        done = self.run_script()
        self.assertEqual(done.returncode, 1)
        self.assertIn(f"{self.host} has no version 1.2.3 of demo", done.stdout)

    def test_an_empty_folder_is_a_fault(self):
        for path in self.dist.iterdir():
            path.unlink()
        done = self.run_script()
        self.assertEqual(done.returncode, 1)
        self.assertIn("holds no wheel and no source distribution", done.stdout)

    def test_the_question_is_asked_again_while_there_is_time(self):
        timer = threading.Timer(2, self.publish, [FILES])
        timer.start()
        self.addCleanup(timer.cancel)
        done = self.run_script(wait="30")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)

    def test_a_name_with_a_hyphen_keeps_its_version(self):
        (self.dist / "demo-1.2.3.tar.gz").rename(self.dist / "demo-tools-1.2.3.tar.gz")
        (self.dist / "demo-1.2.3-py3-none-any.whl").unlink()
        page = self.root / "site" / "pypi" / "demo-tools" / "1.2.3" / "json"
        page.parent.mkdir(parents=True)
        urls = [{"filename": "demo-tools-1.2.3.tar.gz", "digests": {"sha256": digest(b"source")}}]
        page.write_text(json.dumps({"urls": urls}))
        self.assertEqual(self.run_script().returncode, 0)


class Crates(Registry):
    registry = "crates"

    def setUp(self):
        super().setUp()
        for path in self.dist.iterdir():
            path.unlink()

    def pack(self, name, content=b"archive", folder="."):
        (self.dist / folder).mkdir(exist_ok=True)
        (self.dist / folder / name).write_bytes(content)

    def publish(self, crate, version, content=b"archive"):
        entry = self.root / "site" / "api" / "v1" / "crates" / crate / version
        entry.parent.mkdir(parents=True, exist_ok=True)
        entry.write_text(json.dumps({"version": {"checksum": digest(content)}}))

    def test_the_same_archives_pass(self):
        self.pack("demo-1.2.3.crate")
        self.pack("demo-cli-1.2.3.crate", b"program")
        self.publish("demo", "1.2.3")
        self.publish("demo-cli", "1.2.3", b"program")
        done = self.run_script()
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn(f"{self.host} has every file of", done.stdout)

    def test_the_archives_that_a_newer_cargo_leaves_pass(self):
        self.pack("demo-1.2.3.crate", folder="tmp-crate")
        self.pack("demo-cli-1.2.3.crate", b"program", folder="tmp-crate")
        self.publish("demo", "1.2.3")
        self.publish("demo-cli", "1.2.3", b"program")
        done = self.run_script()
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn(f"{self.host} has every file of {self.dist / 'tmp-crate'}", done.stdout)

    def test_each_archive_that_a_newer_cargo_leaves_is_compared(self):
        self.pack("demo-1.2.3.crate", folder="tmp-crate")
        self.pack("demo-cli-1.2.3.crate", b"program", folder="tmp-crate")
        self.publish("demo", "1.2.3")
        self.publish("demo-cli", "1.2.3", b"an earlier program")
        done = self.run_script()
        self.assertEqual(done.returncode, 1)
        self.assertIn("::error::demo-cli-1.2.3.crate has the digest", done.stdout)

    def test_an_uploaded_archive_goes_before_one_that_was_only_packed(self):
        self.pack("demo-1.2.3.crate", b"packed before the upload")
        self.pack("demo-1.2.3.crate", folder="tmp-crate")
        self.publish("demo", "1.2.3")
        done = self.run_script()
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)

    def test_an_empty_folder_of_a_newer_cargo_hides_no_archive(self):
        self.pack("demo-1.2.3.crate")
        (self.dist / "tmp-crate").mkdir()
        self.publish("demo", "1.2.3")
        self.assertEqual(self.run_script().returncode, 0)

    def test_another_digest_is_named(self):
        self.pack("demo-1.2.3.crate")
        self.publish("demo", "1.2.3", b"an earlier archive")
        done = self.run_script()
        self.assertEqual(done.returncode, 1)
        self.assertIn("::error::demo-1.2.3.crate has the digest", done.stdout)

    def test_a_missing_version_is_named(self):
        self.pack("demo-1.2.3.crate")
        self.publish("demo", "1.2.2")
        done = self.run_script()
        self.assertEqual(done.returncode, 1)
        self.assertIn(f"{self.host} has no version 1.2.3 of demo", done.stdout)

    def test_a_version_before_a_release_keeps_its_hyphen(self):
        self.pack("demo-2-1.2.3-rc.1.crate")
        self.publish("demo-2", "1.2.3-rc.1")
        self.assertEqual(self.run_script().returncode, 0)

    def test_a_folder_without_archives_is_a_fault(self):
        done = self.run_script()
        self.assertEqual(done.returncode, 1)
        self.assertIn("holds no crate archive", done.stdout)


if __name__ == "__main__":
    unittest.main()

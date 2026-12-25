#!/usr/bin/env python3
"""live.sh passes when an address serves the commit of the build, and waits for it."""

import http.server
import subprocess
import tempfile
import threading
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "tools" / "docs" / "live.sh"
COMMIT = "0123456789abcdef0123456789abcdef01234567"


class Live(unittest.TestCase):
    """A host on this machine serves the folder `site`."""

    def setUp(self):
        self.site = site = Path(self.enterContext(tempfile.TemporaryDirectory()))

        class Handler(http.server.SimpleHTTPRequestHandler):
            def __init__(self, *arguments, **options):
                super().__init__(*arguments, directory=str(site), **options)

            def log_message(self, *arguments):
                pass

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def serve(self, commit):
        (self.site / "source-revision.txt").write_text(commit + "\n")

    def run_script(self, seconds="0"):
        address = f"http://127.0.0.1:{self.server.server_address[1]}/"
        command = ["bash", str(SCRIPT), address, COMMIT, seconds]
        return subprocess.run(command, capture_output=True, text=True, check=False)

    def test_the_commit_of_the_build_passes(self):
        self.serve(COMMIT)
        done = self.run_script()
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn(f"serves the manual of {COMMIT}", done.stdout)

    def test_another_commit_is_named(self):
        self.serve("f" * 40)
        done = self.run_script()
        self.assertEqual(done.returncode, 1)
        self.assertIn("::error::", done.stdout)
        self.assertIn("f" * 40, done.stdout)

    def test_a_site_without_the_file_fails(self):
        self.assertEqual(self.run_script().returncode, 1)

    def test_the_address_is_asked_again_while_there_is_time(self):
        self.serve("f" * 40)
        timer = threading.Timer(2, self.serve, [COMMIT])
        timer.start()
        self.addCleanup(timer.cancel)
        done = self.run_script(seconds="60")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)


if __name__ == "__main__":
    unittest.main()

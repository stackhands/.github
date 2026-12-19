#!/usr/bin/env python3
"""ship-ecosystem.sh pins .dependencies.zig_common, not a comment."""
import os
import subprocess
import tempfile
import textwrap
import unittest
from pathlib import Path

SHIP = Path(__file__).resolve().parent.parent.parent / "ship-ecosystem.sh"
URL = "git+https://github.com/stackhands/zig-common?ref=v1.2.3#0123456789abcdef0123456789abcdef01234567"
HASH = "zig_common-1.2.3-abcdefghijklmnopqrstuvwxyz012345"
OLD_URL = "git+https://github.com/stackhands/zig-common?ref=v0.1.0#aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
OLD_HASH = "zig_common-0.1.0-oldhasholdhasholdhashold"


def pin(repo: Path) -> subprocess.CompletedProcess[str]:
    env = dict(
        os.environ,
        GIT_AUTHOR_NAME="pin-test",
        GIT_AUTHOR_EMAIL="pin-test@example.com",
        GIT_COMMITTER_NAME="pin-test",
        GIT_COMMITTER_EMAIL="pin-test@example.com",
    )
    script = textwrap.dedent(f"""
        set -euo pipefail
        source {SHIP}
        pin_zig_common_in_repo {repo} '{URL}' '{HASH}' 0123456789ab
    """)
    return subprocess.run(["bash", "-c", script], capture_output=True, text=True, env=env)


@unittest.skipUnless(SHIP.is_file(), "requires parent stackhands workspace")
class PinZon(unittest.TestCase):
    def test_comment_stays_and_live_block_changes(self):
        with tempfile.TemporaryDirectory(prefix="pin-zon-") as tmp:
            repo = Path(tmp)
            zon = repo / "build.zig.zon"
            zon.write_text(
                "\n".join([
                    f'// .zig_common = .{{ .url = "https://example.invalid/old", .hash = "placeholder" }}',
                    ".{",
                    "    .name = .eb_local,",
                    '    .version = "1.0.0",',
                    "    .dependencies = .{",
                    "        .zig_common = .{",
                    f'            .url = "{OLD_URL}",',
                    f'            .hash = "{OLD_HASH}",',
                    "        },",
                    "    },",
                    "}",
                    "",
                ]),
                encoding="utf-8",
            )
            env = dict(
                os.environ,
                GIT_AUTHOR_NAME="pin-test",
                GIT_AUTHOR_EMAIL="pin-test@example.com",
                GIT_COMMITTER_NAME="pin-test",
                GIT_COMMITTER_EMAIL="pin-test@example.com",
            )
            subprocess.run(["git", "init", "-q", "-b", "develop", str(repo)], check=True, env=env)
            subprocess.run(["git", "-C", str(repo), "add", "build.zig.zon"], check=True, env=env)
            subprocess.run(["git", "-C", str(repo), "commit", "-q", "-m", "init"], check=True, env=env)
            proc = pin(repo)
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            text = zon.read_text(encoding="utf-8")
            self.assertIn("https://example.invalid/old", text)
            self.assertIn('.hash = "placeholder"', text)
            self.assertIn(URL, text)
            self.assertIn(HASH, text)
            self.assertNotIn(OLD_URL, text)
            self.assertNotIn(OLD_HASH, text)
            again = pin(repo)
            self.assertEqual(again.returncode, 0, again.stdout + again.stderr)
            self.assertIn("already pinned", again.stdout)


if __name__ == "__main__":
    unittest.main()

#!/usr/bin/env python3
"""Offline unit tests for scripts/install-stackhands.sh against realistic release shapes."""
import hashlib
import io
import json
import os
import stat
import subprocess
import tarfile
import tempfile
import threading
import unittest
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent / "install-stackhands.sh"


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, format, *args):
        pass


def make_tar_xz(dest: Path, root_dir: str, binaries: dict[str, bytes]) -> None:
    with tarfile.open(dest, "w:xz") as tf:
        for name, data in binaries.items():
            info = tarfile.TarInfo(f"{root_dir}/{name}")
            info.size = len(data)
            info.mode = 0o755
            tf.addfile(info, io.BytesIO(data))


class InstallStackhandsTests(unittest.TestCase):
    def test_dry_run_lists_all_tools(self):
        proc = subprocess.run(
            ["bash", str(SCRIPT), "--dry-run", "--arch", "x86_64", "--prefix", "/tmp/sh-test"],
            capture_output=True,
            text=True,
            check=True,
        )
        for tool in (
            "eb-stack",
            "eb-local",
            "eb-pipeline",
            "eb-staged-rebuild",
            "eb-keep-logs",
            "eessi-arch-guard",
            "rfc9162",
        ):
            self.assertIn(tool, proc.stdout)

    def test_install_verifies_checksums_and_multi_binary_tarballs(self):
        with tempfile.TemporaryDirectory(prefix="sh-install-test-") as tmp:
            root = Path(tmp)
            srv_dir = root / "srv"
            srv_dir.mkdir()
            prefix = root / "bin"

            # 1. eb-stack: cargo-dist style with macOS .sha256 listed first + sha256.sum + per-asset .sha256
            eb_stack_tar = srv_dir / "eb_stack-x86_64-unknown-linux-musl.tar.xz"
            make_tar_xz(eb_stack_tar, "eb_stack-x86_64-unknown-linux-musl", {"eb-stack": b"#!/bin/sh\necho eb-stack\n"})
            eb_stack_sha = hashlib.sha256(eb_stack_tar.read_bytes()).hexdigest()
            (srv_dir / "eb_stack-aarch64-apple-darwin.tar.xz.sha256").write_text("0" * 64 + "  eb_stack-aarch64-apple-darwin.tar.xz\n")
            (srv_dir / "eb_stack-x86_64-unknown-linux-musl.tar.xz.sha256").write_text(f"{eb_stack_sha}  {eb_stack_tar.name}\n")

            # 2. eb-pipeline: multi-binary tarball with bare-hash .sha256 sidecar
            eb_pipe_tar = srv_dir / "eb-pipeline-x86_64-unknown-linux-musl.tar.xz"
            make_tar_xz(
                eb_pipe_tar,
                "eb-pipeline-x86_64-unknown-linux-musl",
                {
                    "eb-pipeline": b"#!/bin/sh\necho eb-pipeline\n",
                    "eb-cvmfs": b"#!/bin/sh\necho eb-cvmfs\n",
                    "eb-junit": b"#!/bin/sh\necho eb-junit\n",
                },
            )
            eb_pipe_sha = hashlib.sha256(eb_pipe_tar.read_bytes()).hexdigest()
            (srv_dir / "eb-pipeline-x86_64-unknown-linux-musl.tar.xz.sha256").write_text(f"{eb_pipe_sha}\n")

            # 3. eb-local: bare static musl binary + SHA256SUMS
            eb_local_bin = srv_dir / "eb-local-3.10.0-x86_64-linux-musl"
            eb_local_bin.write_bytes(b"#!/bin/sh\necho eb-local\n")
            eb_local_sha = hashlib.sha256(eb_local_bin.read_bytes()).hexdigest()
            (srv_dir / "SHA256SUMS").write_text(
                f"{'f' * 64}  eb-local-3.10.0-aarch64-linux-musl\n{eb_local_sha}  {eb_local_bin.name}\n"
            )

            handler = partial(QuietHandler, directory=str(srv_dir))
            server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
            port = server.server_address[1]
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                base = f"http://127.0.0.1:{port}"
                releases = {
                    "eb-stack": {
                        "tag_name": "v0.11.1",
                        "assets": [
                            {"name": "eb_stack-aarch64-apple-darwin.tar.xz.sha256", "browser_download_url": f"{base}/eb_stack-aarch64-apple-darwin.tar.xz.sha256"},
                            {"name": eb_stack_tar.name, "browser_download_url": f"{base}/{eb_stack_tar.name}"},
                            {"name": f"{eb_stack_tar.name}.sha256", "browser_download_url": f"{base}/{eb_stack_tar.name}.sha256"},
                        ],
                    },
                    "eb-pipeline": {
                        "tag_name": "v0.7.1",
                        "assets": [
                            {"name": eb_pipe_tar.name, "browser_download_url": f"{base}/{eb_pipe_tar.name}"},
                            {"name": f"{eb_pipe_tar.name}.sha256", "browser_download_url": f"{base}/{eb_pipe_tar.name}.sha256"},
                        ],
                    },
                    "eb-local": {
                        "tag_name": "v3.10.0",
                        "assets": [
                            {"name": eb_local_bin.name, "browser_download_url": f"{base}/{eb_local_bin.name}"},
                            {"name": "SHA256SUMS", "browser_download_url": f"{base}/SHA256SUMS"},
                        ],
                    },
                    "rfc9162": {"tag_name": "v0.12.0", "assets": []},
                }
                for tool, doc in releases.items():
                    (srv_dir / f"{tool}.json").write_text(json.dumps(doc))

                # Stub curl to map GitHub API URLs to local HTTP test server while allowing http:// downloads.
                fake_bin = root / "fake-bin"
                fake_bin.mkdir()
                real_curl = subprocess.check_output(["which", "curl"], text=True).strip()
                curl_stub = fake_bin / "curl"
                curl_stub.write_text(
                    f"""#!/usr/bin/env bash
set -euo pipefail
args=()
skip_next=0
for a in "$@"; do
  if (( skip_next )); then
    skip_next=0
    continue
  fi
  case "$a" in
    --proto|--tlsv1.2)
      [[ "$a" == --proto ]] && skip_next=1
      continue
      ;;
    https://api.github.com/repos/stackhands/*/releases/latest)
      tool="${{a#https://api.github.com/repos/stackhands/}}"
      tool="${{tool%/releases/latest}}"
      args+=("{base}/${{tool}}.json")
      ;;
    *)
      args+=("$a")
      ;;
  esac
done
exec "{real_curl}" "${{args[@]}}"
""",
                    encoding="utf-8",
                )
                curl_stub.chmod(0o755)

                gh_log = root / "gh.log"
                gh_stub = fake_bin / "gh"
                gh_stub.write_text(
                    f"""#!/usr/bin/env bash
printf '%s\\n' "$*" >> "{gh_log}"
exit 0
""",
                    encoding="utf-8",
                )
                gh_stub.chmod(0o755)

                env = dict(os.environ, PATH=f"{fake_bin}:{os.environ['PATH']}")
                proc = subprocess.run(
                    [
                        "bash",
                        str(SCRIPT),
                        "--prefix",
                        str(prefix),
                        "--arch",
                        "x86_64",
                        "--tools",
                        "eb-stack eb-pipeline eb-local",
                    ],
                    env=env,
                    capture_output=True,
                    text=True,
                )
                self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
                gh_calls = gh_log.read_text(encoding="utf-8")
                for repo_tool in ("eb-stack", "eb-pipeline", "eb-local"):
                    self.assertIn(f"attestation verify", gh_calls)
                    self.assertIn(f"--repo stackhands/{repo_tool}", gh_calls)
                for exe in ("eb-stack", "eb-pipeline", "eb-cvmfs", "eb-junit", "eb-local"):
                    p = prefix / exe
                    self.assertTrue(p.is_file(), f"missing installed binary {exe}")
                    self.assertTrue(os.stat(p).st_mode & stat.S_IXUSR)

                # Explicitly requesting rfc9162 with empty assets must fail clearly.
                fail = subprocess.run(
                    ["bash", str(SCRIPT), "--prefix", str(prefix), "--arch", "x86_64", "--tools", "rfc9162"],
                    env=env,
                    capture_output=True,
                    text=True,
                )
                self.assertNotEqual(fail.returncode, 0)
                self.assertIn("no Linux x86_64 release asset found", fail.stderr)
            finally:
                server.shutdown()
                server.server_close()


if __name__ == "__main__":
    unittest.main()

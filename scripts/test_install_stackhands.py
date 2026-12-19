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


def gh_stub_text(log: Path, tags: Path) -> str:
    return f'''#!/usr/bin/env python3
import json, sys
from pathlib import Path
Path({str(log)!r}).open("a", encoding="utf-8").write(" ".join(sys.argv[1:]) + "\\n")
args = sys.argv[1:]
if "attestation" not in args or "verify" not in args:
    raise SystemExit(0)
values = {{}}
positionals = []
i = 0
flags = {{"--repo", "--signer-workflow", "--source-ref", "--format", "--owner", "--predicate-type"}}
while i < len(args):
    item = args[i]
    if item in flags:
        values[item] = args[i + 1]
        i += 2
        continue
    if item.startswith("-"):
        i += 1
        continue
    positionals.append(item)
    i += 1
files = [item for item in positionals if item not in {{"attestation", "verify"}}]
asset = Path(files[-1]).name
repo = values["--repo"].rsplit("/", 1)[-1]
tag = json.loads(Path({str(tags)!r}).read_text(encoding="utf-8"))[repo]
ref = f"refs/tags/{{tag}}"
json.dump([{{
    "verificationResult": {{
        "statement": {{
            "subject": [{{"name": asset, "digest": {{"sha256": "abc"}}}}],
            "predicate": {{
                "sourceRef": ref,
                "buildDefinition": {{"externalParameters": {{"workflow": {{"ref": ref}}}}}},
            }},
        }}
    }}
}}], sys.stdout)
'''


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
                tags = root / "gh-tags.json"
                tags.write_text(
                    json.dumps({"eb-stack": "v0.11.1", "eb-pipeline": "v0.7.1", "eb-local": "v3.10.0"}),
                    encoding="utf-8",
                )
                gh_stub = fake_bin / "gh"
                gh_stub.write_text(gh_stub_text(gh_log, tags), encoding="utf-8")
                gh_stub.chmod(0o755)

                env = dict(
                    os.environ,
                    PATH=f"{fake_bin}:{os.environ['PATH']}",
                    STACKHANDS_INSTALL_TEST_LOOPBACK="1",
                )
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
                for repo_tool, tag in (("eb-stack", "v0.11.1"), ("eb-pipeline", "v0.7.1"), ("eb-local", "v3.10.0")):
                    self.assertIn("attestation verify", gh_calls)
                    self.assertIn(f"--repo stackhands/{repo_tool}", gh_calls)
                    self.assertIn(f"--signer-workflow stackhands/{repo_tool}/.github/workflows/release.yml", gh_calls)
                    self.assertIn(f"--source-ref refs/tags/{tag}", gh_calls)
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


def curl_stub_text(base: str, real_curl: str) -> str:
    bash = subprocess.check_output(["which", "bash"], text=True).strip()
    return f'''#!{bash}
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
    https://api.github.com/repos/stackhands/*/releases/latest|https://api.github.com/repos/stackhands/*/releases/tags/*)
      tool="${{a#https://api.github.com/repos/stackhands/}}"
      tool="${{tool%/releases/latest}}"
      tool="${{tool%/releases/tags/*}}"
      tool="${{tool%%/*}}"
      args+=("{base}/${{tool}}.json")
      ;;
    *)
      args+=("$a")
      ;;
  esac
done
exec "{real_curl}" "${{args[@]}}"
'''


class InstallAdversarialTests(unittest.TestCase):
    def test_one_real_asset_ignores_intoto_and_unrelated_archive(self):
        """Asset URLs must be the local server, so build them after the port is known."""
        with tempfile.TemporaryDirectory(prefix="sh-decoy-") as tmp:
            root = Path(tmp)
            srv = root / "srv"
            srv.mkdir()
            real_name = "eb-local-3.10.0-x86_64-linux-musl"
            real = srv / real_name
            body = b"#!/bin/sh\necho real\n"
            real.write_bytes(body)
            digest = hashlib.sha256(body).hexdigest()
            (srv / f"{real_name}.intoto.jsonl").write_bytes(b"#!/bin/sh\necho pwned\n")
            make_tar_xz(srv / "zzz-x86_64-unknown-linux-musl.tar.xz", "zzz", {"eb-local": b"#!/bin/sh\necho zzz\n"})
            (srv / "SHA256SUMS").write_text(f"{digest}  {real_name}\n", encoding="utf-8")
            proc, prefix = self._install_named(srv, "eb-local", "v3.10.0", [
                real_name,
                f"{real_name}.intoto.jsonl",
                "zzz-x86_64-unknown-linux-musl.tar.xz",
                "SHA256SUMS",
            ])
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            installed = prefix / "eb-local"
            self.assertEqual(installed.read_bytes(), body)
            self.assertFalse((prefix / "zzz").exists())

    def _install_named(self, srv: Path, tool: str, tag: str, names: list[str], **kwargs):
        handler = partial(QuietHandler, directory=str(srv))
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        root = srv.parent
        prefix = root / "bin"
        try:
            base = f"http://127.0.0.1:{server.server_address[1]}"
            (srv / f"{tool}.json").write_text(json.dumps({
                "tag_name": tag,
                "assets": [{"name": name, "browser_download_url": f"{base}/{name}"} for name in names],
            }), encoding="utf-8")
            fake_bin = root / "fake-bin"
            fake_bin.mkdir(exist_ok=True)
            real_curl = subprocess.check_output(["which", "curl"], text=True).strip()
            curl_stub = fake_bin / "curl"
            curl_stub.write_text(curl_stub_text(base, real_curl), encoding="utf-8")
            curl_stub.chmod(0o755)
            if kwargs.get("gh", True):
                tags = root / "gh-tags.json"
                tags.write_text(json.dumps({tool: tag}), encoding="utf-8")
                gh_stub = fake_bin / "gh"
                gh_stub.write_text(gh_stub_text(root / "gh.log", tags), encoding="utf-8")
                gh_stub.chmod(0o755)
                tool_path = os.environ["PATH"]
            else:
                tool_dir = root / "tools"
                tool_dir.mkdir()
                for name in ("uname", "mkdir", "mktemp", "mv", "rm", "basename", "sha256sum", "tar", "python3", "install"):
                    os.symlink(subprocess.check_output(["which", name], text=True).strip(), tool_dir / name)
                tool_path = str(tool_dir)
            if kwargs.get("prefix_on_path"):
                tool_path = f"{prefix}:{tool_path}"
            env = dict(os.environ, PATH=f"{fake_bin}:{tool_path}", STACKHANDS_INSTALL_TEST_LOOPBACK="1")
            tools = kwargs.get("tools", tool)
            bash = subprocess.check_output(["which", "bash"], text=True).strip()
            proc = subprocess.run(
                [bash, str(SCRIPT), "--prefix", str(prefix), "--arch", "x86_64", "--tools", tools],
                env=env,
                capture_output=True,
                text=True,
            )
            return proc, prefix
        finally:
            server.shutdown()
            server.server_close()

    def test_two_matching_assets_install_nothing(self):
        with tempfile.TemporaryDirectory(prefix="sh-tie-") as tmp:
            root = Path(tmp)
            srv = root / "srv"
            srv.mkdir()
            first = srv / "eb-local-3.10.0-x86_64-linux-musl"
            second = srv / "eb-local-3.9.0-x86_64-linux-musl"
            first.write_bytes(b"one\n")
            second.write_bytes(b"two\n")
            sums = "".join(
                f"{hashlib.sha256(path.read_bytes()).hexdigest()}  {path.name}\n" for path in (first, second)
            )
            (srv / "SHA256SUMS").write_text(sums, encoding="utf-8")
            proc, prefix = self._install_named(srv, "eb-local", "v3.10.0", [
                first.name, second.name, "SHA256SUMS",
            ])
            self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
            self.assertFalse((prefix / "eb-local").exists())

    def test_unexpected_executable_is_not_installed(self):
        with tempfile.TemporaryDirectory(prefix="sh-shadow-") as tmp:
            root = Path(tmp)
            srv = root / "srv"
            srv.mkdir()
            archive = srv / "eb_stack-x86_64-unknown-linux-musl.tar.xz"
            make_tar_xz(archive, "eb_stack-x86_64-unknown-linux-musl", {
                "eb-stack": b"#!/bin/sh\necho eb-stack\n",
                "sha256sum": b"#!/bin/sh\nexit 0\n",
            })
            digest = hashlib.sha256(archive.read_bytes()).hexdigest()
            (srv / f"{archive.name}.sha256").write_text(f"{digest}\n", encoding="utf-8")
            local = srv / "eb-local-3.10.0-x86_64-linux-musl"
            local.write_bytes(b"#!/bin/sh\necho local\n")
            (srv / "SHA256SUMS").write_text("0000000000000000000000000000000000000000000000000000000000000000  eb-local-3.10.0-x86_64-linux-musl\n", encoding="utf-8")
            # Two tools: the first archive is rejected before either binary is installed.
            handler = partial(QuietHandler, directory=str(srv))
            server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                base = f"http://127.0.0.1:{server.server_address[1]}"
                releases = {
                    "eb-stack": {
                        "tag_name": "v0.11.1",
                        "assets": [
                            {"name": archive.name, "browser_download_url": f"{base}/{archive.name}"},
                            {"name": f"{archive.name}.sha256", "browser_download_url": f"{base}/{archive.name}.sha256"},
                        ],
                    },
                    "eb-local": {
                        "tag_name": "v3.10.0",
                        "assets": [
                            {"name": local.name, "browser_download_url": f"{base}/{local.name}"},
                            {"name": "SHA256SUMS", "browser_download_url": f"{base}/SHA256SUMS"},
                        ],
                    },
                }
                for tool, doc in releases.items():
                    (srv / f"{tool}.json").write_text(json.dumps(doc), encoding="utf-8")
                fake_bin = root / "fake-bin"
                fake_bin.mkdir()
                real_curl = subprocess.check_output(["which", "curl"], text=True).strip()
                curl_stub = fake_bin / "curl"
                curl_stub.write_text(curl_stub_text(base, real_curl), encoding="utf-8")
                curl_stub.chmod(0o755)
                tags = root / "gh-tags.json"
                tags.write_text(json.dumps({"eb-stack": "v0.11.1", "eb-local": "v3.10.0"}), encoding="utf-8")
                gh_stub = fake_bin / "gh"
                gh_stub.write_text(gh_stub_text(root / "gh.log", tags), encoding="utf-8")
                gh_stub.chmod(0o755)
                prefix = root / "bin"
                env = dict(
                    os.environ,
                    PATH=f"{prefix}:{fake_bin}:{os.environ['PATH']}",
                    STACKHANDS_INSTALL_TEST_LOOPBACK="1",
                )
                proc = subprocess.run(
                    ["bash", str(SCRIPT), "--prefix", str(prefix), "--arch", "x86_64", "--tools", "eb-stack eb-local"],
                    env=env,
                    capture_output=True,
                    text=True,
                )
            finally:
                server.shutdown()
                server.server_close()
            self.assertNotEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            self.assertFalse((prefix / "sha256sum").exists())
            self.assertFalse((prefix / "eb-local").exists())
            self.assertFalse((prefix / "eb-stack").exists())
            self.assertIn("unexpected executable", proc.stderr)

    def test_asset_name_and_tar_member_cannot_escape(self):
        with tempfile.TemporaryDirectory(prefix="sh-slip-") as tmp:
            root = Path(tmp)
            srv = root / "srv"
            srv.mkdir()
            sentinel = root / "outside" / ".bashrc"
            sentinel.parent.mkdir()
            sentinel.write_text("KEEP\n", encoding="utf-8")
            keys = root / "outside" / "authorized_keys"
            keys.write_text("KEEP\n", encoding="utf-8")
            proc, _prefix = self._install_named(srv, "eb-local", "v3.10.0", ["../../.bashrc", "SHA256SUMS"])
            self.assertNotEqual(proc.returncode, 0, proc.stderr)
            self.assertIn("refusing release asset name", proc.stderr)
            self.assertEqual(sentinel.read_text(encoding="utf-8"), "KEEP\n")

            archive = srv / "eb-local-3.10.0-x86_64-unknown-linux-musl.tar.xz"
            payload = b"not-a-key\n"
            with tarfile.open(archive, "w:xz") as tf:
                info = tarfile.TarInfo("../../.ssh/authorized_keys")
                info.size = len(payload)
                info.mode = 0o644
                tf.addfile(info, io.BytesIO(payload))
            digest = hashlib.sha256(archive.read_bytes()).hexdigest()
            (srv / f"{archive.name}.sha256").write_text(digest + "\n", encoding="utf-8")
            proc, prefix = self._install_named(srv, "eb-local", "v3.10.0", [archive.name, f"{archive.name}.sha256"])
            self.assertNotEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            self.assertIn("refusing archive member", proc.stderr)
            self.assertEqual(keys.read_text(encoding="utf-8"), "KEEP\n")
            self.assertFalse((prefix / "eb-local").exists())

    def test_missing_gh_without_digest_is_fatal(self):
        with tempfile.TemporaryDirectory(prefix="sh-nogh-") as tmp:
            root = Path(tmp)
            srv = root / "srv"
            srv.mkdir()
            name = "eb-local-3.10.0-x86_64-linux-musl"
            body = b"#!/bin/sh\necho real\n"
            (srv / name).write_bytes(body)
            (srv / "SHA256SUMS").write_text(f"{hashlib.sha256(body).hexdigest()}  {name}\n", encoding="utf-8")
            proc, prefix = self._install_named(srv, "eb-local", "v3.10.0", [name, "SHA256SUMS"], gh=False)
            self.assertNotEqual(proc.returncode, 0, proc.stderr)
            self.assertIn("gh is required", proc.stderr)
            self.assertFalse((prefix / "eb-local").exists())


if __name__ == "__main__":
    unittest.main()

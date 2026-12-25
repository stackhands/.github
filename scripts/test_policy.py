#!/usr/bin/env python3
"""The checks of tools/policy accept a sound repository and refuse a faulty one.

They run zizmor, cargo-deny and cocogitto, so these programs have to be on the PATH.
"""

import os
import subprocess
import tempfile
import unittest
from pathlib import Path

CHECKS = Path(__file__).resolve().parents[1] / "tools" / "policy"
PINNED = "actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1"
WORKFLOW = """\
on: push
{permissions}
jobs:
  build:
    runs-on: ubuntu-latest
    steps:
      - uses: {action}
"""
STATED = "permissions:\n  contents: read"
CRATE = """\
[package]
name = "demo"
version = "0.1.0"
edition = "2021"
[lib]
path = "lib.rs"
[dependencies]
{dependency}
"""


class Repository(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.git("init", "-q", "-b", "main")

    def git(self, *args):
        name = ("-c", "user.name=T", "-c", "user.email=t@example.org", "-c", "commit.gpgsign=false")
        done = subprocess.run(
            ["git", *name, *args], cwd=self.root, check=True, capture_output=True, text=True
        )
        return done.stdout.strip()

    def write(self, files):
        for name, text in files.items():
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
        self.git("add", "-A")

    def commit(self, message):
        self.git("commit", "-q", "--allow-empty", "-m", message)
        return self.git("rev-parse", "HEAD")

    def check(self, script, **env):
        done = subprocess.run(
            ["bash", str(CHECKS / script)],
            cwd=self.root,
            env={**os.environ, **env},
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )
        return done.returncode, done.stdout


class Workflows(Repository):
    def audit(self, permissions=STATED, action=PINNED, **files):
        workflow = WORKFLOW.format(permissions=permissions, action=action)
        self.write({".github/workflows/ci.yml": workflow, **files})
        return self.check("workflows.sh")

    def test_a_pinned_action_and_stated_permissions_pass(self):
        code, output = self.audit()
        self.assertEqual(code, 0, output)

    def test_a_tag_is_no_pin(self):
        code, output = self.audit(action="actions/checkout@v7")
        self.assertNotEqual(code, 0)
        self.assertIn("unpinned-uses", output)

    def test_permissions_have_to_be_stated(self):
        code, output = self.audit(permissions="")
        self.assertNotEqual(code, 0)
        self.assertIn("excessive-permissions", output)

    def test_rules_of_the_repository_bring_all_audits(self):
        code, output = self.audit(**{".github/zizmor.yml": "rules: {}\n"})
        self.assertNotEqual(code, 0)
        self.assertIn("artipacked", output)

    def test_a_repository_without_workflows_passes(self):
        code, output = self.check("workflows.sh")
        self.assertEqual(code, 0, output)


class Lockfiles(Repository):
    def crate(self, folder, dependency):
        self.write(
            {f"{folder}/Cargo.toml": CRATE.format(dependency=dependency), f"{folder}/lib.rs": ""}
        )
        manifest = str(self.root / folder / "Cargo.toml")
        subprocess.run(
            ["cargo", "generate-lockfile", "-q", "--manifest-path", manifest], check=True
        )
        self.git("add", "-A")

    def test_each_lock_file_follows_the_nearest_policy(self):
        self.write({"deny.toml": "[advisories]\n"})
        self.crate(".", "")
        self.crate("tool", 'time = "=0.1.43"')
        code, output = self.check("lockfiles.sh")
        self.assertNotEqual(code, 0)
        self.assertIn("RUSTSEC-2020-0071", output)

        self.write({"tool/deny.toml": '[advisories]\nignore = ["RUSTSEC-2020-0071"]\n'})
        code, output = self.check("lockfiles.sh", DENY_CHECKS="advisories")
        self.assertEqual(code, 0, output)

    def test_a_lock_file_without_a_policy_is_refused(self):
        self.crate("tool", "")
        code, output = self.check("lockfiles.sh")
        self.assertNotEqual(code, 0)
        self.assertIn("There is no deny.toml beside or above this file", output)

    def test_lock_files_of_test_data_are_left_out(self):
        self.crate("tests/fixtures/old", 'time = "=0.1.43"')
        code, output = self.check("lockfiles.sh")
        self.assertEqual((code, output), (0, ""))


class Commits(Repository):
    def setUp(self):
        super().setUp()
        self.commit("feat: begin")
        self.bad = self.commit("Fix it")

    def test_only_new_commits_count(self):
        self.commit("fix: do it well")
        code, output = self.check("commits.sh", BASE=self.bad)
        self.assertEqual(code, 0, output)
        code, output = self.check("commits.sh", BASE=f"{self.bad}~1")
        self.assertNotEqual(code, 0)
        self.assertIn("Fix it", output)

    def test_an_unknown_base_leaves_the_last_commit(self):
        for base in ("", "0" * 40, "f" * 40):
            code, output = self.check("commits.sh", BASE=base)
            self.assertNotEqual(code, 0, output)
        self.commit("docs: explain")
        for base in ("", "0" * 40, "f" * 40):
            code, output = self.check("commits.sh", BASE=base)
            self.assertEqual(code, 0, output)

    def test_what_git_revert_writes_passes(self):
        self.commit('Revert "fix: do it well"')
        code, output = self.check("commits.sh", BASE=self.bad)
        self.assertEqual(code, 0, output)
        self.commit("Undo it")
        code, output = self.check("commits.sh", BASE=self.bad)
        self.assertNotEqual(code, 0)
        self.assertIn("Undo it", output)

    def test_no_new_commit_passes(self):
        code, output = self.check("commits.sh", BASE=self.bad)
        self.assertEqual(code, 0, output)


class SharedScripts(Repository):
    def test_a_repository_without_marked_scripts_passes(self):
        self.write({"scripts/other.py": "#!/usr/bin/env python3\nprint('ok')\n"})
        code, output = self.check("shared_scripts.sh")
        self.assertEqual((code, output), (0, ""))

    def test_a_matching_copy_passes_and_drift_is_refused(self):
        canonical = (CHECKS.parent / "native" / "meson_cargo_build.py").read_text(encoding="utf-8")
        self.write({"scripts/meson_cargo_build.py": canonical})
        code, output = self.check("shared_scripts.sh")
        self.assertEqual(code, 0, output)

        self.write({"scripts/meson_cargo_build.py": canonical + "\n# local drift\n"})
        code, output = self.check("shared_scripts.sh")
        self.assertNotEqual(code, 0)
        self.assertIn("differs from stackhands/.github/tools/native/meson_cargo_build.py", output)

    def test_unknown_and_traversal_references_are_refused(self):
        self.write(
            {
                "scripts/missing.py": "#!/usr/bin/env python3\n"
                "# Source of truth: stackhands/.github/tools/native/no_such_script.py\n"
            }
        )
        code, output = self.check("shared_scripts.sh")
        self.assertNotEqual(code, 0)
        self.assertIn("Unknown shared script", output)

        self.write(
            {
                "scripts/missing.py": "#!/usr/bin/env python3\n"
                "# Source of truth: stackhands/.github/tools/../README.md\n"
            }
        )
        code, output = self.check("shared_scripts.sh")
        self.assertNotEqual(code, 0)
        self.assertIn("Invalid shared script reference", output)


if __name__ == "__main__":
    unittest.main()

#!/usr/bin/env python3
"""Unit tests for tools/native/meson_cargo_build.py."""

import ctypes
import importlib.util
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

MODULE_PATH = (
    Path(__file__).resolve().parents[1] / "tools" / "native" / "meson_cargo_build.py"
)
SPEC = importlib.util.spec_from_file_location("meson_cargo_build", MODULE_PATH)
assert SPEC is not None and SPEC.loader is not None
MOD = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MOD)


class Helpers(unittest.TestCase):
    def test_split_features_preserves_order_and_deduplicates(self):
        self.assertEqual(
            MOD.split_features("capi, zstd", "zstd chemfiles capi"),
            ["capi", "zstd", "chemfiles"],
        )

    def test_artifact_dir_handles_plain_triple_and_custom_json_target(self):
        base = Path("/tmp/target")
        self.assertEqual(MOD.artifact_dir(base, "release", ""), base / "release")
        self.assertEqual(
            MOD.artifact_dir(base, "debug", "aarch64-unknown-linux-gnu"),
            base / "aarch64-unknown-linux-gnu" / "debug",
        )
        self.assertEqual(
            MOD.artifact_dir(base, "release", "targets/custom-abi.json"),
            base / "custom-abi" / "release",
        )

    def test_compiler_without_cache_and_cargo_cc_env(self):
        self.assertEqual(
            MOD.compiler_without_cache(["ccache", "sccache", "gcc", "-m32"]),
            ["gcc", "-m32"],
        )
        with tempfile.TemporaryDirectory() as td:
            wrapper = Path(td) / "cc-wrap"
            self.assertEqual(
                MOD.cargo_cc_env(["ccache", "cc"], "x86_64-unknown-linux-gnu", "x86_64-unknown-linux-gnu", wrapper),
                {},
            )
            env = MOD.cargo_cc_env(
                ["gcc", "-m32"],
                "i686-unknown-linux-gnu",
                "x86_64-unknown-linux-gnu",
                wrapper,
            )
            self.assertEqual(env["CC_i686-unknown-linux-gnu"], str(wrapper))
            self.assertEqual(env["CARGO_TARGET_I686_UNKNOWN_LINUX_GNU_LINKER"], str(wrapper))
            self.assertTrue(wrapper.is_file())
            self.assertTrue(wrapper.stat().st_mode & stat.S_IXUSR)

            msvc = MOD.cargo_cc_env(
                ["cl.exe", "/nologo"],
                "x86_64-pc-windows-msvc",
                "x86_64-pc-windows-msvc",
                wrapper,
            )
            self.assertEqual(msvc, {"CC": "cl.exe"})

    def test_link_args_and_cxx_runtime(self):
        args = [
            "-Clink-arg=-Wl,-soname,libdemo.so",
            "-Clink-arg=-Wl,-install_name,@rpath/libdemo.dylib",
            "-Clink-arg=-L/opt/lib",
        ]
        self.assertEqual(MOD.link_args_for_static(args), ["-Clink-arg=-L/opt/lib"])
        self.assertEqual(
            MOD.shared_link_args("libdemo.so"),
            ["-Clink-arg=-Wl,-soname,libdemo.so"],
        )
        self.assertEqual(
            MOD.shared_link_args("libdemo.dylib", "macho", "@loader_path/libdemo.dylib"),
            ["-Clink-arg=-Wl,-install_name,@loader_path/libdemo.dylib"],
        )
        self.assertEqual(
            MOD.cxx_link_args(["capi", "chemfiles-static"], ["zstd", "chemfiles"], "armv7-linux-androideabi", "linux"),
            ["-Clink-arg=-lc++"],
        )
        self.assertEqual(
            MOD.cxx_link_args(["zstd"], ["zstd"], "", "linux"),
            ["-Clink-arg=-lstdc++"],
        )
        self.assertEqual(
            MOD.cxx_link_args(["capi"], ["zstd"], "", "linux"),
            [],
        )
        self.assertIsNone(
            MOD.host_libstdcxx_library_path("aarch64-linux-android", "/usr/lib/gcc", "")
        )
        self.assertEqual(
            MOD.host_libstdcxx_library_path("", "/usr/lib/gcc", "/opt/lib"),
            "/usr/lib/gcc:/opt/lib",
        )

    def test_reproducible_env_and_archive_header_normalization(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "src"
            target = root / "build" / "target"
            cargo_home = Path(td) / "cargo"
            env = MOD.reproducible_env(
                {"RUSTFLAGS": "-Ctarget-cpu=native", "CARGO_HOME": str(cargo_home)},
                root,
                target,
            )
            self.assertEqual(env["CARGO_INCREMENTAL"], "0")
            self.assertNotIn("RUSTFLAGS", env)
            flags = env["CARGO_ENCODED_RUSTFLAGS"].split("\x1f")
            self.assertEqual(flags[0], "-Ctarget-cpu=native")
            self.assertIn("-Ccodegen-units=1", flags)
            src_idx = flags.index(f"{root.resolve()}=/source")
            bld_idx = flags.index(f"{target.resolve()}=/build")
            self.assertLess(src_idx, bld_idx)

            payload = b"hello"
            header = (
                b"member.o".ljust(16)
                + b"1700000000".ljust(12)
                + b"1000".ljust(6)
                + b"1000".ljust(6)
                + b"100644".ljust(8)
                + str(len(payload)).encode().ljust(10)
                + b"`\n"
            )
            archive = Path(td) / "libdemo.a"
            archive.write_bytes(b"!<arch>\n" + header + payload + b"\n")
            self.assertTrue(MOD.normalize_archive(archive))
            rewritten = archive.read_bytes()
            self.assertEqual(rewritten[8 + 16 : 8 + 48], b"0".ljust(12) + b"0".ljust(6) + b"0".ljust(6) + b"644".ljust(8))

            non_ar = Path(td) / "not.a"
            non_ar.write_bytes(b"not-an-archive")
            self.assertFalse(MOD.normalize_archive(non_ar))

            opt_off = {"RUSTFLAGS": "-Copt-level=1", "DEMO_REPRO": "0"}
            self.assertEqual(
                MOD.reproducible_env(opt_off, root, target, env_var="DEMO_REPRO"),
                opt_off,
            )
            opt_on = MOD.reproducible_env(
                {"RUSTFLAGS": "-Copt-level=1", "DEMO_REPRO": "1", "CARGO_HOME": str(cargo_home)},
                root,
                target,
                env_var="DEMO_REPRO",
            )
            self.assertEqual(opt_on["CARGO_INCREMENTAL"], "0")
            self.assertIn("-Ccodegen-units=1", opt_on["CARGO_ENCODED_RUSTFLAGS"].split("\x1f"))

    def test_should_use_locked_tracked_or_sdist(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "Cargo.toml").write_text("[package]\nname='x'\nversion='0.1.0'\n", encoding="utf-8")
            (root / "Cargo.lock").write_text("# lock\n", encoding="utf-8")
            # Outside git (sdist/tarball): locked
            self.assertTrue(MOD.should_use_locked(root, "tracked-or-sdist", {}))
            self.assertFalse(
                MOD.should_use_locked(root, "tracked-or-sdist", {"DEMO_LOCKED": "0"}, "DEMO_LOCKED")
            )
            # Inside git with untracked Cargo.lock: unlocked
            subprocess.run(["git", "init", "-q"], cwd=root, check=True)
            self.assertFalse(MOD.should_use_locked(root, "tracked-or-sdist", {}))
            # Track Cargo.lock: locked
            subprocess.run(["git", "add", "Cargo.lock"], cwd=root, check=True)
            self.assertTrue(MOD.should_use_locked(root, "tracked-or-sdist", {}))


class FakeCargoEndToEnd(unittest.TestCase):
    def test_shared_library_rebuild_preserves_only_identical_outputs(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            built = root / "build"
            built.mkdir()
            source = built / "libdemo.so"
            output = root / "install" / source.name
            source.write_bytes(b"first")
            MOD.copy_artifact(built, source.name, output, ())
            os.utime(output, (1000, 1000))
            before = output.stat()
            MOD.copy_artifact(built, source.name, output, ())
            self.assertEqual(output.stat().st_mtime_ns, before.st_mtime_ns)
            self.assertEqual(output.stat().st_ino, before.st_ino)

            # A timestamp and a size alone cannot establish equal contents.
            source.write_bytes(b"other")
            os.utime(source, (1000, 1000))
            MOD.copy_artifact(built, source.name, output, ())
            self.assertEqual(output.read_bytes(), b"other")
            self.assertGreater(output.stat().st_mtime_ns, before.st_mtime_ns)

    def test_interrupted_copy_does_not_destroy_a_linked_library(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            source = root / "libdemo.so"
            output = root / "install" / source.name
            source.write_bytes(b"first")
            MOD.copy_artifact(root, source.name, output, ())

            def fail_copy(_, target):
                Path(target).write_bytes(b"incomplete")
                raise OSError("interrupted")

            with patch.object(shutil, "copy2", side_effect=fail_copy):
                source.write_bytes(b"rebuild")
                with self.assertRaisesRegex(OSError, "interrupted"):
                    MOD.copy_artifact(root, source.name, output, ())
            self.assertEqual(output.read_bytes(), b"first")
            self.assertEqual(list(output.parent.iterdir()), [output])

    def test_localized_archive_survives_a_nondeterministic_archiver(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            target = root / "target"
            built = target / "release"
            built.mkdir(parents=True)
            (root / "Cargo.toml").write_text("[package]\nname='demo'\nversion='0.1.0'\n")
            obj = root / "example.o"
            subprocess.run(
                ["cc", "-x", "c", "-c", "-", "-o", str(obj)],
                input=b"int demo_value(void){return 7;} int private_value(void){return 2;}",
                check=True,
            )
            subprocess.check_call(["ar", "crs", str(built / "libdemo.a"), str(obj)])
            # Model an archiver without the D modifier that stamps the symbol table.
            wrapper = root / "ar"
            wrapper.write_text(
                f"""#!{sys.executable}
import subprocess, sys
from pathlib import Path
if "D" in sys.argv[1]:
    sys.exit(1)
subprocess.check_call([{shutil.which("ar")!r}, *sys.argv[1:]])
with Path(sys.argv[2]).open("r+b") as out:
    out.seek(24)
    out.write(b"123456789   ")
""",
                encoding="utf-8",
            )
            wrapper.chmod(0o755)
            result = root / "out" / "libdemo.a"
            args = [
                "--cargo", "true", "--src-root", td, "--target-dir", str(target),
                "--profile", "release", "--static-name", "libdemo.a",
                "--out-static", str(result), "--localize-prefix", "demo_",
                "--nm", "nm", "--objcopy", "objcopy",
            ]
            with patch.dict(os.environ, {
                "AR": str(wrapper),
                "PATH": td + os.pathsep + os.environ["PATH"],
                "CARGO_BUILD_TARGET": "",
            }):
                self.assertEqual(MOD.main(args), 0)
                original = result.read_bytes()
                self.assertEqual(original, MOD._normalize_ar_bytes(original))
                symbols = subprocess.check_output(["nm", "-g", "--defined-only", result])
                self.assertIn(b"demo_value", symbols)
                self.assertNotIn(b"private_value", symbols)
                os.utime(result, (1000, 1000))
                self.assertEqual(MOD.main(args), 0)
                self.assertEqual(result.read_bytes(), original)
                self.assertEqual(result.stat().st_mtime_ns, 1_000_000_000_000)
                with self.assertRaises(FileNotFoundError):
                    MOD.main([*args[:-1], str(root / "absent-objcopy")])
                self.assertEqual(result.read_bytes(), original)

    @unittest.skipUnless(sys.platform == "linux", "ELF section groups")
    def test_localized_archive_links_beside_another_with_the_same_group(self):
        # Both objects hold the hidden DW.ref.__gxx_personality_v0 in a COMDAT
        # group, as Rust archives hold DW.ref.rust_eh_personality.
        source = (
            'extern "C" int {0}_throws(int); extern "C" int {0}_value(int x)'
            "{{ try {{ return {0}_throws(x); }} catch (...) {{ return 7; }} }}"
            'extern "C" int {0}_throws(int x) {{ throw x; }}'
        )
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            for name in ("demo", "other"):
                subprocess.run(
                    ["c++", "-x", "c++", "-fPIC", "-c", "-", "-o", root / f"{name}.o"],
                    input=source.format(name).encode(),
                    check=True,
                )
            archive = root / "libdemo.a"
            subprocess.check_call(["ar", "crs", archive, root / "demo.o"])
            MOD.localize_static_archive(archive, ["demo_"], "objcopy", "nm", os.environ)
            subprocess.check_call(
                ["c++", "-shared", "-o", root / "libboth.so"]
                + ["-Wl,--whole-archive", archive, "-Wl,--no-whole-archive"]
                + [root / "other.o"]
            )
            both = ctypes.CDLL(str(root / "libboth.so"))
            self.assertEqual((both.demo_value(1), both.other_value(1)), (7, 7))

    def test_separate_crate_types_and_alias_copy(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "src"
            root.mkdir()
            (root / "Cargo.toml").write_text("[package]\nname='demo'\nversion='0.1.0'\n", encoding="utf-8")
            (root / "Cargo.lock").write_text("# lock\n", encoding="utf-8")
            log_file = Path(td) / "calls.jsonl"
            fake_cargo = Path(td) / "fake_cargo.py"
            fake_cargo.write_text(
                f"""#!{sys.executable}
import json, os, sys
from pathlib import Path
args = sys.argv[1:]
with open({str(log_file)!r}, "a", encoding="utf-8") as fh:
    fh.write(json.dumps({{"args": args, "lto": os.environ.get("CARGO_PROFILE_RELEASE_LTO")}}) + "\\n")
td = Path(args[args.index("--target-dir") + 1])
out = td / "release"
out.mkdir(parents=True, exist_ok=True)
if "cdylib" in args:
    (out / "libdemo.so").write_bytes(b"shared")
if "staticlib" in args:
    (out / "deps").mkdir(exist_ok=True)
    (out / "deps" / "libdemo.a").write_bytes(b"static")
""",
                encoding="utf-8",
            )
            fake_cargo.chmod(0o755)

            out_shared = Path(td) / "out" / "libdemo.so"
            out_static = Path(td) / "out" / "libdemo.a"
            rc = MOD.main(
                [
                    "--cargo",
                    str(fake_cargo),
                    "--src-root",
                    str(root),
                    "--package",
                    "demo-capi",
                    "--target-dir",
                    str(Path(td) / "target"),
                    "--profile",
                    "release",
                    "--shared-name",
                    "libdemo.so",
                    "--out-shared",
                    str(out_shared),
                    "--static-name",
                    "libdemo.a",
                    "--out-static",
                    str(out_static),
                    "--separate-crate-types",
                    "--cdylib-features",
                    "capi,mimalloc",
                    "--staticlib-features",
                    "capi,sysalloc",
                    "--staticlib-no-lto",
                    "--toolchain-hash-vars",
                    "CC,CXX",
                ]
            )
            self.assertEqual(rc, 0)
            self.assertEqual(out_shared.read_bytes(), b"shared")
            self.assertEqual(out_static.read_bytes(), b"static")
            calls = [json.loads(line) for line in log_file.read_text(encoding="utf-8").splitlines()]
            self.assertEqual(len(calls), 2)
            self.assertIn("--locked", calls[0]["args"])
            self.assertIn("capi,mimalloc", calls[0]["args"])
            self.assertIsNone(calls[0]["lto"])
            self.assertIn("capi,sysalloc", calls[1]["args"])
            self.assertEqual(calls[1]["lto"], "off")


if __name__ == "__main__":
    unittest.main()

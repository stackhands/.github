<p align="center"><img src="https://raw.githubusercontent.com/stackhands/.github/main/logo.svg" width="96" alt="stackhands logo: three stacked layers"></p>

# stackhands

Focused Linux tools that close the operational gaps left between [EasyBuild](https://easybuild.io), [EESSI](https://www.eessi.io) (the European Environment for Scientific Software Installations) and [Slurm](https://slurm.schedmd.com/).

Stock EasyBuild builds single easyconfigs well. Stock EESSI distributes prebuilt stacks over CernVM-FS cleanly. Stock Slurm schedules jobs reliably. Each stops at its own boundary, leaving sites and researchers to write brittle shell wrappers for multi-ecosystem recipe solving, heterogeneous CPU/GPU dispatch, live shared-filesystem rebuilds, failure log preservation, pipeline orchestration and build provenance.

Every `stackhands` tool is independent, communicates over standard CLI/JSON contracts, and can be adopted alone without buying into the rest. For the end-to-end walkthrough and hands-on lessons, start at **[supersurf.rgoswami.me](https://supersurf.rgoswami.me/)**; for how EasyBuild itself works under the hood, see **[hpceb.rgoswami.me](https://hpceb.rgoswami.me/)**.

## What stock EasyBuild, EESSI and Slurm leave to the site

| Operational problem | Stock EasyBuild / EESSI / Slurm | `stackhands` component | Concrete gain |
|---|---|---|---|
| Porting packages from conda-forge, Spack, PyPI, CRAN or Cargo | Write `.eb` files by hand; `eb --robot` resolves only existing easyconfigs | **[eb-stack](https://eb-stack.rgoswami.me/)** | One canonical plan, CycloneDX SBOM, Resolvo SAT lock, emitted `.eb` variants and claim-ladder build campaigns (`resolves` -> `builds` -> `binary-verified`) |
| Building user code, extra packages, or shareable closures on top of EESSI | `module load EESSI-extend && eb` leaves scratch placement, RPATH linking, per-arch listing, uninstalls, and prefix relocation to each user | **[eb-local](https://stackhands.github.io/eb-local/)** | Enforces node-local scratch before creating files, wraps `gcc`/`mpicc` with RPATH (`eb-local dev`), lists/uninstalls per CPU target, and packs/promotes/verifies/imports signed relocatable closures (`eb-local closure`) with optional RFC 9162 ledger proofs |
| Reproducible multi-step user prefixes across machines | Ad-hoc shell scripts and unversioned `EESSI_USER_INSTALL` prefixes | **[easybuild-workflow-template](https://stackhands.github.io/easybuild-workflow-template/)** | Content-addressed Snakemake prefixes keyed on recipe, sources and `EESSI_SOFTWARE_SUBDIR`, with fresh-shell smoke checks |
| Running `srun` or `sbatch --export=ALL` across mixed CPU/GPU nodes | Lmod keeps the login node's `EESSI_SOFTWARE_SUBDIR` (`zen2` binaries run on `zen4` or fail on GPU nodes) | **[eessi-arch-guard](https://stackhands.github.io/eessi-arch-guard/)** | Pre-submit `--check-submit` + Slurm `TaskProlog` that reloads EESSI on target mismatch; static Zig binary runs in `3.5 ms` cold / `0.17 ms` warm (`46 ms` in Python) |
| Rebuilding a live module on NFS, Lustre or GPFS | `eb --rebuild` / `--force` empties `software/<name>/<version>` before sanity checks pass; `eb --bwrap` leaves swapping to the caller | **[eb-staged-rebuild](https://stackhands.github.io/eb-staged-rebuild/)** | Builds in a versioned generation directory, swaps live directory with `renameat2(RENAME_EXCHANGE)`, keeps old tree for running jobs, supports rollback and ledger logging |
| Debugging failed builds and pruning pipeline log trees | `eb --tmp-logdir` drops Meson `testlog.txt` and child stderr when node-local scratch vanishes; EasyBuild 5.3+ wraps `--last-log` at 80 cols | **[eb-keep-logs](https://stackhands.github.io/eb-keep-logs/)** | Preserves `meson-logs/testlog.txt`, `run-shell-cmd-output/{out,err}.txt`, and `0600` `.licensed-logs` entries; rotates logs safely and aggregates Lmod `usage --active` |
| Driving multi-target site builds from CI | Site-specific Jenkins/bash glue, or `eessi-bot-software-layer` (PR-driven CVMFS workflow only) | **[eb-pipeline](https://stackhands.github.io/eb-pipeline/)** | One site-neutral TOML file driving `eb-stack` sharding + inode/OOM admission, `eb-staged-rebuild`, `eb-keep-logs`, JUnit, Prometheus, CycloneDX SBOMs and RFC 9162 attestation |
| Tamper-evident record of what was built and published | Unsigned flat log files or mutable git branches | **[rfc9162](https://stackhands.github.io/rfc9162/)** | C2SP tlog-tiles Merkle log with Ed25519 signed checkpoints, offline inclusion/consistency proofs, and `rfc9162-sidecar` (no external daemon needed) |
| Shared Linux filesystem and process safety for HPC wrappers | Shell scripts and Python wrappers paying interpreter startup cost and TOCTOU path races | **[zig-common](https://stackhands.github.io/zig-common/)** | Descriptor-checked `openat`/`fstat` (`O_NOFOLLOW`), POSIX/NFSv4/GPFS ACL-preserving atomic writes, process-group deadlines and Python-identical JSON/text formatting |

## Architecture at a glance

```text
  RESEARCHER PATH                                SITE OPERATOR PATH
  ───────────────                                ──────────────────
  conda/Spack/PyPI/CRAN/Cargo                    build list + site.toml
             │                                              │
             ▼                                              ▼
      [ eb-stack ] ───────────────────────────────►  [ eb-pipeline ]
      plan · SBOM · Resolvo lock · .eb               shard · OOM/inode admit
             │                                              │
             ▼                                     ┌────────┴────────┐
      [ eb-local ]                                 ▼                 ▼
      RPATH dev · node-local scratch       [ eb-staged-rebuild ] [ eb-keep-logs ]
             │                             renameat2 live swap   meson/stderr/0600
             ▼                                     │                 │
  [ easybuild-workflow-template ]                  └────────┬────────┘
  content-addressed Snakemake prefix                        ▼
             │                                        [ rfc9162 ]
             ▼                                  tiled Merkle provenance log
  [ eessi-arch-guard ] ◄────────────────────────────────────┘
  --check-submit · 3.5 ms Slurm TaskProlog · ModuleUsageTracking ──► eb-stack stack gap
```

## Components

| | Tool | Job | Language | Docs |
|---|---|---|---|---|
| <img src="https://raw.githubusercontent.com/stackhands/eb-stack/main/docs/source/_static/mark.svg" width="40" alt=""> | [eb-stack](https://github.com/stackhands/eb-stack) | Turn conda-forge, Spack, PyPI, CRAN and Cargo recipes into easyconfigs; solve, shard and plan an EasyBuild build list | Rust | [docs](https://eb-stack.rgoswami.me/) |
| <img src="https://raw.githubusercontent.com/stackhands/eb-staged-rebuild/main/branding/logo/mark.svg" width="40" alt=""> | [eb-staged-rebuild](https://github.com/stackhands/eb-staged-rebuild) | Rebuild an installation beside the live one and swap it in, for a stack outside CernVM-FS that jobs read during the rebuild | Zig and Python | [docs](https://stackhands.github.io/eb-staged-rebuild/) |
| <img src="https://raw.githubusercontent.com/stackhands/eessi-arch-guard/main/branding/logo/mark.svg" width="40" alt=""> | [eessi-arch-guard](https://github.com/stackhands/eessi-arch-guard) | Reload EESSI in a Slurm task that inherited a stack loaded for another CPU or GPU, as srun from a login shell does | Zig and Python | [docs](https://stackhands.github.io/eessi-arch-guard/) |
| <img src="https://raw.githubusercontent.com/stackhands/eb-local/main/branding/logo/mark.svg" width="40" alt=""> | [eb-local](https://github.com/stackhands/eb-local) | Build on EESSI-extend inside a Slurm job's node-local disk, compile with RPATH, list/uninstall per CPU target, and export/promote/import signed relocatable module closures | Zig | [docs](https://stackhands.github.io/eb-local/) |
| <img src="https://raw.githubusercontent.com/stackhands/eb-keep-logs/main/branding/logo/mark.svg" width="40" alt=""> | [eb-keep-logs](https://github.com/stackhands/eb-keep-logs) | Keep a failed EasyBuild command's own output, which --tmp-logdir does not; rotate a pipeline's log tree | Zig | [docs](https://stackhands.github.io/eb-keep-logs/) |
| <img src="https://raw.githubusercontent.com/stackhands/eb-pipeline/main/branding/logo/mark.svg" width="40" alt=""> | [eb-pipeline](https://github.com/stackhands/eb-pipeline) | Drive a site's EasyBuild builds and signed closure publication from one site file, through eb-stack, eb-local, eb-staged-rebuild and eb-keep-logs | Rust | [docs](https://stackhands.github.io/eb-pipeline/) |
| <img src="https://raw.githubusercontent.com/stackhands/rfc9162/main/branding/logo/mark.svg" width="40" alt=""> | [rfc9162](https://github.com/stackhands/rfc9162) | Append-only Merkle logs hashed as RFC 9162, with tiled storage and signed checkpoints | Rust | [docs](https://stackhands.github.io/rfc9162/) |
| <img src="https://raw.githubusercontent.com/stackhands/zig-common/main/branding/logo/mark.svg" width="40" alt=""> | [zig-common](https://github.com/stackhands/zig-common) | The shared Zig library under the Zig tools: system calls, checked files, ELF/relocation/swap primitives, and child processes | Zig | [docs](https://stackhands.github.io/zig-common/) |
| <img src="https://raw.githubusercontent.com/stackhands/easybuild-workflow-template/main/branding/logo/mark.svg" width="40" alt=""> | [easybuild-workflow-template](https://github.com/stackhands/easybuild-workflow-template) | Content-addressed Snakemake workflow template for reproducible EasyBuild user prefixes on EESSI | Snakemake and Python | [docs](https://stackhands.github.io/easybuild-workflow-template/) |

## How the tools compose

The tools call each other through their command lines, so a site can adopt one without the rest.

- **A researcher installs and runs software.** `eb-local` builds on `EESSI-extend` in a Slurm job's node-local disk, one tree per CPU target. `eb-local env` runs `eessi-arch-guard --shell` when present, and `eb-local doctor` reports the target the guard selects. For reproducible multi-package environments, `easybuild-workflow-template` drives `eb-local` under Snakemake into content-addressed prefixes.
- **A researcher submits a heterogeneous job.** `eessi-arch-guard --check-submit --partition NAME` asks `eb-stack stack arch` whether every loaded module exists for that partition's CPU target before the job enters the queue. At runtime, the Slurm `TaskProlog` reloads any stack inherited from a different node type.
- **A site measures what researchers actually load.** The guard's Lmod site package emits `ModuleUsageTracking` records. `eb-keep-logs usage --active` aggregates those records into active software lists that `eb-stack stack gap --site` consumes when planning the next stack release.
- **A site builds, swaps, publishes and attests installations.** `eb-pipeline` reads one site TOML file and runs `eb-stack stack shard` / `stack admit` for planning and inode admission, `eb-staged-rebuild run` for zero-downtime live swaps on shared filesystems, `eb-keep-logs failed` / `rotate` for failure logs, and `eb-pipeline closure publish` / `verify` to wrap `eb-local closure` with OpenSSH `SSHSIG` signing and `eb-stack ledger prove` RFC 9162 inclusion proofs. `eb-staged-rebuild` with `--ledger-config` records publications and retirements via `eb-stack ledger append` on `rfc9162`'s tiled Merkle log.

## Documentation standard

Every `stackhands` documentation site is authored in Org-mode (`docs/orgmode/`), organized along the four Diátaxis quadrants (Tutorials, How-to guides, Explanation, Reference), and built with Sphinx and the Shibuya theme. Each repository's landing page opens with a direct comparison against stock EasyBuild, EESSI or Slurm so you can verify when the tool helps and when stock tooling is enough.

The shared logos, CSS, ecosystem table, navbar links, Zig CycloneDX SBOM helper (`tools/sbom.py`), and verified release installer (`scripts/install-stackhands.sh`) live in [`stackhands/.github`](https://github.com/stackhands/.github).

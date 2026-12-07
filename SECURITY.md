# Security Policy

This default security policy applies to repositories in the `stackhands`
organization that do not define a repository-specific `SECURITY.md`.

## Supported versions

Security fixes apply to the latest tagged release of each repository and to its
default branch (`main`).

## Trust boundaries

- EasyBuild recipes, easyconfigs, patches, and source archives are executable
  build inputs; review untrusted recipes before building or publishing them.
- Run builds under a dedicated account or scheduler allocation with
  least-privilege credentials and without unrelated secrets in the build
  environment.
- Treat release checksums, GitHub build provenance attestations, and lockfiles
  (`Cargo.lock`, `build.zig.zon`, `pixi.lock`) as part of the security surface.

## Reporting a vulnerability

Email the maintainer at [rgoswami@ieee.org](mailto:rgoswami@ieee.org) with the
affected repository and version, a description, a minimal reproducer, and the
expected impact. Do not open a public GitHub issue for security reports, and do
not include credentials or private site configuration.

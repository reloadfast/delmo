# Validation evidence — 22 November 2026

Standards source: `57eab080ab057a65fcfcffa8791ee0b63c2d6107` (Golden CI 5.0.0).
Reference workflows were fetched from the current main branches of Luma and
ReadRadar. The local standards checkout matched the remote main revision.
The three copied shared scripts have matching SHA-256 checksums with that source.

## Local results

- Pinned runner image executed through rootless Podman: Python 3.12.16,
  Node 24.19.0, npm 11.17.0, uv 0.13.5.
- Frozen Python/npm installation and the full `verify.sh` adapter passed:
  Ruff lint/format, mypy (30 source files), ESLint, Prettier, strict TypeScript
  project checks, **178 backend tests**, **70 frontend tests**, production build,
  Unraid XML parsing, and ShellCheck. Formatting normalization is mechanical.
- The full `security.sh` adapter passed with populated dependency/build caches:
  Gitleaks source scan, Bandit, installed Python dependency audit and npm audit.
  Both dependency audits reported no known vulnerabilities. No advisory suppressions
  were added. The one Bandit false positive is the empty password configuration.
- Synthetic Gitleaks policy validation used the exact `gitleaks dir .` invocation:
  15 root/nested generated cache canaries were skipped; 7 application source,
  configuration, CI, similarly named and non-root build-path canaries were blocked.
- Production Dockerfile built locally using Podman, Docker image format:
  image ID `22f626350397981d36f2da37474fd71ce1cc9a6187344674f8c148b9ce85b074`.
  Frozen Alpine dependencies, including SQLAlchemy's asyncio/greenlet extra,
  installed successfully.
- The unchanged `smoke.sh` adapter passed through Podman's Docker-compatible CLI
  against that image: network-isolated fresh data, health, frontend, all four icon
  signatures/MIME types, UID/GID 99:100, applied migrations, restart persistence,
  CA trust and Europe/Madrid timezone data. Only disposable resources were used.
- Trivy 0.76.1 scanned a Docker archive of that image with a freshly downloaded
  vulnerability DB, scanners `vuln,secret`, severity `HIGH,CRITICAL`, exit code 1
  gate: **zero findings**, successful exit. This validates the candidate contents;
  the workflow still requires the Docker-source scan on the actual DinD runner.
- The standards offline validator passed, including 32 retention tests and its
  publication, retry, credential and failure-gate assertions using fake tools.
  This is isolated evidence, not a real registry mutation test.
- Installed Chromium rendered the disposable localhost app; dashboard/version and
  icon links were inspected. All icon requests returned image content. The browser
  screenshot was reviewed. No Chromium installation was added to routine CI.

The dependency refresh revealed and fixed missing SQLAlchemy asyncio dependencies
and API test mock history leaking across tests under Vitest 4. Deprecation warnings
remain for Starlette's httpx TestClient compatibility, Deluge's decode option and
legacy TLS support; they do not fail the selected checks.

## Real Forgejo PR canary

[Run 22](https://forgejo.moseisley.es/Wind/delmo/actions/runs/22/jobs/0)
passed for application commit `becb9f81a33d36cf8da67e1a633e920b1dd01df0` in
1m37s on 22 November 2026, from [PR 4](https://forgejo.moseisley.es/Wind/delmo/pulls/4).
The real runner passed provisioned-toolchain preflight (2s), frozen installation
and project checks (45s), source/dependency security checks after populated caches
(3s), and local Docker build/smoke/Trivy scan (42s). Candidate cleanup passed.
The main-push-only publication step was skipped. This is actual Actions/DinD
canary evidence in addition to the local checks above.

## Remaining remote adoption evidence

A successful PR run does not establish completed publication/retention adoption.
Record effective cache locations and runner settings in the infrastructure
inventory. Manual verification and deliberate required-check/smoke failure
injections still need real-runner evidence; offline checks cover those failure
gates but do not prove registry state. A main publication canary must confirm
tested digest identity, latest
verification, stale-main/concurrent-run protection, transient/auth/429 failure
handling, and exact-package retention dry-run before applying the three-release
window. No production deployment, appdata ownership change or registry cleanup
was performed during local validation.

Before deploying the non-root image, stop delmo, back up the dedicated appdata and
ensure its directory/database ownership permits UID/GID 99:100. Review existing
deployment pins and rollback needs before merging the retention policy. Existing
Actions secret `FORGEJO_TOKEN` must be available with the documented package scope.

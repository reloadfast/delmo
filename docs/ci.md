# Delmo CI and infrastructure refresh

Adopts [Golden CI 5.0.0](https://forgejo.moseisley.es/Wind/global-standards/src/commit/57eab080ab057a65fcfcffa8791ee0b63c2d6107/ci-cd),
source commit `57eab080ab057a65fcfcffa8791ee0b63c2d6107` (21 November 2026).
The three shared scripts `scripts/ci/container.sh`, `publish.sh`, and
`prune_registry.py` are copied byte-for-byte from that revision. Update their
source first and copy them together; project commands belong in the adapters.
Current Luma and ReadRadar workflows were read as references. No sibling project
or production deployment is changed by this update.

## Pipeline and selected checks

One `.forgejo/workflows/ci.yml` job handles main pushes, PRs targeting main and
manual verification. Preflight validates provisioned tools before installation.
`verify.sh` runs frozen uv/npm installs, Ruff lint and format, strict mypy,
ESLint, Prettier, TypeScript project builds, pytest, Vitest, the production
frontend build, Unraid XML parsing and ShellCheck. The existing suites are fast
and protect rule matching, move idempotency, settings, database migration,
scheduler and RPC behavior, plus frontend forms and requests. They remain
selected in full; no exhaustive matrix or additional browser suite is required.
The new regression test checks public icon responses and the SPA fallback.

Coverage is optional under v5: the backend no longer implicitly measures or
requires 80% coverage on every pytest run. For an explicit report run
`uv run --frozen --extra dev pytest --cov=backend/app --cov-report=term-missing`.
Frontend coverage and its existing thresholds remain available through
`npm run test:coverage`; routine CI runs `npm test`.

`security.sh` runs Gitleaks with explicit committed configuration, full redaction
and verbose finding locations; Bandit; pip-audit of every installed locked
distribution except the unpublished editable `delmo` package; and npm audit at
HIGH/CRITICAL. Tool dependencies are audited too. Audit service failures fail
normally. The obsolete Pygments CVE suppression and critical-only npm threshold
are removed. Bandit's single inline B105 annotation explains that the empty
Deluge password default is user configuration, not an embedded credential.
There are no vulnerability exceptions.

The shared container adapter builds one linux/amd64 local candidate, smoke-tests
it and uses Trivy's local Docker image source to scan HIGH/CRITICAL vulnerabilities
and secrets. It never rebuilds for publication. Smoke uses an anonymous,
run-owned disposable volume/container with external networking disabled. It
checks health, the SPA, PNG/ICO response bodies and MIME types, UID/GID, migration
startup, restart persistence, CA trust and timezone data. Cleanup removes only
that run's resources. Routine CI neither installs Chromium nor uses production
appdata or a real Deluge daemon.

## Provisioned toolchain and runtime

The explicit runner is the maintained Luma/ReadingView image:

`forgejo.moseisley.es/wind/readingview-ci@sha256:5d9d1134ca6f6fa48cb9814b4d003eafdfe37d5d8baaacba9271ed60abfd8955`

Its inventory is Python 3.12.16, Node 24.19.0, npm 11.17.0, uv 0.13.5,
Docker CLI 28.5.2, Buildx 0.29.1, Gitleaks 8.30.1, Trivy 0.76.1 and
ShellCheck 0.11.0. Preflight checks these requirements and daemon access;
missing tools fail with a provisioning instruction, without per-run installers.
Checkout uses Luma's fully qualified, pinned action and the automatic workflow
token with credential persistence disabled. `ubuntu-latest` is a self-hosted
selector, not a claim about any vendor's VMs.

Python 3.12 is the application's existing supported minimum and the maintained
internal runner/runtime baseline; it replaces the previous unpinned 3.14 runtime.
The Deluge OpenSSL compatibility patch remains in place. Node advances from 22
to 24.19. Python and npm dependency versions are committed in `uv.lock` and
`frontend/package-lock.json`. SQLAlchemy now declares its required asyncio extra;
APScheduler is bounded below v4 to retain its existing scheduler API. Vitest and
its coverage plugin advance to v4 with compatible Vite updates. Version 0.2.2
is synchronized across manifests and lockfiles.

The Dockerfile uses pinned Node/uv images and the same approved internal Python
3.12 Alpine base as Luma:

`forgejo.moseisley.es/wind/readingview-python@sha256:69ebe56e2a764c399514a0a6117131cb730cc4d0e71e85c08deb9af74cbb9f41`

OS security patches are applied at build time; the final image scan stays blocking.
The runtime has locked production dependencies, one process on port 8000,
`/data/delmo.db`, Python's HTTP healthcheck and no runtime curl installation.
It runs as `99:100`: **existing root-owned appdata must be backed up and made
writable by that identity before upgrading**; see the README. No production
ownership or settings are modified by CI. The Unraid template now tracks the
internal registry and a raw icon URL from this repository.

## Publication and retention

Only a successful main push receives the Actions secret `FORGEJO_TOKEN`, and
only in the publish step. PR/manual runs build, smoke and scan without publishing.
The token needs repository read and owner Wind package read/write/delete access;
it is masked and held in temporary configuration, never committed or passed to
the application. The workflow does not create secrets or deploy/restart Unraid.

Main jobs are serialized without cancellation. The unchanged publisher checks
remote main before pushing and promotion, rechecks on retries, refuses to overwrite
an existing full-SHA tag, publishes the tested image, promotes latest by digest
with `--prefer-index=false`, and verifies digest equality. Registry operations
use bounded retries. This is best-effort coordination with a single publisher.

Retention is scoped to **only** `forgejo.moseisley.es/wind/delmo`: latest/current
full SHA and two previous distinct release digests, preserving referenced child
manifests. Legacy short-SHA tags are recognized; arbitrary older semver/cache
aliases are not protected. Review deployed pins and run the shared retention
script in its default dry-run mode before activating main publication. Package
inventory and deployed pins require authenticated operator evidence; they are
not inferred from the old template. Retention failure fails the job after
publication without undoing its verified release. Roll back manually to a retained
SHA/digest and a compatible appdata backup. No shared Docker pruning or registry
layer/GHA caches are used.

## Validation scope

See [verification.md](verification.md) for checks performed and adoption evidence.
Local Podman checks and actual Forgejo PR canary evidence are distinguished there.
PR run 22 passed preflight, checks, build, smoke and Docker-source scan without
publication. Main publication, deliberate failure gates, stale/concurrent runs,
retry behavior, digest identity and retention dry-run still need their own evidence.
Update required merge
checks if branch protection names the previous backend/frontend/docker jobs.

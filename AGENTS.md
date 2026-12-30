# Working on delmo

## Scope and source of truth

Delmo is a personal, LAN-only Deluge data-mover dashboard. Keep the single-container
FastAPI/React design and UI-managed configuration. Avoid adding external services,
authentication or multi-user infrastructure without a concrete user requirement.

Use the current source, manifests, lockfiles and CI adapters as the source of truth.
This file replaces the retired `CLAUDE.md`; historical guidance lives in git history.
The Unraid template `unraid/delmo.xml` is tracked. See `docs/ci.md` and
`docs/verification.md` for CI policy and validation evidence. User instructions
determine authorization; do not invent additional approval steps.

## Layout and behavior

- `backend/app/api/`: FastAPI routes; `schemas/`: request/response models.
- `backend/app/services/deluge.py`: Deluge RPC boundary and TLS compatibility patch.
- `backend/app/services/engine.py`: rule evaluation and move decisions.
- `backend/app/services/scheduler.py`: background polling and move execution.
  `run_poll_cycle` deliberately swallows `asyncio.CancelledError` at each await
  boundary — APScheduler 3.x logs any escaping `BaseException` as an ERROR job
  failure — so keep those guards and their regression tests.
- `backend/app/core/database.py` and root `alembic/`: SQLite startup and migrations.
- `frontend/src/`: React 18, strict TypeScript, TanStack Query/Router and Tailwind 4.
- `frontend/public/`: favicon, touch icon and Unraid artwork.
- `unraid/delmo.xml`: tracked internal Unraid template.

Perform torrent moves through Deluge RPC; never move torrent files directly on
disk. Preserve priority/first-match behavior, AND conditions, destination
idempotency, dry-run handling and completion guards. Inspect existing tests before
changing rule semantics. Preserve the Deluge/OpenSSL compatibility patch unless
an affected-behavior check supports replacing it.

Keep Deluge credentials in SQLite and omit the password from API reads and logs.
An empty password field in Settings must continue to use saved credentials when
testing an existing connection. Never commit credentials, databases or real appdata.

`Forgejo.md` holds the local Forgejo API token and is gitignored; never commit it
and never echo the token into logs, commits or issue text. The only remote is
`origin`, the Forgejo instance (`git@forgejo:Wind/delmo.git`, SSH alias form);
there is no GitHub remote and none should be added. Use conventional-commit
messages and reference Forgejo issue IDs.

Sandboxes without an `ssh` binary cannot use the SSH alias, and the public
Forgejo hostname may not resolve from them: push and fetch over the LAN HTTP
endpoint recorded in `Forgejo.md` instead, authenticating with the PAT through
an environment-based credential helper so the token never appears in a URL,
argument or error output. `make` may also be absent there, which breaks
`.githooks/pre-push`; run its exact checks manually (the `lint` and
`type-check` Makefile targets) and push with `--no-verify`. Forgejo records PR
merges as merge commits on main, so a stale local `origin/main` can cause a
"fetch first" rejection: fetch, inspect the divergence and rebase local commits
onto the fetched main only after confirming the remote tree matches the base
your checks ran against (compare tree hashes).

The production backend serves the SPA and explicit public icon routes. Verify icon
responses are actual image bytes with the correct MIME type, rather than SPA HTML.

## Toolchain and checks

Use Python 3.12, Node 24.19.x, npm 11 and uv 0.13.5, matching `.python-version`,
`.nvmrc`, manifests, the pinned CI image and Dockerfile. Python commands run from
the repository root; npm commands run from `frontend/`. Node ≥26 exposes a native
`localStorage` global that shadows jsdom's and fails `useTheme` tests; on an
unpinned Node, run them with `NODE_OPTIONS=--localstorage-file=/tmp/ls.json`.

```bash
uv sync --frozen --extra dev --python 3.12
(cd frontend && npm ci --no-audit --no-fund)
make lint type-check
DELMO_DATA_DIR=/tmp/delmo-tests uv run --frozen --extra dev pytest
(cd frontend && npm test && npm run build)
```

`bash scripts/ci/verify.sh` runs the complete selected verification, including XML
parsing and ShellCheck, on a provisioned toolchain. `security.sh` runs Gitleaks,
Bandit and dependency audits. CI preflight checks tools before dependency installs;
fix missing tools in the maintained runner image rather than adding CI installers.

Keep `uv.lock` and `frontend/package-lock.json` committed and installs frozen.
Update the appropriate lockfile deliberately when dependencies change. SQLAlchemy
requires its `asyncio` extra; APScheduler remains below v4. Keep application versions
in `pyproject.toml`, `frontend/package.json` and both lockfiles synchronized.

Retain useful tests and add focused regressions for important behavior. Coverage is
optional; do not restore a universal coverage gate or invent tests for trivial
changes. Check visible UI changes briefly in a local browser. Use disposable data
and mocks for tests; never contact the production Deluge daemon from CI.

## CI and publication

The canonical workflow is `.forgejo/workflows/ci.yml`, adopting Golden CI 5.0.0.
Project-specific commands belong in `scripts/ci/{preflight,verify,security,smoke}.sh`.
Keep `container.sh`, `publish.sh` and `prune_registry.py` byte-for-byte identical to
the recorded global-standards revision; update their shared source first.

All required checks, local image smoke and Trivy scans gate publication. PR and
manual runs never publish. Only a successful main push gets `FORGEJO_TOKEN` in its
publish step. Preserve build-once identity, full-SHA tags, stale-main checks,
digest promotion/verification, bounded retries and exact-image retention. Never
add global Docker pruning or weaken security checks to make a run pass.

The image is `forgejo.moseisley.es/wind/delmo`, platform `linux/amd64`. Publication
retains three distinct release digests. Review existing pins and retention dry-run
evidence before activating that policy. CI does not deploy or restart Unraid.
Record actual run URLs and distinguish local checks, PR canaries and verified main
publication; successful PR checks do not prove publication/retention behavior.

## Unraid operations and permissions

Honor the user's requested access mode. A read-only inspection does not authorize
stopping containers, changing ownership, editing templates or deploying images.
Inspect metadata rather than database contents or secret-bearing environment dumps.

The updated image explicitly runs as UID/GID `99:100`, serves port 8000 and stores
SQLite at `/data/delmo.db`. Inspect effective container identity, mount source,
permissions and ACLs before recommending ownership changes. Existing writable
appdata needs no change; never assume a recursive `chown` is required.

Read-only inspection on 22 November 2026 found:

- Container `delmo` actually ran as root (`0:0`), with no configured user override.
- `/mnt/cache/appdata/delmo` was bind-mounted read/write at `/data`.
- The directory was already `99:100`, mode `755`, with no extended ACL grants.
- `delmo.db` was `0:0`, mode `644`; UID 99 could read but could not write it.

For that observed state, deployment preparation requires stopping Delmo, backing
up the database and changing ownership of the database file to `99:100` before
recreating the container. The directory needs no ownership or mode change.
These are historical observations, not proof of current state: recheck before any
operation and inspect journal/WAL files if present. No production changes were
performed during that inspection.

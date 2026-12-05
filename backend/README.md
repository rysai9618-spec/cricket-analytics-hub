# Cricket Analytics Hub backend

This directory adds an isolated FastAPI application alongside the preserved
analytics project. Run commands below from the repository root in PowerShell.
The backend includes the Phase 2 foundation, Phase 3 core analytics and the
approved Phase 4 API extension. This backend extension does not implement
explorer frontend pages, refresh the pipeline, repair legacy analytics, migrate
the schema or introduce write endpoints.

## Implemented routes

- `GET /api/v1/health/live`: process liveness without loading credentials or
  opening a database connection.
- `GET /api/v1/health/ready`: checks MySQL 8, all ten required tables and their
  required column names, InnoDB engines, and SELECT access. A successful result
  still reports `reconciliation: unverified`; it does not release any metric.
- `GET /api/v1/filters`: real database seasons, canonical teams and venues for
  the selected fixture population.
- `GET /api/v1/matches`: real match records, validated common filters, stable
  ordering, pagination, source metadata, and consistency checks. It preserves
  recorded outcomes rather than calculating or correcting disputed rates.
- `GET /api/v1/overview`, `/api/v1/batting`, `/api/v1/bowling`: approved core
  regulation analytics, with filtered qualification and unavailable states.
- `GET /api/v1/methodology`: verified implementation definitions, unreleased
  candidates and the unresolved M01..M04 issue register. Verification of a
  definition is not full database reconciliation.
- `GET /api/v1/openapi.json`: generated response and query schemas. Swagger and
  ReDoc browser pages are disabled; no repository directory is served as static
  content.

The bounded Phase 4 addition contains exactly nine GET routes:

- `/api/v1/players`: scoped squad participants, literal substring name/variant
  search (`q`), stable name/person-ID ordering and pagination.
- `/api/v1/players/compare`: exactly two distinct repeated `person_id` values;
  preserves requested order within one read-only snapshot.
- `/api/v1/players/{person_id}`: recorded career/season/phase performances and
  separate squad match counts; advanced metrics remain withheld.
- `/api/v1/teams` and `/api/v1/teams/{team_id}`: factual franchise outcomes,
  season records, recorded roles and regulation scoring. Profile supports
  `opponent_id`; all outcome percentages remain withheld.
- `/api/v1/venues` and `/api/v1/venues/{venue_id}`: match counts, observed season
  and phase scoring. Venue rates require ten selected matches. Chasing win
  percentage, index, classification and every calculated normalization
  reference remain null/withheld.
- `/api/v1/matches/{match_id}`: recorded metadata and separate regulation and
  super-over scorecards. Player-of-match is null with `source_unavailable`:
  the existing database has no award column.
- `/api/v1/insights`: at most three descriptive templates computed from released
  observations; an empty selection returns no insights.

All common filters are combined with focal entity restrictions. Query validation
rejects unknown fields, unsupported sorts and client attempts to lower minima.
Public player IDs are eight-character Cricsheet registry IDs; team/venue integer
IDs must come from API lookup responses. Pagination defaults to 25, maximum 100.
Unknown entities return 404; source failures return sanitized 503 errors, never
mock fallback or successful fabricated emptiness. See generated OpenAPI and
`../docs/phase4-api-extension-proposal.md` for scope, schemas and verification.

M01–M04 remain withheld, including generic batting strike rate in every phase
series. `core-regulation-v1` covers ordinary approved player/core definitions;
`explorers-regulation-v1` covers released franchise/venue definitions and venue
phase qualification. Match innings and single-match player rates explicitly use
`match-scorecard-v1`, with positive denominators rather than career minima.
Super overs never enter career or regulation totals. No-result scoring remains
included. Resolved regulation ties overlap recorded final wins/losses; they are
not a disjoint outcome category. Source metadata stays `database_read`, with
unknown snapshot timestamps null and full reconciliation explicitly incomplete.

## Environment and dependency isolation

Validated on Windows x64 / CPython 3.14.5. The root analytics `.venv` and root
requirements are unchanged. Application packages live only in `backend/.venv`;
pip-tools lives separately in `backend/.tools-venv`. Neither environment
inherits system site-packages. `requirements.lock.txt` pins the complete
application/test dependency closure with SHA-256 hashes. Treat its resolution
as Python 3.14/Windows-specific until other platforms are tested.

The initial environment bootstrap could not use the sandbox's default temporary
directory. A workspace-local temporary directory solved this without changing
system configuration:

```powershell
New-Item -ItemType Directory -Path backend/.tmp -Force | Out-Null
$env:TEMP = (Resolve-Path backend/.tmp).Path
$env:TMP = $env:TEMP
python -B -m venv backend/.venv
.\backend\.venv\Scripts\python.exe -B -m pip --isolated --disable-pip-version-check install --require-hashes --only-binary=:all: --no-cache-dir --index-url https://pypi.org/simple -r backend/requirements.lock.txt
.\backend\.venv\Scripts\python.exe -B -m pip check
```

Use the exact lock for installation, not `requirements.in`. Regenerating the
lock changes dependency selection and should be reviewed separately. The lock
was generated using pip-tools 7.6.2 with Python 3.14:

```powershell
python -B -m venv backend/.tools-venv
.\backend\.tools-venv\Scripts\python.exe -B -m pip --isolated --disable-pip-version-check install --no-cache-dir --index-url https://pypi.org/simple pip-tools==7.6.2
$env:PIP_CONFIG_FILE = 'NUL'
$env:PIP_INDEX_URL = 'https://pypi.org/simple'
.\backend\.tools-venv\Scripts\python.exe -B -m piptools compile --no-config --generate-hashes --strip-extras --resolver=backtracking --no-emit-index-url --no-emit-trusted-host --cache-dir backend/.tmp/pip-cache --pip-args='--only-binary=:all:' --output-file backend/requirements.lock.txt backend/requirements.in
```

The TEMP/TMP and pip settings above affect the current PowerShell process; no
system/user environment settings were persisted. The phase's large download
cache was removed only from its verified new `backend/.tmp/pip-cache` path.

## Configuration and database access

The backend parses the existing root `.env` by an explicit path derived from
the module location. It does not search the current working directory, create
an env file, interpolate password strings, mutate `os.environ`, or import
`src.config`. Existing process environment values can explicitly override
DB_HOST, DB_PORT, DB_USER, DB_PASSWORD and DB_NAME. Missing user/database or
invalid configuration fails safely; there is no automatic root-user fallback.
An explicitly empty password is preserved rather than replaced.

Settings are not serialized or logged. Database URLs are built with
SQLAlchemy's structured URL API. Credentials, endpoint values, raw exceptions,
and bound parameter values are not included in HTTP errors or diagnosis output.
The framework uses finite Pydantic response models and sanitized request IDs.

Each data request uses a repeatable-read transaction begun with:

```sql
START TRANSACTION WITH CONSISTENT SNAPSHOT, READ ONLY
```

This is session/transaction control, not a table mutation. Application data
operations accept SQLAlchemy SELECT objects only and disallow locking reads.
Filters and pagination use bound parameters; ordering uses an allowlisted
expression. Transactions end with rollback. No DDL, INSERT, UPDATE, DELETE,
TRUNCATE, schema creation, grants, pipeline entry point, or automatic CSV
fallback is executed. A dedicated database account with SELECT privileges is
a possible later operational choice; this phase did not change existing users
or grants.

The connection pool is bounded to three connections with no overflow, a
three-second connection/pool wait, five-second driver read/write timeouts, and
connection health checks. MySQL network restrictions can still prevent access
even when the local server is running. Do not resolve such errors by rebuilding
tables or replacing credentials.

## Run locally

Run from the repository root using the isolated backend environment. The entry
point is the `create_app` factory in `backend/app/main.py`; it intentionally
does not export a module-level `app` object.

```powershell
.\backend\.venv\Scripts\python.exe -B -m uvicorn backend.app.main:create_app --factory --host 127.0.0.1 --port 8000 --no-access-log
```

If Uvicorn reports `Attribute "app" not found in module "backend.app.main"`,
the command used `backend.app.main:app`. Replace that import target with
`backend.app.main:create_app` and include `--factory`, as above. No backend
rewrite, module-level alias, database rebuild or dependency installation is
needed. `backend/tests/test_entrypoint.py` exercises Uvicorn's actual factory
loader and confirms liveness works without loading credentials or opening a
database connection.

No persistent verification server is left running. No CORS exception is
enabled. The existing Vite frontend uses the same-origin `/api` development
proxy. If port 8000 is occupied, choose a free backend port and configure the
development proxy target accordingly; do not terminate an unrelated process.
This local application does not provide production authentication.

## Diagnose and test

```powershell
.\backend\.venv\Scripts\python.exe -B -m backend.diagnose
.\backend\.venv\Scripts\python.exe -B -m unittest discover -s backend/tests -v
$env:CRICKET_RUN_LIVE_DB_TESTS = '1'
.\backend\.venv\Scripts\python.exe -B -m unittest backend.tests.test_live -v
.\backend\.venv\Scripts\python.exe -B -m unittest backend.tests.test_reliability_live backend.tests.test_explorers_live backend.tests.test_analytics_live backend.tests.test_live -v
```

Run the offline command with CRICKET_RUN_LIVE_DB_TESTS unset. Its nineteen live
tests are intentionally skipped and cannot establish database integration.
When explicitly enabled, live readiness failure is an error, not a skip.
Live checks use SELECT and existing artifacts only. Offline stubs and a saved
real match fixture test behavior; constructed credential/edge-case sentinels
never become application data.

In the managed sandbox, local event-loop I/O stalled the first TestClient run
and TCP access returned socket error 10013 / MySQL error 2003. Executions with
the authorized access succeeded. That distinction matters: the database did
not need to be started, recreated, or repaired. See `PHASE2_REPORT.md` for the
actual commands and results, including the remaining test-client deprecation
warning and the limited reconciliation scope.

Phase 4 verification: 45 offline tests passed (16 live tests skipped), then all
16 explicitly opted-in live tests passed against the existing database. All 29
original analytics tests and the unchanged frontend's 14 tests, TypeScript check
and production build passed. All nine new routes returned actual HTTP 200 JSON
directly and through Vite. One existing all-time bowling proxy request returned
503. An earlier combined live run returned two sanitized 503s from existing
all-time overview/bowling reads; isolated timing diagnostics succeeded and the
final complete live run passed without changing timeouts or database settings.
Five-second driver read timeouts remain a performance constraint under load.
Exact commands, URLs, changed files and limits are recorded in the completion
section of `../docs/phase4-api-extension-proposal.md`.

## Reliability follow-up (18 October 2026)

The reported all-time bowling 503 was reproduced under three simultaneous
reads (one Overview and two bowling requests). Its aggregate spent about five
seconds waiting for MySQL results and disconnected with driver code 2013;
connections were returned correctly and the pool was not exhausted. The fix
executes the existing raw bowling aggregate per observed selected season,
inside the same repeatable-read, read-only snapshot. It combines additive raw
counts before qualification, rate calculation, rounding, sorting and pagination.
Single-match scorecards retain their narrow existing query. No failed query is
retried and no partial result is returned.

Connection, pool and socket limits are unchanged: pool size three, no overflow,
three-second connection/pool waits and five-second socket reads/writes. No data
cache, schema/index change or metric-policy change was introduced. On the tested
snapshot this trades nineteen small season aggregates for the broad all-time
aggregate: longer total request time buys headroom below the socket read limit.
It is not a guarantee for arbitrary future data volumes or concurrent load.

`test_reliability.py` protects complete aggregation and fail-closed recovery.
The opt-in `test_reliability_live.py` independently checks every bowler page,
repeats three-way mixed reads and deliberately executes one read-only
`SELECT SLEEP(6)` on a test-owned connection. The latter expects a sanitized 503
at the unchanged five-second socket limit, then a fresh-connection 200 without
query replay; it changes no database tables or settings. See
`../docs/phase4-reliability-review.md` for exact commands, measured timings,
final results and the scope-preservation check.

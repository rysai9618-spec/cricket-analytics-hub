# Phase 2 completion report

Date: 18 October 2026. Scope: isolated backend foundation and read-only data
access. No frontend or disputed analytics implementation was added. This report
records completed checks; it does not change the historical Phase 1 documents.

## Files created and modified

All 29 source/configuration/documentation files below are newly created in
Phase 2. No pre-existing project file was modified, deleted, staged, committed,
or pushed. The three existing Phase 1 documentation files remain unchanged and
were already untracked at the beginning of this phase.

```text
backend/.gitignore
backend/__init__.py
backend/README.md
backend/PHASE2_REPORT.md
backend/requirements.in
backend/requirements.lock.txt
backend/diagnose.py
backend/app/__init__.py
backend/app/settings.py
backend/app/database.py
backend/app/schema_spec.py
backend/app/schemas.py
backend/app/errors.py
backend/app/queries.py
backend/app/main.py
backend/app/repositories/__init__.py
backend/app/repositories/catalog.py
backend/app/routers/__init__.py
backend/app/routers/foundation.py
backend/app/services/__init__.py
backend/app/services/readiness.py
backend/app/services/policy.py
backend/tests/__init__.py
backend/tests/test_api.py
backend/tests/test_database.py
backend/tests/test_live.py
backend/tests/test_policy.py
backend/tests/test_repository.py
backend/tests/test_settings.py
```

Generated local artifacts, separate from the source manifest, are the new
ignored `backend/.venv/` (runtime/test installed files),
`backend/.tools-venv/` (lock tooling installed files), and `backend/.tmp/`
(temporary workspace). Their generated interpreter scripts, package files and
metadata are not repository source. The download cache created inside
`backend/.tmp/pip-cache` was removed after dependency verification, with its
absolute target checked to remain inside the new backend directory.

## Implemented behavior

- Lazy root-relative configuration, secrets withheld from errors/logs, reserved
  password characters preserved, no root analytics imports or env mutation.
- Bounded SQLAlchemy/PyMySQL pool; repeatable-read, read-only transactions;
  parameterized selection; rollback on success and failure.
- Health/liveness and readiness endpoints; common Pydantic envelopes, finite
  metrics, source metadata, pagination, and sanitized errors/request IDs.
- Real-source filter catalog and match listing, including combined filters,
  unknown-ID rejection, stable pagination, and inconsistent-outcome checks.
- Methodology issue register and an explicit metric publication gate: M01..M04
  remain unresolved/withheld; all other analytical metrics remain unreleased.

No analytical rates are silently recomputed or substituted. The broader
analytical endpoints in the Phase 1 design are not implemented by this
foundation. They require a separately approved next implementation scope.

## Dependency setup and exact operational commands

Commands were run from the repository root. Inspection also used `Get-Content`
on the three approved documents, existing requirements, ignore rules, schema,
configuration and relevant CSV headers; `rg --files --hidden -g AGENTS.md`;
`git status --short --branch`; `git status --short --untracked-files=all`;
`git diff --stat`; and `git diff --cached --stat`. Existing files were read
only. No applicable AGENTS.md instructions were found in the checked locations.

Initial environment creation commands:

```powershell
python -B -m venv backend/.venv
python -B -m venv backend/.tools-venv
.\backend\.venv\Scripts\python.exe -B -m ensurepip --upgrade --default-pip
```

Those initial bootstrap attempts failed because the sandbox temporary directory
was not writable. Both new environments' Python executables existed, so the
following completed their pip bootstrap successfully:

```powershell
New-Item -ItemType Directory -Path backend/.tmp -Force | Out-Null
$env:TEMP = (Resolve-Path backend/.tmp).Path
$env:TMP = $env:TEMP
.\backend\.venv\Scripts\python.exe -B -m ensurepip --upgrade --default-pip
.\backend\.tools-venv\Scripts\python.exe -B -m ensurepip --upgrade --default-pip
.\backend\.tools-venv\Scripts\python.exe -B -m pip --isolated --disable-pip-version-check install --no-cache-dir --index-url https://pypi.org/simple pip-tools==7.6.2
```

The first tooling download failed with sandbox DNS resolution errors. Repeating
that exact install command with authorized network access succeeded. This was
not evidence of package incompatibility.

Lock generation and initial isolated installation:

```powershell
$env:PIP_CONFIG_FILE = 'NUL'
$env:PIP_INDEX_URL = 'https://pypi.org/simple'
.\backend\.tools-venv\Scripts\python.exe -B -m piptools compile --no-config --generate-hashes --strip-extras --resolver=backtracking --no-emit-index-url --no-emit-trusted-host --cache-dir backend/.tmp/pip-cache --pip-args='--only-binary=:all:' --output-file backend/requirements.lock.txt backend/requirements.in
.\backend\.venv\Scripts\python.exe -B -m pip --isolated --disable-pip-version-check install --only-binary=:all: --no-cache-dir --index-url https://pypi.org/simple -r backend/requirements.in
```

The complete lock was then verified by replacing only the new backend
environment's installed packages from exact hashed wheels:

```powershell
.\backend\.venv\Scripts\python.exe -B -m pip --isolated --disable-pip-version-check install --require-hashes --only-binary=:all: --force-reinstall --no-cache-dir --index-url https://pypi.org/simple -r backend/requirements.lock.txt
.\backend\.venv\Scripts\python.exe -B -m pip check
.\backend\.venv\Scripts\python.exe -B -c "import sys, importlib.metadata as m; print('Python', sys.version.split()[0]); print({p:m.version(p) for p in ['fastapi','pydantic','uvicorn','SQLAlchemy','PyMySQL','python-dotenv','starlette','httpx']})"
```

Results: hash-checked installation exit 0; `pip check` exit 0, "No broken
requirements found." CPython 3.14.5 successfully imported and ran the locked
stack: FastAPI 0.143.3, Pydantic 2.14.1, Uvicorn 0.54.0, SQLAlchemy 2.1.5,
PyMySQL 1.2.3, python-dotenv 1.2.4, Starlette 1.8.0 and httpx 0.28.1.
The full 23-package closure is in the hash lock. pip-tools 7.6.2 and its tooling
dependencies are isolated from the runtime. No package installation targeted
the root analytics `.venv` or system Python site-packages.

## Exact test commands and actual results

Final offline backend run, live opt-in flag unset:

```powershell
.\backend\.venv\Scripts\python.exe -B -m unittest discover -s backend/tests -v
```

Exit 0. **30 tests discovered: 26 passed, four live tests intentionally skipped**.
The final run reported 0.195 seconds for the suite. Coverage includes settings
and reserved credentials, no environment mutation, SELECT-only boundary,
read-only transaction/rollback behavior, readiness schema failures, strict
filters and dates, combined bind parameters, pagination, saved real match row
mapping, unavailable-source versus empty-result behavior, error redaction,
metric withholding, nonfinite rejection, and absent reconciliation claims.

The first restricted TestClient run stalled and was interrupted; it is not
counted as a passing run. Retrying with authorized local event-loop access
passed. An earlier completed run passed 26 offline tests with three live skips;
the final run includes the added fourth live test and the final flag/date checks.

Final explicitly enabled live backend run:

```powershell
$env:CRICKET_RUN_LIVE_DB_TESTS = '1'
.\backend\.venv\Scripts\python.exe -B -m unittest backend.tests.test_live -v
```

Exit 0. **Four live tests passed; no skips**, 2.497 seconds:

1. `test_fact_and_player_counts_match_real_artifacts`: counts for matches,
   deliveries, squads and players match the existing local CSVs.
2. `test_aggregate_counts_reconcile_without_publishing_disputed_rates`: batting
   runs, bowling legal balls and bowling wickets match saved Python totals.
3. `test_paginated_match_names_dates_and_outcomes_match_cleaned_data`: the
   latest page of up to 100 match identities, dates, canonical names, and winners
   matches the cleaned artifact; total match count also agrees.
4. `test_live_http_readiness_filters_and_parameterized_match_selection`: the
   actual ASGI application reads MySQL, serves readiness/catalog/matches,
   applies combined season/team/venue/date/result filters, rejects an unknown
   team ID, and returns a genuine empty selection for an absent season.

These tests run read-only transactions against the configured real source.
They do not test or publish the disputed rates, repair phase strike-rate joins,
validate venue classifications, or prove complete row-by-row snapshot identity.
An earlier three-test live run also passed before the HTTP integration check
was added. Readiness still says reconciliation is unverified because its
per-request check does not execute this offline-artifact comparison suite.

Preserved analytics regression suite:

```powershell
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v
```

Exit 0. **All 29 existing tests passed; no skips**, 3.852 seconds. This includes
the two existing database-consistency tests that had been skipped in Phase 0.
Their scope remains the assertions in the preserved tests, not all project
metrics. No analytics test source was modified.

Test runs emit a **StarletteDeprecationWarning** that its TestClient integration
with httpx is deprecated in favor of httpx2. The locked combination works in
these runs; this is an outstanding dependency-maintenance consideration, not a
test failure. It was not hidden or treated as proof of a different client.

## MySQL diagnostics and actual status

Commands:

```powershell
.\backend\.venv\Scripts\python.exe -B -m backend.diagnose
Get-Service | Where-Object { $_.Name -like '*mysql*' } | Select-Object Name,Status
```

Restricted diagnosis returned TCP socket error **10013** and MySQL error **2003**.
Restricted service inspection could not access Service Control Manager. With
authorized access, diagnosis exited 0 and reported TCP reachable, **MySQL
8.0.46**, required columns and InnoDB tables present, and SELECT privileges
checked. The service inspection showed MySQL56 and MySQL80 both running;
the configured connection was verified as MySQL 8 rather than assumed from
service names. No service was started, stopped, or reconfigured.

No host, username, password, database name value, connection URL or raw driver
exception was displayed. Existing credentials were used without edits. No
database builder, schema/loading SQL, DDL, table rewrite, grant, or data refresh
was run. The live checks above establish their stated limited integration
results; complete database and metric reconciliation remains outstanding.

## Preservation verification and remaining boundaries

A streaming SHA-256 manifest was computed before and after implementation over
all 1,454 pre-existing project files outside `.git`, the root `.venv`, and the
new `backend/`. It includes the root `.env`, all data/outputs, original code,
SQL, tests, reports, visualizations, and Phase 1 docs. Both manifests match:

```text
728afd49acc801948f79dc0464ed2b2a497122ab4df7ff9243175441d97dfc4d
```

The manifest hashes sorted relative-path/content-hash pairs, with compact JSON
serialization. Existing tracked unstaged and staged diffs are empty. Bytecode
was disabled for project test/diagnostic commands. The root environment was
used only for reading/legacy tests, not dependency installation.

No implementation blocker remains for this foundation under authorized local
network/event-loop access. Sandbox execution restrictions still affect DNS,
TCP, service queries and TestClient. M01..M04 remain unresolved and blocked;
full analytical endpoint implementation and release verification are future
work. The lock is validated only on the stated platform, and the TestClient
deprecation is recorded above. No persistent API process is left running.

**Phase 2 stops here. Further implementation, metric repairs, output
regeneration, frontend work, commits and pushes require the user's approval.**

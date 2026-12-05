# Phase 4 preflight and startup verification

Date: 18 October 2026. Status: startup investigation and regression complete;
explorer implementation awaits the explicit API-extension approval required by
the user's Phase 4 instructions. Phase 4 pages/endpoints are not complete.

## Startup diagnosis and minimal correction

The packages are `backend/`, `backend/app/`, `backend/app/routers/`,
`backend/app/repositories/` and `backend/app/services/`, with package initializer
files. `backend/app/main.py` exposes `create_app(database=None) -> FastAPI`.
It has no module-level `app`. The factory registers the foundation and analytics
routers. Database construction is lazy and startup/liveness needs no connection.

This command reproduced the user's error and exited 1:

```powershell
.\backend\.venv\Scripts\python.exe -B -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000 --no-access-log
```

Observed error: `Attribute "app" not found in module "backend.app.main"`.
The correction is the existing factory target and explicit factory flag; no
application code change or module-level alias is justified. Clarified the
existing backend README and added a regression exercising Uvicorn's real
Config loader, then HTTP liveness. It also asserts that settings/credentials
and the database engine are not loaded during startup/liveness.

The documented normal command is:

```powershell
.\backend\.venv\Scripts\python.exe -B -m uvicorn backend.app.main:create_app --factory --host 127.0.0.1 --port 8000 --no-access-log
```

Two attempts reached application-startup-complete but could not bind port 8000
(Windows error 10048). Read-only socket inspection found `127.0.0.1:8000` in
Bound state, owned by an existing python.exe process, PID 128308, created at
13:59:41 local time. A Listen-only check initially missed this reservation.
The process was not killed or reconfigured. This is a separate port conflict,
not another missing ASGI attribute or a database-connectivity failure.

The actual successfully running backend used:

```powershell
.\backend\.venv\Scripts\python.exe -B -m uvicorn backend.app.main:create_app --factory --host 127.0.0.1 --port 8001 --no-access-log
```

For the default setup, port 8000 must be available and Vite targets it. For
isolated verification while that port was reserved, used the unchanged Vite
configuration with only an in-memory port/proxy override, from `frontend/`:

```powershell
@'
import { createServer } from 'vite';
const server = await createServer({
  configFile: 'vite.config.ts',
  server: {
    host: '127.0.0.1', port: 5174, strictPort: true,
    proxy: { '/api': { target: 'http://127.0.0.1:8001', changeOrigin: false } }
  }
});
await server.listen();
server.printUrls();
'@ | node.exe --input-type=module -
```

No saved frontend proxy setting was changed. An initial `npm.cmd run dev`
process on 5173 was also started for verification; because its unchanged proxy
targets reserved port 8000, the actual integration check used 5174 instead.
Temporary processes started for this preflight were stopped at teardown; the
pre-existing port-8000 owner was left untouched.

## Actual HTTP checks

Python standard-library urllib GETs verified Content-Type application/json
and parsed JSON, not an HTML fallback. Each path below returned HTTP 200 at
both exact bases `http://127.0.0.1:8001` (Uvicorn) and
`http://127.0.0.1:5174` (the frontend's actual Vite proxy):

```text
/api/v1/health/live
/api/v1/health/ready
/api/v1/filters
/api/v1/matches?page_size=1
/api/v1/overview?season=2026
/api/v1/batting?season=2026&page_size=2
/api/v1/bowling?season=2026&page_size=2
/api/v1/methodology
```

The observed season was selected from the real filter response, not invented.
Analytics envelopes identified API v1. Readiness explicitly continued to report
`reconciliation: unverified`; successful reads are not full reconciliation.
`http://127.0.0.1:8001/api/v1/openapi.json` also returned 200 and confirmed the
eight currently implemented route paths. The proposed explorer/profile/detail
and insights routes are absent; requests to `/players`, `/players/compare`,
`/teams`, `/venues`, and `/insights` under that API base returned 404.

The API-extension proposal documents the exact nine missing GET routes and
the bounded methodology update. No proposed endpoint, schema extension,
publication allowlist change or explorer page was implemented in preflight.

The actual browser at `http://127.0.0.1:5174/?season=2026` also rendered the
existing Overview page with genuine API summary values, chart data and the
database-connected indicator. The light theme and disabled future explorer
navigation were preserved. A screenshot was saved outside the repository as
`phase4-startup-verification.png` in this chat's visualization directory.

## Tests and build

From the repository root, unless stated otherwise:

```powershell
.\backend\.venv\Scripts\python.exe -B -m unittest discover -s backend/tests -v
```

Result: **41 discovered: 33 passed, 8 opt-in live tests skipped**. Includes the
new Uvicorn entry-point regression. Offline success alone does not prove MySQL
connectivity or source correctness.

```powershell
$env:CRICKET_RUN_LIVE_DB_TESTS='1'
.\backend\.venv\Scripts\python.exe -B -m unittest backend.tests.test_analytics_live backend.tests.test_live -v
```

Result: **8 passed, no skips**. These are the existing read-only real-data
integration tests, not substitute responses. The existing TestClient stack
emits the previously known Starlette/httpx deprecation warning; no dependency
lock or package installation was changed to suppress it.

```powershell
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v
```

Result: **29 original analytics tests passed, no skips**, including its two
database-consistency tests. This does not approve disputed legacy metrics.

From `frontend/`:

```powershell
npm.cmd run typecheck
npm.cmd test
npm.cmd run build
```

Results: TypeScript passed; **14 frontend tests passed in 6 files**; Vite 7.3.7
production build passed with 2,188 transformed modules. Existing application,
chart and framework chunks built successfully. No frontend source, tests,
theme tokens, package manifest or dependency lock was changed.

## Exact file changes and preserved scope

Modified:

```text
backend/README.md
```

Created:

```text
backend/tests/test_entrypoint.py
docs/phase4-api-extension-proposal.md
docs/phase4-preflight-report.md
```

No application Python module or frontend source was modified. A before/after
content-hash comparison covers existing project files, including data, reports,
SQL, original tests, credentials and frontend styling, excluding Git internals,
dependency environments, caches and frontend build output. Only the README
change above is permitted among pre-existing files; all other pre-existing
contents remain unchanged. Frontend dist files are normal build artifacts;
no analytical output was regenerated.

Final comparison: 1,494 pre-existing files unchanged, only backend/README.md
modified, exactly the three new files listed above created, and no file deleted.

No database table, service, user/grant, credential, analytics calculation,
pipeline, report, visualization, existing test or dependency was changed.
No destructive command, staging, commit or push was performed.

## Approval boundary and unresolved items

The complete Phase 4 implementation needs the missing endpoints. Per the
user's explicit requirement, stop here for approval of
`phase4-api-extension-proposal.md`. M01–M04 remain withheld and the light theme
is preserved. Full reconciliation remains incomplete. Default port 8000 remains
reserved by the existing process; that operational issue is separate from the
corrected startup command and was bypassed only for isolated verification.

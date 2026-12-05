# Phase 4 API reliability review

Date: 18 October 2026. Scope: review the completed API extension and resolve the
reproduced bowling timeout before frontend explorer work. No frontend pages,
dependencies, database tables/indexes/settings, legacy analytics, analytical
outputs, metric policy, commits or pushes are included. The earlier completion
report remains historical evidence; this report records the reliability follow-up.

## Finding and bounded fix

The all-time bowling aggregate exceeded the existing five-second PyMySQL socket
read limit under a bounded mixed workload. Two actual HTTP requests returned
503 with `DATA_SOURCE_UNAVAILABLE`; SQLAlchemy recorded driver error 2013 and
invalidated both connections. The pool was operating at its configured size of
three, not failing checkout. All connections returned and a subsequent filtered
request succeeded. No evidence supported a connection leak or a need to increase
pool size/timeouts.

The MySQL 8.0.46 plan scanned deliveries, joined a match for each selected delivery,
materialized per-bowler/per-match/per-innings totals, then joined identities and
aggregated players. `EXPLAIN ANALYZE` of the equivalent raw-sum portion measured
295,732 scanned rows, 295,557 regulation rows and 295,557 primary-key match lookups.
The analyzed raw-sum query took 4.559 seconds: its scan completed in about 1.170
seconds, the join in 2.523 seconds and final aggregation in 4.559 seconds. These
are cumulative plan timings, not independent durations to add. The optimizer
estimated only about 29,142 qualifying rows. Temporary aggregation was observed;
disk spilling or a server lock wait was not established and is not asserted as
the cause. Successful original aggregate execution was already near the socket
deadline; mixed load pushed the wait for results over it.

The application fix retains that existing aggregate, but reads it separately for
each observed selected fixture season within the same consistent read-only
snapshot. The selected matches supply the season list; no seasons or statistics
are hardcoded into the application. The added season predicate uses a bound
parameter and combines with all existing match/performance predicates. The
observed plan uses existing `idx_matches_season` and `idx_del_match` indexes for
each narrowed population. No index, table, optimizer setting or server statistic
was changed.

Raw innings, legal balls, conceded runs, wickets and dots are additive across
disjoint seasons because each match belongs to one recorded season. Counts are
combined before career qualification, ratios, rounding, sorting and pagination.
Squad match counts still come from their original selected population. The API
contract, units, identifiers, metric definitions/versions and M01–M04 withholding
are unchanged. Single-innings scorecards keep their existing narrow execution
path. A failed part aborts the request; no partial leaderboard, successful empty
response, cached data or automatic retry substitutes for the failure.

This is a reliability tradeoff, not a claim of lower end-to-end latency. The
current all-time selection executes nineteen smaller season aggregates rather
than one broad aggregate. Requests can take longer overall, while each socket
wait has substantially more headroom below the unchanged read limit.

## Connection, timeout and error-handling review

Inspection of `database.py`, `settings.py`, the router boundary and driver code,
plus checkout/checkin/error events, confirmed:

- Connections are lazy. Each request uses one repeatable-read transaction begun
  with `START TRANSACTION WITH CONSISTENT SNAPSHOT, READ ONLY`, then rolls back
  and returns the connection. Partitioned reads reuse that same connection.
- Application data access still accepts parameterized, non-locking SQLAlchemy
  SELECT objects only. EXPLAIN/EXPLAIN ANALYZE were separate controlled read-only
  diagnostics of those SELECTs, never client-supplied SQL.
- Pool size is 3, overflow 0, pool wait 3 seconds, connect timeout 3 seconds,
  recycle 300 seconds and pre-ping enabled. Socket read/write limits remain
  5 seconds. These settings and `hide_parameters=True`/`echo=False` are unchanged.
- Server observations were `max_connections=151`, `wait_timeout=28800` and
  `max_execution_time=0`. Thus the observed five-second limit is the client's
  socket read limit, not a five-second server statement-execution limit or a
  full HTTP request deadline. Server values were only read, never changed.
- SQLAlchemy correctly invalidates a timed-out connection. SQLAlchemy, OS and
  configuration errors still become sanitized, retryable 503 responses with a
  request ID. A retryable label does not replay a query automatically. Pool-wait
  errors use the same honest error envelope. Unexpected errors remain sanitized.
- Live fault injection confirmed a real `TimeoutError` context, driver code 2013,
  disconnect invalidation, zero checked-out connections after failure and a new
  physical connection on the next successful request. No production error-
  handling or connection-layer change was required.

## Reproduction and measured comparisons

The temporary probe ran actual loopback Uvicorn HTTP on port 8001 with SQLAlchemy
timing/connection events. It used no credential logging, package installation or
database mutation. Before the fix:

- Serial `http://127.0.0.1:8001/api/v1/bowling?page_size=2`: 200 in 4.5269 and
  4.2740 seconds. Another initial probe observed serial 200s in 4.0400 and 3.6231.
- Two concurrent bowling requests: 200 in 5.0148 and 5.0821 seconds; their
  aggregates took 4.7080 and 4.9535 seconds. Total HTTP time can exceed five
  seconds without a socket read exceeding its limit.
- Three simultaneous requests, one `/overview` and two `/bowling?page_size=2`:
  bowling returned **503 in 5.0214 and 5.0516 seconds**, with aggregate error events
  at 5.0121 and 5.0053 seconds, driver code 2013 and disconnect=true. Overview
  returned 200 in 7.4525 seconds. Maximum pool occupancy was three, overflow zero.
- The next `/bowling?season=2026&page_size=2` returned 200 in 0.4172 seconds.
  Final pool occupancy was zero. This was a separate recovery request, not a
  retry of either failed request.

Equivalent-plan experiments were measured before selecting the fix:

- Original aggregates: 4.0775/4.3141 seconds; a flatter aggregate: 3.4386/3.3290.
  All five raw quantities matched for all 576 bowlers. The flatter plan still
  had a broad scan and insufficient timeout headroom.
- Separate sums/counts took 3.4226 and 2.6060 seconds; they offered no compelling
  reliability/latency benefit. A forced join-order candidate timed out at 5.0057
  seconds and was rejected. Bound match membership took 4.7431 seconds and was
  also not selected. No optimizer hint entered application code.
- Original aggregation split across the nineteen observed seasons took 6.0106
  seconds total, with individual queries 0.2449–0.3924 seconds. Combined raw
  results matched the original aggregate for every bowler. A flatter partitioned
  alternative took 6.1045 seconds and added no benefit; the original aggregation
  was retained to minimize changes.

After the fix, an actual HTTP probe with two serial, two concurrent and then
three concurrent bowling requests returned 200 for every request. Serial times
were 5.3300/4.9024 seconds, two-way times 5.3706/5.5646, and three-way times
6.7482/6.7716/6.9248. Its slowest bowling aggregate was **0.5374 seconds** and
there were no query errors; final checked-out connections were zero. Despite
its scratch filename `mixed-after`, this particular probe used three bowling
requests. The same mixed Overview/bowling workload was separately verified by
the live tests and actual Vite-proxy HTTP checks below.

Temporary diagnostic commands, from repository root:

```powershell
$env:PYTHONPATH=(Get-Location).Path
.\backend\.venv\Scripts\python.exe -B backend/.tmp/reliability_probe.py before
.\backend\.venv\Scripts\python.exe -B backend/.tmp/query_comparison.py
.\backend\.venv\Scripts\python.exe -B backend/.tmp/reliability_probe.py mixed-before
.\backend\.venv\Scripts\python.exe -B backend/.tmp/query_alternatives.py
.\backend\.venv\Scripts\python.exe -B backend/.tmp/partition_benchmark.py
.\backend\.venv\Scripts\python.exe -B backend/.tmp/partition_benchmark.py --flat
.\backend\.venv\Scripts\python.exe -B backend/.tmp/reliability_probe.py mixed-after
```

These commands describe execution against the code present at each measurement;
rerunning a pre-fix command against updated code does not restore the old plan.
The first scratch probe's auxiliary server-options query quoted `@@` variables
incorrectly and exited 1 after its successful HTTP checks; it was corrected to
use fixed literal expressions. The bound-membership scratch EXPLAIN also hit a
SQLAlchemy postcompile-parameter error after its timing completed. These were
diagnostic-tool errors, not hidden application/test successes or table writes.

## Focused regressions and complete test results

From repository root, with `CRICKET_RUN_LIVE_DB_TESTS` unset:

```powershell
.\backend\.venv\Scripts\python.exe -B -m unittest backend.tests.test_reliability -v
.\backend\.venv\Scripts\python.exe -B -m unittest discover -s backend/tests -v
```

Focused result: **6 passed, exit 0**, 0.105 seconds. Complete offline result:
**70 discovered: 51 passed, 19 opt-in live tests skipped; exit 0**, 0.704 seconds.
Tests protect qualification/rounding/global pagination after raw aggregation,
bound filter retention and genuine empty scopes, a middle-partition failure
with no partial success or replay, next-request recovery, sanitized pool-wait
failure, rollback/connection cleanup and unchanged finite engine configuration.
Constructed records are confined to offline tests, never runtime fallback data.

```powershell
$env:CRICKET_RUN_LIVE_DB_TESTS='1'
.\backend\.venv\Scripts\python.exe -B -m unittest backend.tests.test_reliability_live -v
.\backend\.venv\Scripts\python.exe -B -m unittest backend.tests.test_reliability_live backend.tests.test_explorers_live backend.tests.test_analytics_live backend.tests.test_live -v
```

Focused live result: **3 passed, exit 0**, 47.741 seconds. Final complete live
result: **19 passed, no skips, exit 0**, 98.751 seconds. This includes all sixteen
existing Phase 4/core/foundation live tests without weakening expectations, plus:

- Every paginated bowler was independently recomputed from preserved real
  delivery quantities and squads: all **576 players**, six pages, no omissions
  or duplicates, with all raw totals, qualifications, ratio components, rates
  and ordering matching. Final-run page request times were
  4.9322/4.7393/4.4257/4.7727/4.6985/4.6015 seconds, all HTTP 200.
- Two successive three-way mixed batches all returned 200. First batch:
  Overview 6.6765 seconds, bowling 6.0748/6.0736. Second batch:
  Overview 5.9819, bowling 5.2683/5.1869. The slowest SELECT across those batches
  was 3.4392 seconds (the measurement includes Overview). Pool occupancy returned
  to zero after each batch. The connection/read/pool settings stayed unchanged.
- One test-owned connection deliberately executes read-only `SELECT SLEEP(6)`
  through the existing five-second driver limit. In the final run, the intended
  request returned sanitized **503 in 5.0689 seconds**; the next filtered bowling
  request returned **200 in 0.3189 seconds** using a fresh physical connection.
  Driver code 2013, `TimeoutError` context and disconnect=true were confirmed.
  There was exactly one injected slow SELECT and no replay. This expected 503
  is an assertion of correct failure behavior, not an unexpected suite failure.

```powershell
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v
```

**29 original analytics tests passed, no skips, exit 0**, 4.030 seconds, including
both database consistency tests. Existing legacy assertions do not release
disputed metrics.

From `frontend/`:

```powershell
npm.cmd run typecheck
npm.cmd test
npm.cmd run build
```

TypeScript passed; **14 frontend tests passed in 6 files**, exit 0, 18.44 seconds;
the Vite 7.3.7 production build passed, transforming 2,188 modules in 3.44 seconds.
The existing Starlette/httpx TestClient deprecation warning remains. No package
or lockfile changes were made to suppress it.

## Actual Uvicorn and Vite-proxy HTTP verification

Actual startup, from repository root:

```powershell
.\backend\.venv\Scripts\python.exe -B -m uvicorn backend.app.main:create_app --factory --host 127.0.0.1 --port 8001 --no-access-log
```

Uvicorn reached application startup complete and served JSON. The existing
factory remains the correct entry point; no module-level `app` was introduced.
The alternative port avoids the earlier unrelated port-8000 reservation.
From `frontend/`, Vite used only this in-memory override:

```powershell
@'
import { createServer } from 'vite';
const server = await createServer({configFile:'vite.config.ts',server:{
  host:'127.0.0.1',port:5174,strictPort:true,
  proxy:{'/api':{target:'http://127.0.0.1:8001',changeOrigin:false}}
}});
await server.listen();
server.printUrls();
'@ | node.exe --input-type=module -
```

The following exact command used urllib to validate JSON Content-Type, parse
bodies, measure each request and assert expected statuses with a 20-second
client deadline (no retries):

```powershell
.\backend\.venv\Scripts\python.exe -B backend/.tmp/reliability_http.py
```

Result: **15 expected-status checks passed, exit 0**: fourteen HTTP 200s and one
expected validation 422; no unexpected 503.

Direct requests:

```text
http://127.0.0.1:8001/api/v1/health/live       200  0.0967 s
http://127.0.0.1:8001/api/v1/health/ready      200  0.3988 s
http://127.0.0.1:8001/api/v1/bowling?page_size=2  200  4.6758 / 4.6257 s
http://127.0.0.1:8001/api/v1/overview         200  5.4704 s
```

Actual frontend development proxy:

```text
http://127.0.0.1:5174/api/v1/health/live       200  0.0271 s
http://127.0.0.1:5174/api/v1/health/ready      200  0.0841 s
http://127.0.0.1:5174/api/v1/bowling?page_size=2  200  4.6550 / 4.6876 s
http://127.0.0.1:5174/api/v1/overview         200  5.2447 s
```

With one Overview and two bowling requests simultaneously through that proxy:

```text
http://127.0.0.1:5174/api/v1/bowling?page_size=2  200  5.7270 / 5.7273 s
http://127.0.0.1:5174/api/v1/overview         200  6.3835 s
```

Honest empty/invalid-filter checks:

```text
http://127.0.0.1:5174/api/v1/bowling?season=9999&page_size=2  200  0.0082 s
http://127.0.0.1:5174/api/v1/bowling?min_legal_balls=499     422  0.0295 s
```

The empty scope had zero items and total count; lowering qualification failed
with `INVALID_QUERY`. Readiness succeeded, while reconciliation remained
unverified. Both owned servers were stopped, and a socket check found no
listeners on 8001 or 5174. No unrelated process was terminated or saved proxy
configuration changed. No new UI or screenshots are claimed.

## Exact file changes and preservation

Modified:

```text
backend/app/repositories/analytics.py
backend/README.md
```

Created:

```text
backend/tests/test_reliability.py
backend/tests/test_reliability_live.py
docs/phase4-reliability-review.md
```

The ignored `backend/.tmp/` also contains this investigation's scratch scripts,
sanitized measurement evidence and a preservation baseline (not analytical
outputs or runtime fallback data):

```text
reliability-baseline.json
reliability_probe.py
query_comparison.py
query_alternatives.py
partition_benchmark.py
reliability_http.py
reliability-before.json
reliability-query-comparison.json
reliability-mixed-before.json
reliability-alternatives.json
reliability-partition-benchmark.json
reliability-partition-flat.json
reliability-mixed-after.json
reliability-http.json
```

Before/after file-content verification covers the 1,506 pre-existing files,
including credentials, frontend, original analytics/data/SQL/reports/tests and
API/metric policy files. It excludes Git internals, dependency environments,
caches, `backend/.tmp/` diagnostics and normal frontend `dist/` output. The
baseline is persisted on disk rather than relying on conversation state.
Final comparison: **1,504 pre-existing files unchanged, exactly the two modified
files and three additions listed above, and zero deletions**. Both tracked and
staged Git diff checks exited 0. Git status remains the original untracked
`backend/`, `docs/`, `frontend/` directories; the content-hash comparison also
covers those untracked files. Credentials, frontend sources/dependency locks,
original analytics, data, generated analytical outputs, SQL, reports, tests,
API contracts and metric policy all retain their original contents. Only normal
frontend build artifacts and the explicitly listed ignored diagnostics are
outside that comparison. No staging, commit or push occurred.

## Remaining limits and review boundary

The reproduced bowling timeout is addressed for the tested source snapshot and
bounded workloads. MySQL reads, complete bowling-source checks and existing live
regressions succeeded; this does not claim exhaustive reconciliation of every
entity/filter or arbitrary-load reliability. A much larger single season,
network outage, database unavailability or sustained load beyond the finite pool
can still return honest 503s. Total all-time latency remains around five to seven
seconds in these measurements and grows with observed seasons; the request is
not a five-second end-to-end SLA. No timeout increase or cache hides that cost.
Capacity beyond the measured bounded workloads remains unverified.

M01–M04 remain unresolved and withheld. The remaining frontend pages are not
implemented. Stop after this reliability review for the user's approval.

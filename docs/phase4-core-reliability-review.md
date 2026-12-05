# Overview and Batting timeout investigation

Date: 18 October 2026. Scope: the two core endpoint failures recorded in
`frontend/PHASE4_REPORT.md`. This follow-up preserves that historical report.
No endpoints, schemas, metric releases, frontend features, dependencies,
database objects/settings or legacy analytical outputs are added or changed.

## Evidence and causes

The paused investigation left application files unchanged. On resumption, a
SHA-256 comparison of all 1,527 baseline project files found no changes or
additions. Existing reports, actual repositories, query builders, connection
and error boundaries, settings and the two named live tests were inspected.

The earlier unmodified rerun of the two exact failing tests passed: 2 tests in
23.774 seconds. Serial HTTP requests, the original three-reader mix and bounded
three-reader repetitions also sometimes passed. The issue is intermittent;
these passing baselines were retained rather than represented as reproductions.

Both failures were reproduced before any application change, and reproduced
again on resumption using a controlled competing-read workload: three actual
HTTP requests sharing the unchanged application pool, alongside three independent
read-only repository operations sharing another unchanged pool. Each pool stays
at size 3 with zero overflow. This is six competing database reads, not a claim
that six requests can all check out the application's three connections.
Two HTTP requests go directly to Uvicorn and the third uses the Vite proxy.
Overview and Batting are exercised separately so the failing query is identifiable.

- **Overview:** its all-time phase `GROUP BY phase, phase_order` timed out.
  HTTP responses were 503 after 10.2711 and 10.2942 seconds directly, and 503
  after 10.2297 seconds through Vite. Its failed cursor executions lasted
  5.0168/5.0141/5.0138 seconds. Earlier successful statements account for the
  longer whole-request duration.
- **Batting:** its all-time appearance union, deduplicating match/innings/player
  across striker, non-striker and dismissed-player roles, timed out before a
  leaderboard was available. Direct HTTP responses were 503 after 5.1074 and
  5.1143 seconds; Vite returned 503 after 5.1043 seconds. Failed HTTP cursor
  executions lasted 5.0125/5.0035/5.0131 seconds respectively.

Both reproduced errors have sanitized code `DATA_SOURCE_UNAVAILABLE`. SQLAlchemy
events identified PyMySQL `OperationalError`, numeric driver code **2013**, a
`TimeoutError` context and `is_disconnect=True`. No SQL parameter values,
credentials or connection URLs were logged. These are separate failing SQL
operations sharing the same evidenced failure mechanism: expensive broad
aggregation exceeds the existing client's five-second wait for query results
when database reads compete. No `SLEEP`, injected fault or altered timeout was
used to obtain these before-fix HTTP failures.

`EXPLAIN FORMAT=JSON` showed full delivery scans with per-delivery match lookups
for Overview. Batting additionally materialized the appearance union and grouped
its result, with full scans for striker/non-striker branches and an existing
player-out index range for the dismissal branch. The optimizer estimated about
291,419 rows per full delivery scan. These are plan estimates, not claims about
actual execution row counts. Temporary grouping is evidenced; disk spill, lock
waits and the exact split between CPU and I/O contention were not established.

## Connection, proxy and test-isolation findings

The errors occurred inside identified cursor executions after successful pool
checkout, rather than while waiting for a connection. Both pools returned to
zero checked-out connections after each workload; failed connections were
invalidated. Direct and proxied failures have the same query, driver context
and sanitized API envelope. The Vite proxy is not the source of this reproduced
timeout. Independent repository operations also failed in the same SQL paths,
so the behavior does not depend on TestClient or an offline test fixture.

The connection layer remains unchanged: pool size 3, overflow 0, pool wait 3
seconds, connect timeout 3 seconds, socket read/write timeouts 5 seconds, recycle
300 seconds and pre-ping enabled. Each request keeps one repeatable-read
snapshot begun with `START TRANSACTION WITH CONSISTENT SNAPSHOT, READ ONLY`,
then rolls back and returns its connection. SQLAlchemy SELECT-only/non-locking
enforcement, bound parameters, hidden parameters and disabled SQL echo remain.
The existing error boundary returns honest sanitized 503s without partial data.

Read-only server metadata reported MySQL 8.0.46 and `max_execution_time=0`.
The five-second observation is a client socket limit, not a five-second server
statement deadline or whole HTTP deadline. No setting was changed. Historical
performance-schema digests were truncated and cannot reliably distinguish all
shared-CTE queries, so they were not used to attribute a specific endpoint.
The original frontend report has no detailed failed SQL trace; this report
attributes the newly reproduced failures, not unseen historical driver events.

## Targeted application fix

Only `backend/app/repositories/analytics.py` changes application behavior:

- Overview obtains selected fixture season counts, then reads phase raw totals
  separately for each observed season. The same raw totals supply seasonal runs,
  seasonal legal balls, overall runs and combined phases, removing redundant
  all-time delivery scans. Global distinct venues and squad players keep their
  original queries. Seasons with fixtures but no regulation deliveries remain
  present with zero scoring counts and undefined rates.
- Batting retains its existing deduplicated appearance union, striker sums and
  player-out dismissal sums, but executes them on disjoint observed seasons.
  `_batting_totals` extracts raw counts only. All parts are merged by the existing
  player key before identity resolution, qualification, ratios, rounding, sorting
  and pagination. Zero-ball non-striker/dismissed-player appearances remain.
- Season predicates are bound parameters added to the existing scoped population;
  match, team, represented-team, venue, date, outcome, phase and innings filters
  retain their semantics. Every part uses the caller's same connection/snapshot.
  No partial success leaves a failing request. No query is automatically retried.
- Single-innings scorecards use the existing narrow default path without requiring
  a season column. Bowling, source metadata, response models, errors, routes,
  identifier semantics and metric definitions/versions are unchanged. M01–M04
  remain withheld, including generic phase batting strike rate.

The narrowed plans use existing `idx_matches_season` and `idx_del_match` indexes.
No index was created. Fixture seasons come from real selected rows, not a
hardcoded season list. Aggregation is safe across seasons because each match
belongs to one recorded season; distinct match/innings appearances are deduplicated
within each season before adding their counts. Rates are never averaged across parts.

This trades broad query waits for more small queries. It is a reliability fix,
not a promise of faster total Batting latency. It introduces no cache, fallback,
retry, frontend timeout increase, database write or change to analytics policy.

## Before/after actual HTTP verification

Exact bases: direct `http://127.0.0.1:8001`; Vite `http://127.0.0.1:5174`.
Paths are `/api/v1/overview`, `/api/v1/batting?page_size=100` and
`/api/v1/bowling?page_size=2`. Responses were parsed as genuine JSON.

For the same six-competing-read scenario described above:

- Overview direct: **503 at 10.2711/10.2942 s → 200 at 8.2785/8.2802 s**.
  Proxy: **503 at 10.2297 s → 200 at 8.0805 s**.
- Batting direct: **503 at 5.1074/5.1143 s → 200 at 25.1926/25.6389 s**.
  Proxy: **503 at 5.1043 s → 200 at 25.6415 s**.
- All six independent repository operations also succeeded after the fix.
  Both pools returned all connections. No query error occurred; the longest
  successful individual cursor execution was **0.9966 s** in this HTTP probe.

Serial requests after the fix, each HTTP 200:

- Overview: direct **3.7299 s**, proxy **4.0883 s**.
- Batting: direct **12.3076 s**, proxy **11.7649 s**.
- Bowling: direct **4.3601 s**, proxy **4.3712 s**.

Mixed three-request checks after the fix, each HTTP 200:

- Overview plus two Bowling requests, direct:
  **4.2654 / 4.9200 / 5.1112 s**; proxy:
  **4.4815 / 5.3196 / 5.3181 s**.
- Overview plus Batting plus Bowling, direct:
  **4.2035 / 12.4097 / 4.7920 s**; proxy:
  **4.1775 / 12.6070 / 5.0727 s**.

These are individual bounded observations, not percentile/SLA or heavy-load
validation. Bowling implementation was not changed. The earlier unmodified
serial probe also returned 200: Overview direct/proxy 7.2978/5.6271 s,
Batting 7.0203/6.1475 s and Bowling 4.5798/4.5884 s. Thus Batting's total
latency increased while per-query timeout headroom improved.

## Regression tests and commands

From the repository root unless specified otherwise:

```powershell
.\backend\.venv\Scripts\python.exe -B -m unittest backend.tests.test_core_reliability backend.tests.test_reliability -v
$env:CRICKET_RUN_LIVE_DB_TESTS='0'
.\backend\.venv\Scripts\python.exe -B -m unittest discover -s backend/tests -v
$env:CRICKET_RUN_LIVE_DB_TESTS='1'
.\backend\.venv\Scripts\python.exe -B -m unittest backend.tests.test_core_reliability_live backend.tests.test_reliability_live.LiveReliabilityTests.test_repeated_mixed_reads_succeed_with_existing_pool_and_timeouts backend.tests.test_analytics_live -v
.\backend\.venv\Scripts\python.exe -B -m unittest backend.tests.test_core_reliability_live backend.tests.test_reliability_live backend.tests.test_explorers_live backend.tests.test_analytics_live backend.tests.test_live -v
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v
```

From `frontend/`, using installed dependencies:

```powershell
npm.cmd run typecheck
npm.cmd test
npm.cmd run build
```

Focused offline: **13 passed**, exit 0, 0.250 s. The initial run had one new
test-only placeholder-format assumption fail (12 passed, 1 failed). That check
was corrected to compile the intended MySQL `pyformat` dialect; application
behavior was not changed to satisfy that assertion.

Complete offline: **79 discovered, 58 passed, 21 opt-in live tests skipped**,
exit 0, 0.845 s. This offline result does not establish database integration.

Focused live: **7 passed**, no skips, exit 0, **78.448 s**. This includes the two
previously failing tests without weakened assertions, Overview seasonal/phase
reconciliation, Batting/Bowling approved counts/rates, combined filters, empty
scopes, phase withholding, the new contention regression and disconnect recovery.
The new six-reader test compared every HTTP/repository result for identical data;
its maximum individual query was 1.0477 s. Intentional read-only fault injection
returned Overview 503 at 5.0414 s then 200 at 0.2427 s, and Batting 503 at
5.0651 s then 200 at 0.7738 s. Each used a fresh physical connection after
invalidation, with no replay. These deliberately injected 503s are expected
and distinct from the pre-fix unexpected aggregate failures.

Complete live: **21 passed, no skips, exit 0, 145.704 s**. All existing 19 live
tests and both new core reliability tests passed. In this full run the new
competing-read test returned Overview 200 at 8.1254/8.1559/8.1570 s and Batting
200 at 25.3961/25.4026/25.4074 s, with a maximum individual query of 1.0116 s.
The existing original mixed test returned Overview 200 at 4.3230/4.1913 s and
all four Bowling requests returned 200 at 5.1994/5.1980/5.0568/5.0558 s.
All 576 bowlers reconciled across six pages, each 200, at
4.7802/4.6346/4.6364/4.8231/4.2510/4.7046 s. Live foundation, explorer,
super-over/non-striker scorecard, seasonal/phase and core regression checks
passed without weakening or removing existing assertions.

The full run's deliberate disconnect tests returned expected 503s at 5.0485 s
(Overview), 5.0629 s (Batting), and 5.0410 s (Bowling), followed by fresh-request
200s at 0.2609/0.8141/0.4104 s respectively, without replay. These expected fault
responses are not unresolved aggregate failures.

Frontend: **all 45 tests passed in 14 files**, exit 0, Vitest duration **31.99 s**.
TypeScript `tsc --noEmit` passed, exit 0. Production build passed, exit 0, with
2,196 transformed modules in **4.17 s**. Artifacts: CSS 35.39 kB, framework
50.95 kB, application 291.32 kB, charts 385.03 kB. No dependency installation,
frontend source change or redesign was needed.

Original analytics: **all 29 passed, no skips, exit 0, 4.064 s**, including
`DatabaseConsistency.test_db_aggregates_match_csv` and
`DatabaseConsistency.test_fact_counts_match_csv`. Their success does not
certify disputed legacy metrics for web publication. No requested suite was
blocked or unable to run.

## Reproducible local HTTP/client commands

The instrumented HTTP probe creates the actual existing `create_app(database)`
application and runs it using `uvicorn.Server` on 127.0.0.1:8001, with sanitized
SQLAlchemy events and no access log. Its fixed workloads and EXPLAIN queries are
read-only; finally it shuts down its own server and saves JSON under `.tmp/`.
The baseline calls occurred before editing application code; rerunning a
`before` label against the fixed checkout would test the current implementation,
not restore the old source. Saved baseline source and logs remain as evidence.

```powershell
$env:PYTHONPATH='.'
.\backend\.venv\Scripts\python.exe -B backend/.tmp/core_reliability_probe.py competing-before > backend/.tmp/core-probe-resumed-before.log
.\backend\.venv\Scripts\python.exe -B backend/.tmp/core_reliability_probe.py competing-after > backend/.tmp/core-probe-competing-after.log
.\backend\.venv\Scripts\python.exe -B backend/.tmp/core_reliability_probe.py after > backend/.tmp/core-probe-after.log
```

The unchanged Vite configuration was loaded from `frontend/` with an in-memory
port/proxy override, preserving the saved 5173-to-8000 development configuration:

```powershell
@'
import { createServer } from 'vite';
const server=await createServer({configFile:'vite.config.ts',server:{host:'127.0.0.1',port:5174,strictPort:true,proxy:{'/api':{target:'http://127.0.0.1:8001',changeOrigin:false}}}});
await server.listen();server.printUrls();
'@ | node.exe --input-type=module -
```

After the probe and full test suites completed, a separate genuine ASGI startup
and actual frontend-client verification used these commands:

```powershell
# Repository root, using the existing factory entry point:
.\backend\.venv\Scripts\python.exe -B -m uvicorn backend.app.main:create_app --factory --host 127.0.0.1 --port 8001 --no-access-log
# frontend/, with the Vite proxy still running:
node.exe .tmp/core-client-check.mjs
```

The diagnostic transpiles the actual installed TypeScript client and uses its
existing twenty-second timeout, response parsing and contract guards. It supplies
no data fixture/fallback. **Three requests passed, exit 0**, all HTTP 200:

- `http://127.0.0.1:5174/api/v1/overview`: **3.9720 s**.
- `http://127.0.0.1:5174/api/v1/batting?page_size=100`: **11.6618 s**.
- `http://127.0.0.1:5174/api/v1/bowling?page_size=2`: **4.3977 s**.

These three fetch durations measure response availability; JSON parsing and
contract validation also completed successfully. The ASGI factory starts
successfully without changing its object name or package structure.

## Changed files and preservation

Modified: `backend/app/repositories/analytics.py`.

Created: `backend/tests/test_core_reliability.py`,
`backend/tests/test_core_reliability_live.py`, and this report.

The seven new offline tests cover raw-count combination, global distinct counts,
fixture-only seasons, minimum thresholds, final pagination, zero-ball appearances,
bound filter retention, M03 withholding, both routes failing closed mid-part,
independent-request recovery, empty scopes and narrow scorecard reuse. The two
opt-in live tests cover reproduced competing reads and real disconnect recovery.
Existing frontend and original analytics tests are preserved.

Ignored diagnostics are under `backend/.tmp/`: the existing
`core_reliability_probe.py` gains a `competing-after` mode; the resumed before log,
after logs/JSON, test logs, pre-fix source copy and textual diff retain evidence.
The before probe reused `core-reliability-competing-before.json`; the original
paused reproduction remains in `core-probe-competing-before.log` and the resumed
run in `core-probe-resumed-before.log`. Secrets are excluded from all probe output.
External preservation baseline: `core-reliability-resumed-baseline.json` in this
chat's visualization directory. Generated frontend `dist/` is ordinary build
output, not regenerated cricket analytics.

Additional ignored frontend diagnostics are `.tmp/core-client-check.mjs`,
`.tmp/core-client-results.json`, `.tmp/core-typecheck.log`, `.tmp/core-tests.log`
and `.tmp/core-build.log`. Backend test logs are `.tmp/core-focused-offline.log`,
`.tmp/core-all-offline.log`, `.tmp/core-focused-live.log`, `.tmp/core-all-live.log`
and `.tmp/core-original-analytics.log`; source/diff evidence is
`.tmp/analytics-before-core-fix.py` and `.tmp/core-query-fix.diff`. HTTP evidence
uses `.tmp/core-probe-{resumed-before,competing-after,after}.log` and
`.tmp/core-reliability-{competing-before,competing-after,after}.json`.

Final SHA-256 comparison: **1,526 pre-existing files unchanged, exactly one
pre-existing application file modified, three files created, zero deletions**.
This covers untracked project contents as well as tracked originals, including
credentials, frontend source/light theme, backend settings/schemas/locks, metric
policy, database schema SQL, legacy analytics, data, reports, visualizations and
original tests. Git tracked and staged diff checks both passed; status retains
the original untracked `backend/`, `docs/`, `frontend/` directories. Exclusions
are Git internals, dependency environments, caches, `.tmp/` diagnostics and normal
frontend `dist/` build output. No packages were installed and no pipeline/output
regeneration or table modification occurred.

Owned Uvicorn/Vite processes were stopped after verification; no listener remained
on ports 8001 or 5174. No unrelated process was terminated. No files were staged,
committed or pushed.

## Remaining limitations

Six competing Batting reads succeed at the backend but took about 25 seconds.
That exceeds the existing frontend client's 20-second request deadline. The UI
can therefore still report an honest request timeout under this contention.
The frontend limit was not changed, and this report does not claim end-to-end
success for that six-reader load. Serial and tested mixed-three requests were
below the client deadline. More traffic can also reach the deliberately bounded
pool-wait limit. No production load/concurrency capacity or tail latency SLA is
certified. Query partitioning does not eliminate resource limits as data grows.

Full database reconciliation remains incomplete; a successful live query or
regression suite does not release disputed metrics. No other endpoint's broader
performance is certified by this targeted fix. The existing Starlette/httpx
TestClient deprecation warning remains; no dependency migration was made.

Stop after this reliability fix and verification for review. No next phase,
feature work, release, staging, commit or push is authorized by this report.

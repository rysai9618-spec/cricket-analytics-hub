# Batting performance investigation and proposed next action

Date: 18 October 2026. This follows `phase4-core-reliability-review.md` and
preserves its historical results. **No application optimization is installed.**
The application, existing tests, SQL schema, database indexes/settings, API
contracts, metric policy, credentials, frontend/light theme and legacy analytics
remain unchanged. Only disposable read-only diagnostics and this report are added.

## Scope and method

Reviewed the previous reliability/frontend reports, saved SQL/HTTP timings,
actual Batting repository and router, database connection lifecycle, original
failing live tests and their current regressions. The current implementation
uses one consistent read-only snapshot and nineteen observed fixture seasons
for the full recorded career scope. Within each season it separately calculates
crease appearances, striker statistics and player-out dismissals, then merges
raw totals before qualification, rates, rounding, stable sorting and pagination.

The main comparison repeats exactly the earlier six-competing-read arrangement:
three requests to `/api/v1/batting?page_size=100`, plus three independent Batting
repository reads. Two HTTP requests use `http://127.0.0.1:8001` directly and one
uses the existing Vite proxy at `http://127.0.0.1:5174`. Each of the two unchanged
database pools has size 3, overflow 0 and a three-second pool wait. Each reader
keeps its own repeatable-read, read-only snapshot. A six-party barrier starts the
work together. The HTTP diagnostic permits 60 seconds solely to observe an
eventual server response; the application's five-second database read limit and
the real frontend client's twenty-second deadline are unchanged.

This is **six competing reads, not six HTTP requests sharing one pool**. A
separate supplementary test of the latter is explicitly distinguished below.
After each main round one serial proxied request is measured separately.
All query alternatives run only inside disposable diagnostic processes, by
substituting an experimental repository in memory. No production source or
existing endpoint registration is edited. The normal application always loads
the approved repository. The harness saves sanitized query-stage durations,
Select-call durations/result sizes, acquisition/start durations, status codes,
result hashes and read-only EXPLAIN plans. It never supplies mock/fallback data.

## Dominant stages and connection findings

The earlier saved six-reader trace already showed roughly 14.4–14.9 seconds
in appearances, 6.2–6.6 seconds in striker sums and 3.6–4.0 seconds in dismissals
per request. The fresh application baseline reproduced this distribution.
For one actual direct request (26.2065 seconds end to end):

- Appearance union/count: **19 queries, 15.0059 s**, **58.15%** of cursor time.
- Striker sums: **19 queries, 6.6486 s**, **25.76%**.
- Dismissal sums: **19 queries, 3.8741 s**, **15.01%**.
- Squad match counts: **0.1771 s**; identities: **0.0922 s**.
- Remaining SELECT/transaction time: approximately **0.0094 s**.

The other two HTTP readers show the same distribution: appearances
14.9471/15.0081 s, striker sums 6.6769/6.6625 s and dismissals 3.8268/3.8403 s.
Total cursor time is 25.6564–25.8073 s per HTTP reader. Acquisition plus transaction
start is **0.0566–0.2115 s** across the six readers. Select-call time, which also
includes SQL compilation and mapping/result collection, is only slightly above
cursor time: for the first direct request appearance calls total 15.0177 s
versus 15.0059 s in the cursor. Database work dominates, rather than mapping,
JSON serialization, frontend rendering or connection waiting in this workload.

The appearance query has three role branches, each revisiting the season's
delivery population, then materializes/deduplicates match/innings/player and
counts innings by player. Two further queries revisit that same population for
striker and dismissal sums. Thus there are **57 delivery-aggregate statements**
and five logical delivery references per season, before small identity/squad/
source queries. This is repeated aggregation over real facts, not 57 full
all-time scans. Each statement remains season-bounded.

Read-only optimizer plans show existing `idx_matches_season` and `idx_del_match`
access. The sampled appearance plan has three `ref` accesses to deliveries via
`idx_del_match` and four temporary/materialization nodes. This establishes
repeated lookups and grouping; it does not establish disk spilling. Existing
delivery indexes include single-column match, batter, non-striker, player-out,
phase and team keys, batter/phase and bowler/phase keys, and unique
`(match_id, innings_no, delivery_seq)`. The match index does not cover the
appearance query's three player IDs and super-over flag together.

Both pools return to zero checked-out connections. The normal six-reader
baseline has no SQL errors and a maximum successful individual query of
**1.3377 s**. Its slowdown is cumulative query time, not a new five-second
statement failure or a connection leak. Later observations varied substantially;
CPU-versus-I/O attribution and the source of host/server variation were not
isolated. These are measured bounded observations, not percentile/SLA estimates.

## Same-workload measurements and alternatives

Numbers below list the **two direct HTTP requests, proxied HTTP request, then
the three independent reads**. Independent results have completion status rather
than an HTTP code. Every initial-round HTTP result was 200, every independent
read completed, and all six complete response `data` objects matched. Their
cross-variant hashes also match the unchanged baseline, including metric states
and pagination. The first page contains genuine API data, not a saved-artifact
fallback. Serial measurements are separately stated and do not replace the
six-reader measurements.

1. **Unchanged application baseline:** HTTP **26.2065 / 26.1891 / 26.2020 s**;
   independent **26.0720 / 26.0629 / 25.9165 s**. Serial proxy **12.1024 s**.
   All exceed twenty seconds under the six-reader arrangement.
2. **Earlier per-role DISTINCT:** HTTP **28.8545 / 28.8394 / 28.8641 s**;
   independent **28.8244 / 28.4010 / 28.7299 s**. Serial **13.7749 s**.
   Adds per-role deduplication before the existing union. It was slower and is
   rejected; adding grouping does not automatically reduce execution cost.
3. **Combined, pre-aggregated role query:** HTTP **20.6086 / 20.6154 / 20.6247 s**;
   independent **20.6038 / 20.4747 / 20.5953 s**. Serial **9.7982 s**.
   Emits striker-owned runs/balls/boundaries/dots, non-striker appearances, and
   player-out-owned dismissals into `UNION ALL`, groups by match/innings/player,
   then counts/sums players. Reduces 57 delivery statements to 19 and delivery
   references from five to three per season. Initial HTTP improvement is about
   **21%**, but all three still miss twenty seconds. The sampled plan has seven
   temporary/materialization nodes and three existing match-index accesses;
   fewer statements do not guarantee sufficient execution headroom.
4. **Single-scan JSON_TABLE role expansion:** HTTP **28.2721 / 28.3048 / 28.3235 s**;
   independent **27.7841 / 28.1561 / 28.2575 s**. Serial **18.9065 s**.
   Expands roles from each delivery using MySQL 8 ordinality and conditional
   sums. It was slower despite one delivery reference, adds dialect/null/cast
   complexity and is rejected. No benefit is established by scan count alone.
5. **Combined roles without early branch grouping:** HTTP
   **24.4938 / 24.4846 / 24.5052 s**; independent
   **23.9222 / 24.3137 / 24.3790 s**. Serial **11.3220 s**.
   More raw role rows reach the common grouping stage; measured latency is worse
   than the pre-aggregated combination. Rejected as the preferred candidate.

**The best prototype did not remain reliable.** In its separately recorded
repeat, direct HTTP requests returned **503 at 20.8412 and 20.8654 s** and the
proxied request eventually returned **200 at 50.6959 s**. All three independent
reads failed. Sanitized event records identify driver **2013**, disconnect
invalidation and OperationalError; the saved trace identifies a timed-out read.
Whole-request durations include earlier successful season statements, rather
than implying the socket read limit was increased. The failed run is retained,
not discarded or retried into a success claim. Consequently the initial ~21%
improvement is not a reliable capacity claim and the prototype is not installed.

For correctness exploration, the combined prototype's raw seven count fields
were compared with the existing implementation inside the same read-only
snapshot for each selected population: **45 comparisons / 3,600 player aggregate
records matched**, 25.915 s. Coverage includes all nineteen individual seasons,
multi-season death/second-innings filters, a genuine represented team, combined
team/venue/date filters, ties, no-results, empty scopes, and observed super-over,
retired-player, non-striker-dismissal and illegal-delivery match populations.
This supports count equivalence in those populations; it is not exhaustive
verification of every possible source anomaly or a replacement for permanent
regression tests before an approved implementation.

## Separate six-HTTP/single-pool check

Six HTTP requests sent to the **one existing three-connection application pool**
produce a different limitation. Three return sanitized
`DATA_SOURCE_UNAVAILABLE` **503 at 3.6426/3.6632/3.6654 s**. The database context
records SQLAlchemy pool `TimeoutError` after **3.0075/3.0075/3.0080 s**, before
transaction start/query execution for those readers. These are pool-wait errors,
not driver 2013 query timeouts. The other three returned 200 at
50.7467/51.0384/51.5863 s in that supplementary run. Its following serial request
took 31.6859 s. The pool returned to zero checked-out connections.

These slower later timings are retained as variability evidence. They are not
used as the like-for-like baseline for a claimed prototype speedup. The two
diagnostic processes' log start/end timestamps do not overlap. A single later
process CPU sample cannot identify the resource responsible for this variation.
This supplementary workload must not be conflated with the six-reader/two-pool
comparison. Increasing the pool or timeout is neither performed nor justified
as a fix here; extra concurrent expensive queries can worsen SQL contention.

## Smallest supported proposal and correctness/operational risks

The one-line early-DISTINCT idea is not beneficial. The smallest measured
code-only improvement is to replace only `_batting_totals` with the pre-aggregated
combined-role SELECT, preserving the season loop, snapshot, identities, squad
counts, qualification, rates and pagination. However, its initial result still
misses the UI deadline and its repeat introduces query-timeout failures.
**Recommendation: do not merge that prototype or any measured alternative now.**

Its correctness risk would be **moderate**: the field-ownership and common
match/innings grouping must prevent double-counting a player appearing in several
roles, retain zero-ball/dismissed-only appearances, keep retired dismissals at
zero and preserve phase/represented-team/innings populations. Real-source raw
comparison passed, but an approved implementation would still need permanent
fixtures for overlapping roles, duplicate deliveries, source nulls, no-balls,
zero denominators, qualification after complete seasonal merging, middle-part
failure/no partial response, recovery and narrow scorecard reuse. Operational
risk is already evidenced by the failed repeat. No metric formula or M01–M04
release should change during any implementation.

**Proposed next action:** first establish a controlled benchmark environment and
capture MySQL wait/resource telemetry during the workload to explain the observed
cross-run variability. Then, **with separate approval**, benchmark an additional
covering appearance index on a disposable database copy, leaving the current
database unchanged. A candidate to assess is a non-unique index over
`(match_id, is_super_over, innings_no, batter_id, non_striker_id, player_out_id)`.
It could allow the dominant role-appearance reads to obtain their needed values
from a narrower secondary index instead of repeatedly fetching fact rows. This
is an indexing hypothesis, not a verified speedup or approved migration. It does
not cover every phase/team-filtered case or the striker/dismissal aggregates.

An index alone has low direct metric-correctness risk but **moderate operational
risk**: storage/build cost, locking/DDL behavior, load/write maintenance and
optimizer plan changes for other reads must be measured. Existing constraints
must remain intact. No exact latency benefit or index size is claimed without
a controlled clone benchmark. Retain the current partitioned application while
that is reviewed; require repeatable completion with margin below twenty seconds,
all genuine data comparisons and unchanged five-second read limits before
considering a production change. No DDL, index creation, server tuning, cache,
automatic retry or timeout increase was performed in this investigation.
An index improvement for the two-pool workload would not automatically resolve
six HTTP readers waiting on the single three-connection pool's three-second
checkout limit; that capacity question must remain separate.

## Regression verification

From repository root, using the existing isolated environments:

```powershell
$env:CRICKET_RUN_LIVE_DB_TESTS='0'
.\backend\.venv\Scripts\python.exe -B -m unittest discover -s backend/tests -v
$env:CRICKET_RUN_LIVE_DB_TESTS='1'
.\backend\.venv\Scripts\python.exe -B -m unittest backend.tests.test_core_reliability_live backend.tests.test_reliability_live backend.tests.test_explorers_live backend.tests.test_analytics_live backend.tests.test_live -v
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v
```

Offline backend: **79 discovered, 58 passed and 21 opt-in live tests skipped**,
exit 0, **4.862 s**. Offline success is not live integration verification.

Live MySQL: **21 ran, 20 passed, 1 failed, no skips**, exit 1, **301.084 s**.
The failure is
`LiveCoreReliabilityTests.test_competing_overview_and_batting_reads_succeed_with_existing_limits`:
`/api/v1/batting?page_size=100` returned **503 after 44.0292 s** instead of 200.
This is an **unchanged application** regression run, not a prototype test.
That assertion does not emit detailed SQL/driver error evidence; no specific
failed cursor or driver code is invented for this test failure. The suite was
not rerun until green. Therefore the earlier report's successful live run cannot
be generalized to stable performance now; the issue remains unresolved.

The standalone saved-metric Batting/Bowling reconciliation, independent combined
filters, empty-scope/withholding checks and Overview reconciliation passed.
All eight explorer live tests and four foundation live tests passed. The
separate original mixed Overview/Bowling check passed, but at slower timings:
Overview 200 at 12.6938/12.5672 s; Bowling 200 at
14.3606/14.3414/14.8069/14.8036 s. All-bowler source checks returned six 200s and
verified 576 players. Deliberate disconnect/recovery tests passed for all three
core routes; their expected fault-injected 503s are distinct from the unexpected
Batting failure. The test suite itself changes no tables or source outputs.

From `frontend/`:

```powershell
npm.cmd run typecheck
npm.cmd test
npm.cmd run build
```

TypeScript check: **passed, exit 0**. Production build was run separately after
the default test command failed: **passed, exit 0**, 2,196 modules transformed,
Vite reports **1m 1s**. Build output sizes remain CSS 35.39 kB, framework 50.95 kB,
application 291.32 kB and charts 385.03 kB.

Default frontend test run: **45 executed, 38 passed, 7 failed**, 9 files passed
and 5 files failed, exit 1, **59.86 s**. Six tests hit their unchanged 5,000 ms
test deadline: API error/retry (`App.test.tsx`), mobile navigation
(`navigation.test.tsx`), match navigation (`MatchExplorer.test.tsx`), player
search and comparison (`PlayerExplorer.test.tsx`), and team season comparison
(`TeamAnalytics.test.tsx`). The seventh is the subsequent player profile test:
its expected API options were `{}`, but the recorded last call included
`phase: ['death']`. A causal relationship to the earlier timed-out test is not
established; no frontend source or assertion was changed to resolve it here.

One diagnostic frontend run reduced worker concurrency without changing source,
assertions or timeouts:

```powershell
npm.cmd test -- --maxWorkers=1
```

It also failed: **42 passed, 3 failed out of 45**, 13 files passed and one failed,
exit 1, **85.10 s**. All three failures were unchanged 5,000 ms timeouts in
`PlayerExplorer.test.tsx` (search, comparison and profile recovery). This reduces
but does not eliminate the observed failures, so runner contention alone is not
proven as their complete cause. The separate production build overlapped the
start of this single-worker diagnostic; it is not a fully isolated timing test.
The original default failures remain the headline frontend result. No timeout
increase or further rerun to obtain a green result was made. The unchanged
frontend regressions are a remaining limitation, not claimed fixed by this
Batting investigation.

Original analytics: **all 29 passed, no skips, exit 0, 14.311 s**, including both
database consistency checks. No requested suite was blocked or omitted.
Overall verification is **not clean**: the live Batting workload and frontend
tests still fail. No performance fix or release readiness is claimed.

No permanent tests are added because no application optimization is installed.
Existing assertions are neither removed nor weakened; prototype checks remain
isolated diagnostics rather than a runtime data source.

Profiling commands, from root with the existing Vite proxy running on 5174:

```powershell
$env:PYTHONPATH='.'
.\backend\.venv\Scripts\python.exe -B backend/.tmp/batting_performance_probe.py baseline
.\backend\.venv\Scripts\python.exe -B backend/.tmp/batting_performance_probe.py distinct
.\backend\.venv\Scripts\python.exe -B backend/.tmp/batting_performance_probe.py combined
.\backend\.venv\Scripts\python.exe -B backend/.tmp/batting_performance_probe.py expand
.\backend\.venv\Scripts\python.exe -B backend/.tmp/batting_performance_probe.py flat
.\backend\.venv\Scripts\python.exe -B backend/.tmp/batting_candidate_equivalence.py combined
.\backend\.venv\Scripts\python.exe -B backend/.tmp/batting_performance_probe.py baseline pool
.\backend\.venv\Scripts\python.exe -B backend/.tmp/batting_performance_probe.py combined repeat
```

Each command's stdout/stderr was redirected to its corresponding `.log` file
listed below; each probe also writes JSON in `finally`. The combined repeat
exited 1 because of the observed query failures. Other initial workload commands
and the raw-equivalence diagnostic exited 0. The supplementary pool workload
command exits 0 after recording expected and successful HTTP statuses; that
exit code does not turn its three 503s into successful requests.

The Vite proxy used the installed configuration with an in-memory port/target
override only (no configuration file change):

```powershell
@'
import { createServer } from 'vite';
const server=await createServer({configFile:'vite.config.ts',server:{host:'127.0.0.1',port:5174,strictPort:true,proxy:{'/api':{target:'http://127.0.0.1:8001',changeOrigin:false}}}});
await server.listen();server.printUrls();
'@ | node.exe --input-type=module -
```

## Artifacts and preservation

Only this report is a new non-ignored repository file. New ignored diagnostics:

- `backend/.tmp/batting_performance_probe.py` and
  `backend/.tmp/batting_candidate_equivalence.py`.
- `backend/.tmp/batting-profile-{baseline,distinct,combined,expand,flat}.json`
  and corresponding `.log` files.
- `backend/.tmp/batting-profile-baseline-pool.{json,log}` and
  `backend/.tmp/batting-profile-combined-repeat.{json,log}`.
- `backend/.tmp/batting-equivalence-combined.{json,log}` and
  `backend/.tmp/batting-index-observations.json`.
- Regression logs named `batting-investigation-*` under backend/frontend `.tmp/`.

The index metadata was read from `information_schema.STATISTICS` using bound
schema/table parameters. EXPLAIN diagnoses fixed SELECTs only. No parameter
values, credential strings or connection URLs are published in this report.
An unsuccessful diagnostic repeat left a raw driver/SQL traceback in its local
log with SQL parameters hidden; only sanitized numeric/type evidence is reported.
These diagnostics are never imported by the ordinary backend or frontend build.

A SHA-256 baseline of all 1,530 pre-existing project files is saved externally
as `batting-performance-baseline.json` in this chat's visualization directory.
Final comparison: **all 1,530 pre-existing project files unchanged, zero modified
or deleted files; only this report created** outside ignored diagnostics/build
outputs. Git tracked/staged diff checks passed; status retains the existing
untracked backend/docs/frontend directories. Hash coverage includes those
untracked project contents, credentials, policy, all application/test source,
dependency manifests/locks, legacy analytics, data, SQL, reports and analytical
outputs. Exclusions are Git internals, dependency environments, caches, `.tmp/`
diagnostics and normal frontend `dist/` build output. No packages were installed.

All owned profiler/Uvicorn/Vite processes were closed, with no listeners remaining
on 8001 or 5174. No unrelated process was terminated. Nothing was staged, committed
or pushed.

Stop after this report and proposed next action. No optimization installation,
database modification, new feature, release, commit or push begins automatically.

# Phase 4 frontend completion and verification

Date: 18 October 2026. Scope: remaining frontend pages only, using the approved
existing API. Frontend implementation is complete for review. No API extension
was needed. **The live backend regression run was not entirely green: 17 passed,
2 failed with existing core-route HTTP 503s**, detailed below. These failures
were not hidden, retried into success or fixed by changing backend code.

## Implemented pages and interactions

- Player Explorer (`/players`, `/players/:personId`): literal submitted
  name/variant search, server pagination, recorded-player links, filtered
  batting/bowling totals, season charts/tables and phase records. Select two
  distinct players to use the existing comparison endpoint in requested order.
  The comparison replaces the directory and receives keyboard focus; removing
  one selection returns to search. Represented-team, opponent, phase and innings
  controls apply to profiles/comparisons, not the fixture-only directory.
- Team Analytics (`/teams`): supported count sorting and pagination, factual
  outcome/scoring rows, two franchise profiles, season records, recorded-role
  counts and batting/bowling phase charts. The same franchise can be compared
  across two explicit seasons. Season A/B deliberately replaces only the shared
  season dimension for that profile; all other shared filters remain. Profile
  snapshots are independent and their source notes remain separate.
- Venue Analytics (`/venues`): match counts, first-innings means and pooled
  scoring, supported sorting/pagination and selected-ground season/phase views.
  Below-threshold rates remain unavailable; counts remain visible. No reference
  population numbers, index, classification or chasing-win percentage is shown.
- Match Explorer (`/matches`, `/matches/:matchId`): common fixture filters,
  server pagination/date ordering and recorded detail links. Full-match detail
  accepts no analytics filters and explains that distinction. Toss/source nulls,
  recorded outcomes and methods are retained, regulation and super-over innings
  are separate, and scorecard players link to their registry profiles. Awards,
  dismissal descriptions and missing innings are not inferred.
- Insights & Methodology (`/insights`): backend observations for shared filters,
  the global metric-definition register, sample/population/version notes and all
  four unresolved issue notices. Global methodology is requested without filter
  parameters. Candidate formulas are not published as verified. Shared disputed
  metric IDs also suppress a mislabeled narrative or definition defensively.

Existing Overview/Batting/Bowling routes and integrations remain. New navigation
uses the existing desktop sidebar/mobile dialog and preserves common URL filters.
Native labels, active links, main-content focus, accessible table scroll regions,
chart-data disclosures, visible focus and responsive layouts are retained.
Common light-theme variables and the opt-in dark palette remain; new styles use
the same semantic surfaces, text, borders and cricket-green accents.

All displayed statistics originate in API responses. The frontend calculates no
new cricket metrics, replaces no null with zero, and never imports test fixtures
or saved analytical outputs at runtime. Loading, source error, retry, empty and
minimum-sample states are explicit. The existing cancellation/stale-response
handling and twenty-second analytics request limit are unchanged; no automatic
retry, cache or timeout increase was added. M01–M04 values remain withheld,
including generic batting strike rate in every phase presentation. Advanced
consistency/contribution and other unreleased outcome rates remain unavailable.

## Existing endpoints used

All paths below have prefix `/api/v1`:

```text
GET /health/ready
GET /filters
GET /players                    MatchScope, q, page/page_size, name order
GET /players/{person_id}        MatchScope + PlayerOptions
GET /players/compare            two repeated person_id + identical profile scope
GET /teams                     MatchScope, supported count sort/order/pagination
GET /teams/{team_id}            MatchScope + optional opponent_id
GET /venues                    MatchScope, supported scoring sort/order/pagination
GET /venues/{venue_id}          MatchScope
GET /matches                   MatchScope, date order/pagination
GET /matches/{match_id}         no analytics query parameters
GET /insights                  MatchScope
GET /methodology               no query parameters
```

Existing core pages also retain `/overview`, `/batting` and `/bowling`. Player
identities are API-supplied Cricsheet registry IDs; franchise/venue numeric keys
and season options come from the filter API. No required endpoint or contracted
field was found missing. Existing explicit unavailable fields remain unavailable.

## Exact changed files

Modified (9):

```text
frontend/README.md
frontend/src/App.tsx
frontend/src/App.test.tsx
frontend/src/api/client.ts
frontend/src/api/types.ts
frontend/src/components/SourceNote.tsx
frontend/src/lib/metrics.ts
frontend/src/styles.css
frontend/src/test/setup.ts
```

Created (18, including this report):

```text
frontend/PHASE4_REPORT.md
frontend/src/api/explorers.test.ts
frontend/src/components/ExplorerParts.tsx
frontend/src/hooks/useScopedPage.ts
frontend/src/lib/matches.ts
frontend/src/navigation.test.tsx
frontend/src/pages/ExplorerStates.test.tsx
frontend/src/pages/Insights.tsx
frontend/src/pages/Insights.test.tsx
frontend/src/pages/MatchExplorer.tsx
frontend/src/pages/MatchExplorer.test.tsx
frontend/src/pages/PlayerExplorer.tsx
frontend/src/pages/PlayerExplorer.test.tsx
frontend/src/pages/TeamAnalytics.tsx
frontend/src/pages/TeamAnalytics.test.tsx
frontend/src/pages/VenueAnalytics.tsx
frontend/src/pages/VenueAnalytics.test.tsx
frontend/src/test/explorerFixtures.ts
```

`SourceNote` now distinguishes MySQL records, match populations and the global
policy register, and discloses actual source warnings/unknown refresh times.
The existing navigation test now expects implemented links. Other existing
assertions remain intact. The test setup supplies dimensions only to Recharts
containers because JSDOM has no layout; real SVGs render in tests without hiding
console warnings. Hooks/formatters are separate from component modules for Fast
Refresh. Constructed fixture data exists only under tests and is not bundled
into runtime pages.

Ignored diagnostics under `frontend/.tmp/` are `live-contract-check.mjs` and
`live-contract-results.json`. The preservation baseline is retained outside the
repository/frontend serving root as `phase4-frontend-preservation-baseline.json`
in this chat's visualization directory. Normal `dist/` output was rebuilt.
A mobile screenshot was saved outside the repository at:

```text
C:/Users/SAI MANISH VARSHAN/.codex/visualizations/2026/10/18/01a14dca-9c8c-79e0-bc81-6f016c7caeda/phase4-match-mobile.png
```

## Frontend test and build commands

From `frontend/`:

```powershell
npm.cmd run typecheck
npm.cmd test
npm.cmd run build
```

Final results: TypeScript passed; **45 tests passed in 14 files**, exit 0;
production build passed with Vite 7.3.7 and **2,196 transformed modules**, exit 0.
The additional helper modules account for the increase from the earlier 2,194
module builds. Final test duration was 27.20 seconds and Vite build time was
4.88 seconds. Artifacts: CSS 35.39 kB, framework 50.95 kB, application 291.32 kB,
charts 385.03 kB. No packages were installed and manifests/dependency locks
remain unchanged.

Coverage includes all new route links/mobile navigation/common-filter
preservation, literal search/server pagination/page reset, ordered two-player
comparison and performance filters, deep-linked profile loading/failure/retry,
franchise/season/opponent comparisons, venue sample states and disputed-field
suppression, match list/detail/player navigation and separate super-over views,
filter-scoped findings/global methodology, malformed response rejection, and
loading/error/empty states across all five pages. Tests also protect against
disputed narratives/formulas mislabeled by a response. Charts expose their
actual API values and omit unavailable points rather than synthesizing values.

## Backend and original analytics regression commands

From repository root, with live opt-in unset:

```powershell
.\backend\.venv\Scripts\python.exe -B -m unittest discover -s backend/tests -v
```

**70 discovered: 51 passed, 19 live tests skipped; exit 0**, 0.734 seconds.
This offline result does not establish database connectivity or reconciliation.

```powershell
$env:CRICKET_RUN_LIVE_DB_TESTS='1'
.\backend\.venv\Scripts\python.exe -B -m unittest backend.tests.test_reliability_live backend.tests.test_explorers_live backend.tests.test_analytics_live backend.tests.test_live -v
```

**19 ran: 17 passed, 2 failed, no skips; exit 1**, 129.320 seconds. All eight
explorer integration tests and all four foundation live tests passed. The
independent all-bowler check and intentional socket-timeout recovery also passed.
The failures were:

1. `test_repeated_mixed_reads_succeed_with_existing_pool_and_timeouts`:
   `/api/v1/overview` returned **503 in 10.2014 seconds** in its mixed workload.
2. `test_batting_and_bowling_counts_and_qualified_rates_match_saved_metrics`:
   the existing **batting** request returned 503 where the test expected 200.
   That assertion did not measure a request duration, so none is invented.

The all-bowler pagination test nevertheless reconciled all 576 players with
six HTTP 200s at 17.9264/6.8122/6.6529/5.3059/5.0693/5.3272 seconds. The deliberately
slow test-owned read returned its expected sanitized 503 at 5.0512 seconds,
then recovered with 200 in 0.3769 seconds without replay. Those expected fault
responses are distinct from the two unexpected failures above. No backend
settings, SQL, assertions or timeouts were changed, and the failing suite was
not rerun until green. No new root cause was established in this frontend-only
phase; the observed core-route availability failures remain unresolved evidence.

```powershell
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v
```

**29 original analytics tests passed, no skips, exit 0**, 4.480 seconds, including
both database consistency tests. Legacy regression assertions do not certify
the withheld metrics for publication. The pre-existing Starlette/httpx
TestClient deprecation warning remains; no dependencies were changed.

## Genuine frontend-client and browser integration

Actual loopback backend startup used the unchanged existing factory:

```powershell
.\backend\.venv\Scripts\python.exe -B -m uvicorn backend.app.main:create_app --factory --host 127.0.0.1 --port 8001 --no-access-log
```

From `frontend/`, the existing Vite configuration was loaded with only an
in-memory alternative port/proxy override:

```powershell
@'
import { createServer } from 'vite';
const server=await createServer({configFile:'vite.config.ts',server:{
  host:'127.0.0.1',port:5174,strictPort:true,
  proxy:{'/api':{target:'http://127.0.0.1:8001',changeOrigin:false}}
}});
await server.listen();server.printUrls();
'@ | node.exe --input-type=module -
```

This avoids the earlier port-8000 reservation without changing saved proxy
configuration. The following command transpiles the actual TypeScript client
using the already installed TypeScript package and exercises its real contract
guards against Vite-proxied JSON, with no fixture or fallback responses:

```powershell
node.exe .tmp/live-contract-check.mjs
```

**14 requests passed, all HTTP 200, exit 0**. Exact base:
`http://127.0.0.1:5174`; exact paths and measured fetch durations:

```text
/api/v1/health/ready                                            0.1124 s
/api/v1/filters                                                 0.0144 s
/api/v1/players?page_size=2                                      0.0833 s
/api/v1/players/1c2a64cd                                         0.0442 s
/api/v1/players/compare?person_id=1c2a64cd&person_id=872b03f7       0.8266 s
/api/v1/teams?page_size=2                                        5.4784 s
/api/v1/teams/1                                                 3.5445 s
/api/v1/venues?page_size=2                                       6.7714 s
/api/v1/venues/1                                                1.0584 s
/api/v1/matches?page_size=1                                      0.0258 s
/api/v1/matches/1535465                                          0.0583 s
/api/v1/insights                                                5.5826 s
/api/v1/methodology                                             0.0096 s
/api/v1/players?q=%25&page_size=25                               0.0307 s
```

Entity IDs were selected from genuine directory/filter/match responses. These
durations measure fetch response availability, not a production latency SLA.
Body parsing and contract validation also completed successfully.

Actual rendered UI inspection used a mobile-width in-app browser:

- `/players`: genuine directory records and the comparison of `1c2a64cd` and
  `872b03f7`; season/phase tables and charts rendered with real API responses.
- Mobile navigation opened Team Analytics; inspecting Chennai Super Kings
  displayed its season, recorded-role and batting/bowling phase records.
- `/venues?season=2026`: real rows retained match counts and unavailable rates
  below ten matches. Selecting Narendra Modi Stadium displayed the correct
  no-available-values chart state, rather than invented or zero-filled rates.
- `/matches?result_type=tie` linked to
  `/matches/1529281?result_type=tie`: recorded Kolkata Knight Riders/Lucknow
  Super Giants details, explicit unavailable award, regulation innings and
  separate super-over scorecards rendered. Screenshot records the light-theme
  mobile regulation scorecard with the real source score.
- `/insights?season=2026`: genuine fixture-coverage and phase-scoring findings,
  all M01–M04 unresolved notices, and separately labeled global policy source.

Light surfaces, readable green/charcoal contrast, mobile controls and intentional
horizontal table scrolling were visually checked. This is not an exhaustive
desktop/mobile/browser/accessibility matrix. Temporary tabs and owned Uvicorn/
Vite processes were closed; no listeners remained on 8001 or 5174. No unrelated
process was terminated.

## Preservation and remaining limitations

A persisted before/after SHA-256 comparison covers all 1,509 pre-existing project
files, including backend, credentials, data, original analytics, SQL, reports,
visualizations and tests. It excludes Git internals, dependency environments,
caches, diagnostics under `.tmp/` and normal frontend `dist/` output. Final
comparison: **1,500 pre-existing files unchanged, exactly 9 frontend files
modified and 18 frontend files created, zero deletions**. Every change is under
`frontend/`; backend code/tests/configuration/locks, credentials, API contracts,
metric policy, legacy analytics, data, SQL, reports and generated analytical
outputs retain their contents. Tracked and staged Git diff checks both exited
0; Git status retains its original untracked backend/docs/frontend directories.
The hash comparison also covers those untracked contents. No database write,
analytics pipeline execution, output regeneration, package installation,
staging, commit or push was performed.

The API extension is sufficient for these pages, but unreleased advanced metrics,
all M01–M04 fields, unavailable awards and missing source detail remain explicit
limitations. Source refresh/snapshot timestamps can remain unknown; response
generation time is not relabeled as data freshness. Full source reconciliation
remains incomplete.

The two unexpected live backend failures remain unresolved in this frontend-only
delivery. Some source requests are slow and can still fail; the UI displays
those failures and requires explicit retry. Heavy-concurrency performance is
**not fully validated**. Production authentication, hosting, SPA history fallback
and a production same-origin API proxy are separate deployment work; the local
development proxy is not claimed as a production deployment.

Stop after this frontend delivery for the user's review. No next phase begins.

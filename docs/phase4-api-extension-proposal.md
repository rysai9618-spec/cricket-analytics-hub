# Phase 4 bounded API extension — approved API implementation

Status: proposed and explicitly approved on 18 October 2026. The nine-route
backend extension and bounded methodology/publication updates are implemented.
The user's latest instruction limits this delivery to the API extension:
frontend explorer pages listed in the original proposal remain deferred.
The startup investigation and its regression test were separate preflight work.
The completion evidence below supersedes historical pre-implementation findings;
it does not claim full database reconciliation or completion of frontend Phase 4.

## Confirmed findings before this extension (historical)

`backend/` and `backend/app/` are Python packages with `__init__.py` files.
`backend/app/main.py` exports `create_app(database=None) -> FastAPI` and has no
module-level `app`. Its two routers are registered by that factory. Database
configuration and connection creation are lazy; importing the package and
serving liveness do not need MySQL credentials or a database connection.

The command targeting `backend.app.main:app` reproduced the reported missing
attribute error. The correct entry point is `backend.app.main:create_app` with
`--factory`, using the existing isolated `backend/.venv` interpreter from the
repository root. No application rewrite or module-level app alias is needed.

The running application's OpenAPI advertises only:

- `/api/v1/health/live` and `/api/v1/health/ready`;
- `/api/v1/filters` and `/api/v1/matches`;
- `/api/v1/overview`, `/api/v1/batting`, `/api/v1/bowling`;
- `/api/v1/methodology`.

`/api/v1/openapi.json` itself is also available. Player directory/comparison,
team/venue collections and profiles, match detail, and insights are missing.
Existing `/players`, `/players/compare`, `/teams`, `/venues`, and `/insights`
requests returned 404. These are actual running-server observations, not an
assumption that all Phase 1 proposed routes already exist.

The existing methodology response still describes every ordinary definition
as proposed and says no analytics implementation is verified. Phase 3 has
separately approved and tested core definitions. This is a confirmed metadata
gap, not permission to release disputed definitions or claim full database
reconciliation. Correcting that response is included explicitly below.

## Approved bounded API scope

Add exactly nine read-only GET routes, all under `/api/v1`, and make the one
methodology metadata update described below. Reuse the existing response,
filter, qualification, pagination, error and provenance conventions from
`api-contract.md` and `metric-policy.md`, with the following bounded choices.
No existing analytics endpoint gains new public query parameters.

### Player Explorer: three routes

1. `GET /players` returns `Response<Page<PlayerRef>>` for players in selected
   squads, including participants without batting or bowling appearances.
   Accept MatchScope, optional `q`, page/page_size, name sort and order. Search
   trimmed names and recorded variants case-insensitively, with 1–100 characters
   when supplied. Bind parameters and escape SQL wildcard characters so `%`
   and `_` in a search are literal. Default name ascending, then person ID.
2. `GET /players/{person_id}` returns `Response<PlayerProfile>`, using the
   exact profile shape in the Phase 1 contract: player, batting, bowling,
   batting_by_season, bowling_by_season, batting_by_phase, bowling_by_phase and
   advanced. Accept MatchScope and PerformanceScope, including opponent_id.
   Reuse approved ordinary batting/bowling definitions and filtered minima.
   Advanced consistency and contribution remain null/withheld, with reasons;
   this phase does not implement new advanced calculations. Every phase batting
   strike rate remains withheld under M03.
3. `GET /players/compare` accepts exactly two distinct repeated person_id values
   plus the same scopes as player detail. Return `Response<{players:
   [PlayerProfile, PlayerProfile]}>` in requested order from one read-only
   snapshot. Register this path before the dynamic person path. Missing players
   fail the whole comparison with 404; never substitute another player.

Use existing eight-character Cricsheet person IDs as public player keys,
resolved through dim_players; never expose integer surrogate player IDs.
A known player with no selected performances has factual zero applicable
counts, undefined rates and empty performance series, not a fabricated career
or a 404. Squad matches remain separate from crease/bowling innings. Apply
opponent and represented-team filters using the selected player's recorded
team/match relationships, including the squad count. Never use their current
club or join by display name. Missing required identities/relationships fail
with DATA_INCONSISTENT rather than invented zeros.

### Team Analytics: two routes

4. `GET /teams` returns `Response<Page<TeamRow>>` for franchises in selected
   fixtures. Accept MatchScope and pagination. Support matches/wins sorting,
   default wins descending, with team_id as the stable tie breaker. Requests
   to sort by either win percentage return METRIC_UNAVAILABLE.
5. `GET /teams/{team_id}` returns `Response<TeamProfile>`: team/metrics,
   observed-season rows, role rows, and batting/bowling phase series as already
   specified. Accept MatchScope plus opponent_id. The path restricts the focal
   franchise in addition to all common filters. Two profile requests can supply
   side-by-side franchise/season comparisons; no extra team-comparison endpoint
   is needed. Separate requests disclose their own generated_at/source metadata.

Propose releasing only verified factual counts and regulation scoring:
team.matches, wins, losses, ties, no_results, unresolved_ties, decided_matches,
regulation_runs, legal_balls and pooled_run_rate. Wins/losses use the recorded
final winner, including resolved ties; ties describe regulation and overlap
those wins/losses. Check W+L+A+U=N and winner membership. Do not present ties as
a disjoint additional win/loss category. No-result fixtures stay in match counts
and their recorded scoring stays in scoring totals.

All team outcome percentages remain null/withheld, including overall win_pct,
win_pct_excl_ties, season win rates and role win rates. M01/M02 are not repaired
or bypassed. Role match counts use actually recorded regulation roles; absent
roles remain unknown/excluded, not inferred for an unrecorded innings. Phase
scoring describes the focal team's batting or bowling population explicitly.

### Venue Analytics: two routes

6. `GET /venues` returns `Response<VenueCollection>` with paginated VenueRows
   and the withheld reference object already designed in the contract. Accept
   MatchScope and pagination; sort matches, average_first_innings_score or
   pooled_run_rate, default matches descending, then venue_id. Sorting disputed
   venue index, classification or unreleased chasing win rate fails explicitly.
7. `GET /venues/{venue_id}` returns `Response<VenueProfile>`, with observed
   season rows, regulation phase series and the withheld reference object.
   Accept MatchScope; add the focal venue path restriction with AND semantics.

Propose releasing venue.matches and, after independent verification,
average_first_innings_score and pooled_run_rate. First-innings average is the
arithmetic mean of recorded first regulation innings totals; pooled rate is
6 * regulation team runs / legal balls. They are different quantities. Retain
curtailed/no-result scoring and disclose that inclusion. Require ten selected
matches for these two venue rates, after filtering; a missing/zero denominator
is undefined before sample qualification. Return actual sample and raw ratio
components. Counts remain visible below the threshold.

Venue chasing_win_pct, venue_index and classification remain withheld. Under
M04 every calculated normalization reference value and cutoff remains null,
including eligible_venues; reference status is withheld. Report the proposed
reference_filters (remove only the focal venue restrictions) without computing
or selecting a normalization method. No venue reputation labels are published.

### Match Explorer: one route; reuse the existing list

8. `GET /matches/{match_id}` returns `Response<MatchDetail>` from the Phase 1
   contract: existing match fields, recorded toss, separated regulation and
   super-over innings, innings counts/overs display and batting/bowling
   scorecards. Accept no analytical query filters. Use the existing recorded
   match ID as a bounded opaque string of at most twelve characters, never as
   arithmetic or an SQL identifier. Unknown well-formed IDs return 404.

The existing `GET /matches` already supplies common filters, pagination and
stable date ordering; retain it. No delivery-browser endpoint is proposed for
this phase. Super-over scorecards are separate and never enter career or
regulation totals. Match-specific rates use positive denominators and an
explicit scorecard definition version/population, not career qualification;
show a small-sample explanation. Count team dismissals, batter dismissals and
credited bowler wickets distinctly. Overs is quotient/remainder by six as a
string. A missing innings remains absent, not an invented scorecard.

The current fact_matches schema has no player-of-match column. Return
player_of_match=null and player_of_match_status=source_unavailable; do not infer
an award from a high score or read unapproved raw files to fabricate one.
Recorded toss/winner/margins/method fields retain their source nulls.

### Insights and Methodology: one route and one existing-response update

9. `GET /insights` accepts MatchScope and returns `Response<{items: Insight[]}>`
   using the contract's title, text, scope, coverage, metric_ids, source_ids and
   kind fields. Use a bounded set of deterministic descriptive finding templates
   based solely on independently verified, released counts and scoring rates.
   For example, describe actual fixture coverage or an observed season/phase
   scoring comparison only when both required values are available. An empty
   scope returns no finding items. Do not invent explanations, predictions,
   causal claims or significance. Do not reuse static report prose as a claim
   for new filters, or derive findings from withheld values.

Update existing `GET /methodology` to list ordinary approved definitions with
release_status=verified only after their implementation checks pass. Extend
MetricDefinition's enum to allow the contract's existing verified value;
retain proposed for unreleased candidates and withheld for all M01–M04 fields.
Add the missing released count/rate definitions, correct stale blanket warnings,
and retain the four unresolved issue records. Definition verification is an
implementation/formula claim; it never changes source verification to reconciled
or claims that every database row/filter combination has been reconciled.

## Shared boundaries

- Existing Response/Meta/Metric/Page shapes and explicit status/null behavior
  remain the basis of all responses. Source reads remain database_read with
  actual coverage, unknown snapshot timestamps null, and reconciliation limits
  disclosed. No credential, server path, connection URL or raw exception text
  appears in client responses or logs.
- Team/venue IDs come from API lookup responses. Match/performance filters
  combine with the existing semantics; accepted filters apply to every output
  block. Unknown query names, invalid identifiers and unsupported sorts fail
  explicitly. Entity existence and empty selected populations are distinct.
- Pagination defaults remain page=1/page_size=25, maximum 100; filter and sort
  before pagination, stable IDs break ties, nulls sort last in either direction.
- Use only bound SQLAlchemy SELECTs inside the existing consistent, read-only
  transaction layer. Group narrowly scoped series in SQL; do not repeatedly
  fetch whole career leaderboards per player/season or assemble server analytics
  from partial frontend pages. No arbitrary-query or write route is authorized.
- Preserve ordinary rate minima from the approved policy: 500 faced balls for
  batting rates (300 within a phase, with phase SR still withheld), 30 batter
  dismissals for batting average, 500 legal balls for economy/dots, 30 credited
  wickets for bowling average/strike rate. Undefined precedes insufficient
  sample; unresolved withholding precedes both. No client may lower minima.
- Extend the explicit publication allowlist only for independently tested
  fields above, with versioned definitions. Ordinary match scorecards get an
  explicit separate population/version. No M01–M04 release, legacy repair,
  pipeline execution, output regeneration, database migration/index/grant change,
  dependency installation, commit or push is included.

## Approved implementation file scope

New backend files:

```text
backend/app/routers/explorers.py
backend/app/repositories/players.py
backend/app/repositories/teams.py
backend/app/repositories/venues.py
backend/app/repositories/match_detail.py
backend/app/services/insights.py
backend/tests/test_explorers.py
backend/tests/test_explorers_live.py
```

Existing backend files proposed for bounded extension:

```text
backend/app/main.py
backend/app/queries.py
backend/app/schemas.py
backend/app/services/policy.py
backend/app/repositories/analytics.py
backend/app/routers/foundation.py
backend/tests/test_api.py
backend/tests/test_policy.py
backend/README.md
```

These changes register/validate routes, implement contracted response shapes
and publication gates, reuse scoped batting/bowling aggregation without changing
existing public behavior, update methodology metadata, and update corresponding
regressions. The unknown-route regression must use a still-unknown route after
/players exists. Methodology tests must specifically protect every M01–M04
block while accepting only independently verified core definitions.

Deferred frontend files from the original broader Phase 4 proposal (none created
or modified by this API-only delivery):

```text
frontend/src/pages/PlayerExplorer.tsx
frontend/src/pages/PlayerExplorer.test.tsx
frontend/src/pages/TeamAnalytics.tsx
frontend/src/pages/TeamAnalytics.test.tsx
frontend/src/pages/VenueAnalytics.tsx
frontend/src/pages/VenueAnalytics.test.tsx
frontend/src/pages/MatchExplorer.tsx
frontend/src/pages/MatchExplorer.test.tsx
frontend/src/pages/Insights.tsx
frontend/src/pages/Insights.test.tsx
frontend/PHASE4_REPORT.md
```

Deferred existing frontend files from that proposal (unchanged):

```text
frontend/src/App.tsx
frontend/src/App.test.tsx
frontend/src/api/client.ts
frontend/src/api/client.test.ts
frontend/src/api/types.ts
frontend/src/styles.css
frontend/README.md
```

Preserve the light-theme tokens, existing routes, core page behavior, chart
styling and dependency locks. New pages reuse existing components and semantic
colors, with loading/error/empty/unavailable states, accessible comparisons,
supported filters and pagination. The App test that currently requires Player
Explorer not to be a link must be updated to assert its implemented route.
No runtime mock fallback is introduced. This proposal's status/evidence will
be updated after approval; Phase 1 documents and historical reports stay intact.

## Original acceptance plan

Run the factory startup regression, backend offline suite, separate opt-in
read-only live suite, frontend TypeScript/tests/build, and original analytics
tests. Compare released metrics against independent grouping of preserved real
artifacts, including non-striker dismissals, zero-ball appearances, squad-only
players, ties/no-results, illegal deliveries and super-over separation. Verify
empty scopes, missing entities, name search/escaping, comparison order,
pagination and exact qualification thresholds; explicitly assert all M01–M04
values and venue reference calculations remain withheld/null.

Run actual loopback Uvicorn and Vite processes and verify the browser/API client
receives JSON with real data. Report exact commands/URLs, test successes versus
skips, port/source failures, scope of reconciliation, file preservation hashes
and every changed file. Stop for review after Phase 4. No explorer endpoint or
page implementation proceeded before the bounded extension was approved. The
latest approval authorizes the API extension only; page implementation remains
outside this delivery.

## API-only completion report — 18 October 2026

Implemented the nine approved GET endpoints and the bounded schema, query,
publication and methodology updates. There are seventeen application GET paths
in generated OpenAPI, plus the OpenAPI document itself. No extra endpoint or
frontend page was added. The preceding frontend file lists describe deferred
work, not changes in this delivery.

### Implementation and metric boundaries

Player lookup/search, career/season/phase profiles and ordered comparisons use
canonical identities and selected squad/performance relationships. Collections
filter and sort before stable pagination. Team and venue series are grouped in
SQL; totals sum disjoint season counts and raw ratio components, never averages
of averages. SQLAlchemy SELECT expressions bind user values and use the existing
consistent read-only transaction/rollback layer. No SQL text is accepted from
clients. Missing identities, contradictory relationships and source failures
produce explicit errors instead of guessed data or fallback artifacts.

Factual team outcomes preserve recorded final winners. Resolved regulation ties
overlap wins/losses; no-results and unresolved ties remain distinct for the
W+L+A+U=N check. All team outcome percentages remain withheld. Recorded innings
roles are not inferred for absent innings. Regulation totals retain recorded
no-result scoring and exclude super overs. Match detail keeps super-over
scorecards separate, distinguishes batter/team dismissals from bowler wickets,
and displays overs as quotient/remainder. Match player-of-match remains null
because this database does not contain the award.

Venue means and pooled rates retain their distinct formulas and require ten
selected matches. All venue normalization numbers, eligible-venue counts,
cutoffs, index and classifications remain withheld/null. M01–M04 remain
unresolved, including generic strike_rate in every phase batting series.
Unreleased consistency/contribution and chasing win percentages also remain
withheld. Career/phase minima cannot be lowered through the public API; the
separate match-scorecard version explicitly uses positive denominators rather
than career qualification. Undefined denominators precede insufficient sample,
and withholding precedes both.

Released definitions have explicit publication allowlist entries, formulas,
units and versions. Source metadata remains `database_read`; unknown source
snapshots remain null. Verification here concerns implementation and the tested
source populations, not complete database reconciliation. Insights are bounded
descriptions of released observations; they contain no predictions, causal
claims or reused report prose for arbitrary filters.

### Exact changed files

Created (8):

```text
backend/app/repositories/players.py
backend/app/repositories/teams.py
backend/app/repositories/venues.py
backend/app/repositories/match_detail.py
backend/app/routers/explorers.py
backend/app/services/insights.py
backend/tests/test_explorers.py
backend/tests/test_explorers_live.py
```

Modified (10):

```text
backend/app/main.py
backend/app/queries.py
backend/app/schemas.py
backend/app/services/policy.py
backend/app/repositories/analytics.py
backend/app/routers/foundation.py
backend/tests/test_api.py
backend/tests/test_policy.py
backend/README.md
docs/phase4-api-extension-proposal.md
```

The analytics repository change extracts existing batting/bowling aggregation
into internal population helpers for match scorecards and adds a scoped phase
helper; existing endpoint parameters, formulas and qualification behavior stay
unchanged. Foundation changes correct stale methodology/source warnings. The
entrypoint regression and preflight report were already present before this
extension; they were not changed here.

No frontend source, routes, theme, API client, tests, manifest or lockfile was
edited. No dependencies were installed. Original `src/`, `scripts/`, `sql/`,
`tests/`, database tables, credentials, data, reports and visualizations were
not modified; no analytical outputs were regenerated. `git diff --exit-code`
and `git diff --cached --exit-code` both exited 0 for the 172 tracked files.
Git status still shows only the pre-existing untracked backend/docs/frontend
directories, so Git alone cannot establish preservation within those folders;
the explicit file list above records the edits made in this delivery. The final
non-cache file inventory contains 1,506 files versus 1,498 at implementation
start, consistent with eight additions. A complete before/after hash comparison
for untracked content could not be recovered at final verification; no such
cryptographic preservation claim is made here. Frontend `dist/` was rebuilt by
its normal build command. No staging, commit or push occurred.

### Test commands and actual results

From repository root, with the live opt-in unset:

```powershell
.\backend\.venv\Scripts\python.exe -B -m unittest discover -s backend/tests -v
```

Final result: **61 discovered; 45 passed, 16 explicitly opted-in live tests
skipped; exit 0**, 0.628 seconds. This includes the existing Uvicorn factory
startup regression and twelve new offline explorer tests. Offline success
alone is not evidence of live MySQL integration.

```powershell
$env:CRICKET_RUN_LIVE_DB_TESTS='1'
.\backend\.venv\Scripts\python.exe -B -m unittest backend.tests.test_explorers_live backend.tests.test_analytics_live backend.tests.test_live -v
```

Final result: **16 passed, no skips, exit 0**, 52.648 seconds: eight new explorer
integration tests, four existing core analytics tests and four existing
foundation integration tests. The independent fixture streams preserved real
delivery records and recomputes legal/faced balls, dismissals and bowler runs
from source quantities; saved legacy rates are not treated as canonical.
Coverage includes player career/season/phase counts and rates, combined common
and performance filters, comparison order, literal wildcard search, pagination,
known empty populations, franchise outcomes/roles/phases, venue rates/season
trends/phases, super-over scorecards, non-striker dismissals, non-dismissal
retirements, illegal deliveries, no-results, withholding and provenance. It does
not exhaustively reconcile every person, scorecard or possible filter tuple.

An earlier combined run had **14 passed and 2 failed**: existing all-time bowling
and Overview requests returned 503 under the finite database read timeout. A
subsequent read-only timing diagnostic completed both existing repository reads
successfully (slowest observed SELECT 4.05 seconds). The final complete suite
above passed without relaxing timeouts, changing database settings or modifying
test expectations. This is intermittent operational evidence, not proof that
timeouts are solved.

```powershell
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v
```

Result: **29 original analytics tests passed, no skips, exit 0**, 4.254 seconds,
including both database consistency tests. These preserved legacy regressions
do not certify the disputed M01–M04 fields for publication.

From `frontend/`:

```powershell
npm.cmd run typecheck
npm.cmd test
npm.cmd run build
```

TypeScript passed; **14 frontend tests passed in 6 files**; production build
passed with Vite 7.3.7 and 2,188 transformed modules. No frontend behavior or
styling was changed. The existing Starlette/httpx TestClient deprecation warning
remains; no dependency changes were made to suppress it.

### Actual startup and HTTP/proxy integration

The entry point remains the existing application factory, not a module-level
`app`. This successful command reached application startup complete and served
requests on loopback:

```powershell
.\backend\.venv\Scripts\python.exe -B -m uvicorn backend.app.main:create_app --factory --host 127.0.0.1 --port 8001 --no-access-log
```

Port 8001 avoids the preflight's existing port-8000 reservation. No unrelated
process was terminated. From `frontend/`, the existing configuration was loaded
with an in-memory override only:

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

Standard-library urllib GETs parsed genuine JSON. Each of the following exact
paths returned **HTTP 200** at both `http://127.0.0.1:8001` and
`http://127.0.0.1:5174`:

```text
/api/v1/players?page_size=2
/api/v1/players/1c2a64cd
/api/v1/players/compare?person_id=1c2a64cd&person_id=872b03f7
/api/v1/teams?page_size=2
/api/v1/teams/1
/api/v1/venues?page_size=2
/api/v1/venues/1
/api/v1/matches/1535465
/api/v1/insights
```

Identifiers came from actual player/filter/match responses. These eighteen
successes verify all nine new routes directly and through the frontend's actual
Vite proxy; no explorer UI is implied. The following direct URLs also returned
200 JSON:

```text
http://127.0.0.1:8001/api/v1/health/live
http://127.0.0.1:8001/api/v1/health/ready
http://127.0.0.1:8001/api/v1/openapi.json
http://127.0.0.1:8001/api/v1/methodology
http://127.0.0.1:8001/api/v1/filters
http://127.0.0.1:8001/api/v1/matches?page_size=1
http://127.0.0.1:8001/api/v1/overview
http://127.0.0.1:8001/api/v1/batting?page_size=2
http://127.0.0.1:8001/api/v1/bowling?page_size=2
```

The proxy Overview and batting URLs also returned 200. However,
`http://127.0.0.1:5174/api/v1/bowling?page_size=2` returned **503** with sanitized
`DATA_SOURCE_UNAVAILABLE`. Overall the strict thirty-request HTTP script
finished with **29 HTTP-200 successes, one 503, exit 1**. The remaining failure
is recorded, not silently retried into success. All new routes succeeded.
Observed successful collection requests took up to 9.29 seconds end-to-end;
the five-second timeout is per driver operation, not the full request duration.
Both temporary verification servers were stopped; no listeners remained on
8001 or 5174. No new UI was implemented, so no new page screenshot is claimed.

### Remaining limitations and review boundary

MySQL connectivity and read-only integration succeeded for the tested source
populations. Full row-by-row reconciliation, exhaustive filter coverage and
performance under concurrent load remain incomplete. Intermittent all-time
query timeouts can still produce honest 503 states, including the existing
bowling route observed above; no database/index/settings change or unrelated
core-query rewrite was attempted. M01–M04, unavailable awards, advanced metrics
and deferred explorer pages remain as disclosed. Local verification used an
alternate backend/proxy port pair without changing the saved default proxy.

The approved API extension is delivered for review. Stop here; frontend
explorers and further phases require the user's next instruction.

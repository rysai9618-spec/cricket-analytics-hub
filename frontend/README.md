# Cricket Analytics Hub frontend

Local React 19 + TypeScript + Vite 7 application with Tailwind CSS 4,
Recharts, React Router and Lucide icons. Overview, Batting Analytics and
Bowling Analytics, Player Explorer, Team Analytics, Venue Analytics, Match
Explorer and Insights & Methodology use the approved FastAPI application.
There is no runtime fixture, saved-output fallback or prediction feature.

## Run locally

Validated on Windows with Node 24.15.0, npm 11.12.1 and the existing isolated
Python 3.14 backend environment. From the repository root, run the backend in
one PowerShell terminal:

```powershell
.\backend\.venv\Scripts\python.exe -B -m uvicorn backend.app.main:create_app --factory --host 127.0.0.1 --port 8000 --no-access-log
```

In a second terminal:

```powershell
Set-Location frontend
npm.cmd ci --no-audit --no-fund --cache .cache --registry https://registry.npmjs.org
npm.cmd run dev
```

The installed checkout can run `npm.cmd run dev` without reinstalling. Open
http://127.0.0.1:5173. Servers started for Phase 3 verification were stopped
after the checks; the screenshot in `qa/overview-mobile.png` records the preview.

The development proxy forwards `/api` to `127.0.0.1:8000`. All browser requests
use same-origin relative API paths. The backend alone reads the existing root
`.env`; do not copy credentials into this directory. Vite's environment
directory and file-serving allowlist are restricted to `frontend/`, and only
deliberately public `VITE_PUBLIC_` variables can be exposed to client code.
No such variables are required. The root environment file is not served.

## Build and checks

Run in `frontend/`:

```powershell
npm.cmd run typecheck
npm.cmd test
npm.cmd run build
```

`package-lock.json` records the resolved dependency tree. `npm ci` installs
that tree; `build` runs TypeScript checking and emits `dist/`. A production
deployment must configure its own same-origin `/api` reverse proxy and SPA
history fallback. Vite's development proxy is not production infrastructure.
`npm run preview` serves the built assets for visual inspection; this phase
does not claim an independently configured production API proxy.

## Behavior and data semantics

- Common season, fixture-team, venue, date and regulation-result filters are
  stored in the URL and preserved when navigating between the eight pages.
  The controls select one value per dimension; repeated URL values are
  retained and explicitly labeled as multiple selections until replaced.
- Fixture-team filters include either side. Performance pages additionally
  filter the represented team, recorded regulation phase and innings number.
  These performance controls and pagination are page-local.
- Overview displays selected fixture counts, squad participants, grounds,
  regulation runs, season scoring and phase scoring from the API, plus the
  latest recorded fixtures. Source coverage is not the selected date range.
- Player lists use server aggregation, qualification, ordering and pagination.
  The chart shows at most ten players on the current page, as its title states.
  Rate qualification uses the filtered population, not a player's career sample.
- A missing, undefined, insufficient-sample or withheld value is a dash with
  an explanation. Available zero remains zero. M01–M04 values are suppressed;
  phase-filtered batting strike rates have no displayed column or enabled sort.
- Loading, retryable failures and empty selections have explicit states.
  Changing filters cancels and hides stale requests. Backend unavailability
  never loads sample statistics. Constructed test fixtures exist only in tests.
- The light layout includes a responsive desktop sidebar/mobile modal menu,
  keyboard focus indicators, labeled form controls, table headers, a skip link,
  reduced-motion styling and expandable chart-data tables.

The default theme uses white panels on a light grey background, charcoal/slate
text and cricket-green accents. Semantic CSS variables in `src/styles.css`
also drive Recharts and the Tailwind accent/surface tokens. An opt-in dark
palette remains available through `class="dark"` or `data-theme="dark"` on
the root HTML element for a future theme control; no automatic dark mode or
theme toggle is enabled.

The approved bounded backend extension is recorded in
`../docs/phase3-api-extension-proposal.md`. OpenAPI is available at
`http://127.0.0.1:8000/api/v1/openapi.json` while the backend is running.
The original Phase 1 and Phase 2 documents remain historical records; current
Phase 3 behavior, evidence and remaining limits are in `PHASE3_REPORT.md`.

## Phase 4 frontend pages

- `/players`: submit literal name/variant searches, page through selected squad
  participants and choose exactly two distinct players. The comparison replaces
  the directory and focuses its heading; remove a selection to return to search.
  `/players/:personId` supports direct recorded-player links. Profile/comparison
  controls use represented team, opponent, phase and innings filters. Career,
  observed-season and phase tables use backend values and minimum-sample states.
  Phase batting strike rates and unverified advanced metrics are not displayed.
- `/teams`: sort/paginate factual franchise records and inspect two profiles.
  Compare different franchises or the same franchise in different seasons.
  Explicit Season A/B controls replace only the shared season dimension for
  that comparison profile; every other shared filter is retained. Profiles use
  separate read snapshots and disclose their own source metadata. All outcome
  percentages remain withheld; resolved regulation ties can overlap final wins.
- `/venues`: sort/paginate match counts and supported scoring metrics, then
  inspect season and phase records. Rates below the ten-match minimum remain
  unavailable. Index, classification, chasing win percentage and calculated
  normalization references are never published as dashboard statistics.
- `/matches`: shared fixture filters, server pagination and date ordering link
  to `/matches/:matchId`. Details intentionally use the full recorded match
  with no analytical query filters. Regulation and super-over innings are
  separate; match scorecards use positive denominators rather than career
  minima. Awards and missing innings are not inferred.
- `/insights`: filter-scoped observed findings alongside the global metric
  definition/issue register. Global methodology accepts no analytical filters.
  Disputed narratives/formulas are blocked defensively even if a response
  mislabels their release status. M01–M04 remain unresolved and withheld.

All new pages reuse light-theme semantic variables, native labeled controls,
accessible table regions, explicit loading/error/empty/unavailable states,
expandable chart data and source/population notes. No automatic data retry or
cache was added. The existing 20-second analytics client timeout is unchanged.
The opt-in dark palette remains intact for future support.

The approved existing routes are `/api/v1/players`, `/players/compare`,
`/players/{person_id}`, `/teams`, `/teams/{team_id}`, `/venues`,
`/venues/{venue_id}`, `/matches`, `/matches/{match_id}`, `/insights` and
`/methodology`, with `/api/v1` applying to each path. Existing `/filters` and
`/health/ready` supply lookup options/readiness; core page integrations remain.
No backend, contract, policy, schema, SQL, dependency or analytical output was
changed for this frontend delivery. See `PHASE4_REPORT.md` for exact files,
verification commands, live API/browser evidence and remaining limitations.

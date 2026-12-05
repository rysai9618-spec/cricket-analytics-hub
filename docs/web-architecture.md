# Proposed web architecture

Status: Phase 1 documentation proposal, 18 October 2026. No application code,
dependency installation, database change, or analytics repair is authorized by
this document. Approval to write this document is not approval of its design
choices or of subsequent implementation.

## Evidence and boundaries

Confirmed in Phase 0:

- The repository contains a Python/Pandas batch pipeline, MySQL schema and
  loading scripts, 40 analytical SELECT/WITH queries, CSV outputs, notebooks,
  reports, PNG charts, and Power BI assets. It contains no React or FastAPI app.
- Local artifacts contain 1,243 cleaned matches, 295,732 deliveries, 809 players,
  and 36 classified venues. Match dates span 2008-04-18 through 2026-05-31.
  These describe the audited snapshot, not live coverage or hardcoded UI totals.
- The existing offline suite passed 27 tests. The database test class was
  skipped; its two database tests did not run.
- MySQL connection attempts failed with OperationalError, including numeric
  error 2003. The stored environment report describes MySQL 8, but the live
  version, schema, contents, grants, and database reconciliation are unverified.
- The root `.env` is ignored and untracked. Its values must remain private.
- Python 3.14.5 and Node 24.15.0 are installed. FastAPI, Uvicorn, and Pydantic
  were absent. Existing requirements specify lower bounds rather than a lock.

Phase 1 creates only this file, `api-contract.md`, and `metric-policy.md` in
`docs/`. Existing code, data, configuration, SQL, reports, tests, and charts are
preserved. The findings above are historical audit evidence; Phase 1 does not
retry or claim successful database connectivity.

## Existing architecture to preserve

```text
data/raw/ipl_json/*.json
    -> src/data_loader.py -> data/interim/*.csv
    -> src/data_cleaning.py -> data/processed/cleaned_*.csv, players.csv
    -> src/feature_engineering.py -> deliveries_enriched.csv
        -> src/*_analysis.py, advanced_metrics.py, eda.py
            -> data/output/*.csv, reports/, visualizations/
        -> scripts/build_database.py + sql/schema.sql + sql/data_loading.sql
            -> MySQL dimensions, facts, player aggregate tables
            -> sql/*_queries.sql, advanced_analysis.sql
                -> data/output/sql/
        -> scripts/export_powerbi.py -> data/output/powerbi/
```

`src/analysis_base.py` supplies shared innings-level calculations. Player,
batting, bowling, team, venue, and phase modules contain reusable calculations
alongside entry points that persist results. Reuse requires reviewing the
specific function's behavior, not merely importing a module by topic.

The stored MySQL schema defines:

- Dimensions: `dim_teams`, `dim_team_names`, `dim_venues`, `dim_venue_names`,
  `dim_players`.
- Facts: `fact_matches`, `fact_deliveries`, `fact_squads`.
- Aggregates: `agg_batting_summary`, `agg_bowling_summary`.

Aggregate tables describe their loaded snapshot and are not suitable for every
combined filter. Some analytical SQL queries also impose fixed limits and
minimum samples. Saved top-20 query results cannot serve as complete explorer
datasets.

## Proposed application layout

Add sibling application directories without moving the existing root `src/`:

```text
frontend/
    React + TypeScript + Vite
    Tailwind CSS styling, Recharts visualizations
    src/api/          typed HTTP client and response types
    src/components/  layout, filters, charts, tables, request states
    src/hooks/       loading, cancellation, URL filter synchronization
    src/pages/       eight application pages
    e2e/             later browser acceptance checks
backend/
    FastAPI + Pydantic response and query models
    app/routers/       versioned read-only HTTP endpoints
    app/services/      metric policy, orchestration, response assembly
    app/repositories/  parameterized SQL reads and allowlisted artifact reads
    app/database.py    connection lifecycle, pool and timeouts
    app/settings.py    server-only settings from the existing root .env
    tests/             later API, metric and reconciliation checks
src/, scripts/, sql/, data/, reports/, notebooks/, visualizations/, dashboard/
    existing analytics foundation, retained in place
```

The eight proposed pages are Overview, Batting Analytics, Bowling Analytics,
Player Explorer, Team Analytics, Venue Analytics, Match Explorer, and
Insights/Methodology. Their content is descriptive. No prediction endpoint,
model training, future-performance score, or fabricated dashboard metric is
part of the design.

## Proposed request flow

1. A page records its filters in the browser URL and sends an explicit request
   through the typed API client.
2. FastAPI validates identifiers, dates, filter support, pagination, and sort
   keys. Unsupported combinations fail instead of being silently ignored.
3. A service constructs the match and performance populations described in
   `api-contract.md`, then requests authorized data from repositories.
4. SQL repositories bind values as parameters and select sort expressions from
   server-side allowlists. Artifact repositories read only known project files;
   clients cannot supply file paths or SQL.
5. Services aggregate counts before computing rates, apply sample thresholds,
   withhold disputed metrics, and attach source and policy metadata.
6. Response models serialize finite JSON values. The frontend renders counts,
   labels, units, and metric states without independently calculating official
   rates or filling missing values with zero.

Stale responses must not replace the result of a newer filter request. Canceled
requests and retained previous data must be visually distinguishable from a
completed response for the current filters.

## Proposed data access and provenance

MySQL is the intended primary source for interactive match filtering. Use
existing facts and dimensions to support combined filters, and use aggregate
tables only when their complete scope matches the request and their contents
have been reconciled. No ORM schema creation, migrations, table rebuilds, or
aggregate refreshes are proposed as part of serving the app.

Existing Pandas calculations and artifacts may supply additional descriptive
analytics after their definitions and implementations are verified. Read-only
reuse must not invoke `run_*` export functions. In particular, API startup and
requests must never call the pipeline, downloader, database builder, SQL export
runner, or Power BI exporter. Even the query runner writes files.

Do not reload the approximately 101 MB enriched delivery CSV for every request.
Prefer database aggregation; if an approved feature needs an artifact, load
bounded data with an explicit cache lifecycle. Cache keys include source
identity, normalized filters, policy version, and qualification thresholds.
A proposed short TTL is 60 seconds, subject to later performance review. A TTL
does not prove source freshness. Do not cache database errors as empty success.

There is no assumed reliable database ingestion timestamp in the current
schema. Return unknown refresh times and snapshot identifiers as null rather
than deriving them from request time. A CSV fingerprint can identify a file's
contents; its modification time is not evidence of upstream data currency.
Database-backed multi-query responses should use a consistent read snapshot
when implemented. Any CSV enrichment needs separate provenance and a verified
join to that database snapshot; otherwise report the feature unavailable.

No automatic CSV fallback is proposed when MySQL is down. A future explicit
snapshot mode would require its own approval, visible mode labeling, coverage,
and verification. Availability of one source does not imply reconciliation of
all sources.

Match Explorer can show recorded match outcomes, innings, scorecards, and
delivery progression. The schema lacks some cleaned-data context, including
player-of-match and delivery target information. Optional CSV enrichment must
be allowlisted and joined by match ID. Missing target or DLS context remains
unknown; it must never be inferred as a fixed target from a partial score.

## Proposed local development architecture

```text
Browser -> http://127.0.0.1:5173
              Vite, rooted only at frontend/
              /api/* development proxy
                  -> http://127.0.0.1:8000/api/*
                         FastAPI
                         -> configured existing MySQL endpoint
                         -> approved local project artifacts when required
```

Ports 5173 and 8000 are proposed development defaults, not running services.
The database endpoint must come from the existing root `.env`; do not assume
the default MySQL port. Existing documentation refers to different ports.
Do not start a database service, change grants, replace credentials, or recreate
tables merely because a connection fails.

The future backend should have an isolated environment and a validated runtime
dependency lock, leaving the existing analytics environment intact. Establish
imports from the repository root explicitly rather than depending on whatever
directory a terminal happens to use. Frontend packages and its lock belong
under `frontend/`. No environments, packages, or lockfiles are created in Phase 1.

Only the backend loads the root `.env`, by an explicit root-relative path. Do
not copy credentials into the frontend or prefix them with `VITE_`. Keep Vite's
environment directory and file-serving root away from the repository root.
Construct database URLs using structured connection parameters so reserved
characters in passwords are handled correctly. Do not log URLs, credentials,
raw environment contents, or raw database exception messages.

Use the Vite proxy for same-origin browser requests locally. If direct backend
requests are later required, allow only explicitly configured development
origins. Bind development processes to loopback by default. Authentication,
public hosting, TLS termination, and deployment are later decisions, not an
implied authorization to expose the app publicly.

## Metric release boundary

The known tie denominator problem, no-result denominator differences, missing
phase strike rates, and venue classification disagreement are detailed in
`metric-policy.md`. No source implementation is silently declared canonical.
Proposed formulas are design candidates until approved, implemented, and
verified. Disputed values must stay withheld in the API and UI; methodology
content must retain the discrepancy explanation.

Pipeline data refresh remains a separate operator action requiring appropriate
approval because it can overwrite tracked outputs. Web validation is not a
reason to regenerate legacy artifacts. Any proposed repair needs an explicit
list of affected source files, tests, and derived outputs before approval.

## Later acceptance gates; not performed in Phase 1

1. Approve API, identifier, metric, and qualification policies and any separately
   scoped legacy repairs.
2. Verify real database connectivity, version, expected schema, permissions,
   counts, identifiers, and snapshot correspondence. Do not equate a successful
   `SELECT 1` with data reconciliation.
3. Reconcile each released metric against independently computed numerators and
   denominators, including filters and the edge cases in `metric-policy.md`.
4. Verify request handling does not mutate files or database tables, then check
   pagination, error states, browser behavior, and performance on real data.
5. Review a concrete phase diff and stop for the user's approval before the next
   phase. Commits and pushes require separate approval.

Phase 1 ends with documentation review. It does not satisfy any database or
application acceptance gate above.

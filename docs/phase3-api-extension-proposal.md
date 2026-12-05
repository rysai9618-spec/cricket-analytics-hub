# Phase 3 API extension: approval requested

Status: explicitly approved by the user in this chat on 18 October 2026 before
endpoint implementation. The approved scope is the bounded extension below;
approval does not release disputed metrics or authorize legacy changes.

## Confirmed gap

The Phase 2 application implements health/live, health/ready, filters, matches,
methodology, and OpenAPI. It does not implement overview, batting, or bowling.
Its Metric validator rejects every available numeric metric. Existing match
responses cannot supply player batting/bowling analytics. Fetching saved CSVs
directly from the frontend or calculating dashboard rates in the browser would
not meet the approved architecture.

## Bounded change proposed for approval

Implement only these previously designed read-only routes, under `/api/v1`:

1. `GET /overview`: `Response<Overview>` as specified in docs/api-contract.md,
   with totals, season scoring series and regulation-phase series.
2. `GET /batting`: `Response<Page<BattingRow>>` with the approved batting
   response fields, stable sorting, pagination and qualification thresholds.
3. `GET /bowling`: `Response<Page<BowlingRow>>` with the approved bowling
   response fields, stable sorting, pagination and qualification thresholds.

Common filters remain repeated season, team_id (fixture participation), venue_id,
inclusive date_from/date_to and result_type. Performance lists additionally
support represented_team_id, phase and innings_no. MatchScope is applied before
performance filtering; squad-based matches played remains fixture based.
The volume view retains actual counts; qualified_rate requires a supported,
released rate sort and excludes insufficient samples. Defaults, sample minima,
zero-denominator nulls, metadata and error handling follow the existing contract.
No new filters are added to existing routes.

Use existing facts and dimensions through bound SQLAlchemy SELECT statements
inside the existing read-only transaction layer. Exclude super-over deliveries
from regulation metrics. Attribute batter dismissals to player_out_id, count
crease appearances independently of balls faced, and count player matches from
fact_squads. Do not execute the existing aggregate loader or pipeline functions.

Permit only explicitly allowlisted, independently verified metrics needed by
these three routes to return available values. These include factual counts,
regulation totals, pooled run rates and the ordinary batting/bowling rates in
the approved contract. Qualification uses filtered samples; rate denominators
use the project's existing ball-faced/legal-ball and wicket flags. Publish a
definition version and honest source verification for each response. A live
source read remains different from full source reconciliation.

M01..M04 remain blocked: no team win rates, venue indices/classifications or
legacy phase-contribution strike-rate fields are released. In phase-filtered
batting results, the strike_rate field is withheld pending separate M03
verification/approval; phase run/ball counts may still be shown. The frontend
must suppress any M01..M04 numeric value even if a future server sends one.
No disputed output is repaired, overwritten or silently substituted.

## Exact proposed backend changes

New files:

- backend/app/routers/analytics.py
- backend/app/repositories/analytics.py
- backend/app/services/metrics.py
- backend/tests/test_analytics.py
- backend/tests/test_analytics_live.py

Existing files proposed for minimal extension:

- backend/app/main.py: register the new router and recognize its validated
  query fields in sanitized error details.
- backend/app/schemas.py: add the three response models and an explicit verified
  publication allowlist while retaining withholding for disputed metrics.
- backend/app/queries.py: add endpoint-specific performance query models.
- backend/app/services/policy.py: declare the limited release allowlist and
  definition versions; preserve unresolved issue statuses.
- backend/tests/test_policy.py: verify the allowlist boundary and blocked fields.
- backend/tests/test_api.py: keep its unknown-route regression by using the
  still-unimplemented players path instead of the newly approved overview path.

The Phase 2 routes and their response behavior remain compatible. Existing
analytics code, SQL files, data, reports, charts, original tests, root .env,
dependency locks, and database schema/content remain unchanged. No dependency
installation in the analytics/backend environments is needed for this extension.

## Acceptance before using numeric values in the frontend

- Unit checks for filters, identifiers, qualification, unsupported sorts,
  empty populations, super overs, non-striker dismissals and metric states.
- Read-only live comparisons against existing project artifacts for unfiltered
  counts/rates and independently grouped real deliveries for combined filters.
- HTTP contract checks for the three new routes and existing backend regressions.
- Explicit confirmation that M01..M04 remain withheld and no legacy files or
  database tables changed.

If approval is declined or pending, the frontend can still implement layout,
typed existing API access, supported filters, real fixture coverage and match
counts, and clearly unavailable Batting/Bowling states. It cannot truthfully
claim completion of the requested genuine batting/bowling analytics integration.

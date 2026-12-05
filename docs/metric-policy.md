# Proposed metric policy and known inconsistencies

Status: Phase 1 proposal, 18 October 2026. Confirmed findings below describe
the audited local code and artifacts. Canonical formulas and publication rules
are proposals requiring approval, implementation, and verification. Writing
this policy does not repair code, regenerate outputs, or validate MySQL.

## Evidence and publication status

The Phase 0 offline suite passed 27 tests. The database class and its two tests
did not execute because MySQL was unavailable. A separate connection attempt
returned error 2003. No live database metric or cross-source reconciliation is
verified. Historical database reports and saved SQL CSVs are not substitutes
for a current live check.

All proposed API definitions start unreleased. A metric can become available
only after approval of its definition, independent implementation checks, and
verification of the exact source population used. A successful unit suite does
not automatically validate untested fields. Preserve legacy artifacts as audit
evidence; do not silently overwrite them or label their disputed values correct.

## Confirmed issue register

### M01: ties removed from the denominator but retained as wins

Evidence: `src/team_analysis.py::team_record` and
`sql/team_queries.sql::team_win_records` calculate `win_pct_excl_ties` with
all wins in the numerator and `decided - tied` in the denominator. Comments
describe removing tied matches entirely. Phase 0 found seven teams with wins
from tied matches, so this is an observed population issue, not merely a
hypothetical edge case.

Withhold legacy `team_summary.csv.win_pct_excl_ties` and the saved SQL
`team_win_records.win_pct_excl_ties`, including any leaderboard or prose derived
from them. The proposed API metric of that name remains withheld until repair
or a separately approved implementation is verified. Renaming the legacy value
does not make it a correct tie-excluding rate.

### M02: inconsistent no-result denominators

Evidence: `src/team_analysis.py::team_first_vs_chasing` divides wins by all
recorded innings, and `team_by_season` divides by its innings-derived match
count. These populations include no-results. The corresponding SQL
`batting_first_vs_chasing` and `season_standings` exclude no-results from their
win-rate denominator. The overall Python team record also uses decided matches.
Phase 0 confirmed nine no-result matches in the local match artifact.

Withhold the legacy `win_pct` in `team_batting_first_vs_chasing.csv` and
`team_by_season.csv` from the web application. Withhold new API role/season
win rates until the shared denominator policy is approved and verified.
SQL alternatives are comparison evidence, not automatically certified values.
Role populations must also account for curtailed matches without a second
innings; they cannot be reconciled by blindly comparing row totals.

### M03: phase-contribution strike rates are missing

Evidence: `src/advanced_metrics.py::phase_contribution` builds a strike-rate
series indexed by `(player_id, batter)` but maps it using player_id alone.
Phase 0 inspected `data/output/phase_contribution.csv`: its powerplay, middle,
and death strike-rate columns are all missing across all 738 rows.

Withhold `powerplay_strike_rate`, `middle_strike_rate`, and `death_strike_rate`
from this artifact. Do not interpret the missing values as zero, interpolate
them, or silently substitute another export. Proposed phase strike rates may
be released only through an explicitly approved and verified implementation
with identity-safe joins. A valid rate elsewhere does not repair this file.

### M04: Python and SQL venue classifications are different methods

Evidence: `src/venue_analysis.py` uses mean innings run rates, medians from its
summary population, rounded relative components, and quantile cutoffs.
`sql/venue_queries.sql::venue_batting_index` uses pooled runs/balls, reference
medians after a ten-match eligibility restriction, and `NTILE(3)` assignment.
These differ in aggregation, reference population, rounding, and assignment;
the issue is broader than a label at a borderline cutoff. Phase 0 compared the
saved outputs and found one label disagreement among 22 comparable venues.

Withhold both legacy `venue_index` and `classification` as canonical web
metrics, including sorted lists and narrative claims based on their labels.
Neither source is selected as correct by this document. The candidate method
below is a new proposal, not a claim of equivalence to either legacy output.
Distinctly named raw quantities, such as pooled run rate or mean innings run
rate, may be assessed separately rather than collapsed into one ambiguous rate.

## Proposed match-outcome populations

Count each match once per team, using match records rather than delivery joins.
For one team's selected fixtures define:

- `N`: all selected matches.
- `A`: no-results, regardless of whether deliveries were bowled.
- `T`: regulation ties, including ties later resolved by a super over.
- `U`: ties without a recorded final winner; a subset of T.
- `W`: selected matches won by recorded final outcome, including resolved ties.
- `L`: selected matches lost by recorded final outcome, including resolved ties.
- `WT`: wins among regulation ties.

Validate mutually consistent flags and winner membership before calculation.
Proposed identities are `W + L + A + U = N` and `decided = W + L = N - A - U`.
Ties overlap wins/losses when resolved; do not add wins + losses + ties as if
they were disjoint categories. An unresolved tie is neither a loss nor a
no-result. The local dataset's handling of future unresolved ties must not be
assumed from its existing flags alone.

Proposed formulas:

```text
final_outcome_win_pct = 100 * W / (N - A - U)
win_pct_excl_ties     = 100 * (W - WT) / (N - A - T)
```

Return null/undefined for a zero denominator. The second formula removes tied
matches from both numerator and denominator. It is not `W / (decided - T)`.
Super-over winners remain final-outcome wins while regulation_result remains
tie. Do not award half-wins, infer a winner, or treat no-results as losses.

Apply the same populations independently to each season, franchise, venue,
opponent, and selected date range. A team season record includes all selected
fixtures even when that team did not complete a batting innings.

For batting-first/chasing outcome rates, derive roles from recorded regulation
innings. Denominator: decided selected matches with a known focal-team role.
Numerator: wins within that identical population. For venue chasing win rate,
use decided selected matches with an identifiable second-innings team and
count wins by that team. Missing roles are reported as excluded/unknown, not
invented. No-result runs can remain in descriptive scoring totals, with that
population disclosed, while being excluded from outcome-rate denominators.

The final-outcome formula is a proposed consistent policy. Even unaffected
legacy overall win_pct values are not automatically database-reconciled.

## Proposed delivery, innings, and super-over rules

- Retain raw super-over facts and the final match result. Exclude deliveries
  flagged as super overs from regulation batting, bowling, phase, scoring,
  consistency, and trend summaries. Show super-over innings separately in match
  detail. Identify them from recorded flags, not an assumed over number above
  twenty: a super over can itself start at over one.
- A legal delivery has both wides = 0 and noballs = 0. Economy and run-rate
  denominators use legal-ball counts. Do not use the count of delivery rows.
- The existing project defines a ball faced as wides = 0, so no-balls are
  included. Proposed web calculations preserve that explicit project convention
  pending approval and verification; this is not a claim of universal official
  scorekeeping equivalence. Do not silently substitute legal balls for balls
  faced or change the cleaning flag in Phase 1.
- Batter runs are runs off the bat. Team runs include recorded extras and
  penalties. Under the existing project rule, bowler runs conceded are runs off
  bat + wides + no-balls, excluding byes and leg-byes. Expose these as distinct
  quantities, not interchangeable meanings of `runs`.
- A batting innings includes recorded crease appearances by striker,
  non-striker, and dismissed player, including an appearance with zero balls
  faced. Matches played comes from squads, not batting or bowling appearances.
- Retired hurt and retired not out do not count as batter dismissals. Bowler
  wickets are limited to the existing configured kinds: bowled, caught, lbw,
  stumped, hit wicket, and caught and bowled. Run outs are never bowler wickets.
  Assign dismissal events to player_out_id. Keep team wickets, batter dismissals,
  and bowler wickets distinctly labeled and reconcile their definitions before
  releasing scorecards or phase averages.
- A batter dot is a faced ball with zero runs off the bat. The project's bowling
  dot flag is a legal delivery with zero total team runs. A legal bye therefore
  can be a batter dot without being a team-scoreless bowling dot. Name the
  bowling metric `team_scoreless_dot_pct` to expose this convention.
- Store balls as integers. Cricket display overs is quotient/remainder by six
  as a string; it is not decimal overs. Rate denominators use balls/6.
- Regulation phases are Powerplay overs 1..6, Middle 7..15, Death 16..20.
  Shortened innings retain the recorded over-based project phases; do not
  silently relabel them as official revised powerplay allocations. Reveal the
  presence of curtailed/DLS matches where relevant.

## Proposed descriptive formulas

Compute on the selected population at full precision, then round once for
display. Never average rounded rates or sum career averages across seasons.
Ratios with zero denominators are undefined, including a batting average for
an undismissed batter and bowling average/strike rate for a wicketless bowler.

```text
batting_average       = runs_off_bat / batter_dismissals
batting_strike_rate   = 100 * runs_off_bat / balls_faced
boundary_run_pct      = 100 * (4*fours + 6*sixes) / runs_off_bat
batter_dot_pct        = 100 * batter_dot_balls / balls_faced
bowling_economy       = 6 * bowler_runs_conceded / legal_balls
bowling_average       = bowler_runs_conceded / bowler_wickets
bowling_strike_rate   = legal_balls / bowler_wickets
team_scoreless_dot_pct = 100 * legal_team_scoreless_deliveries / legal_balls
pooled_run_rate       = 6 * total_team_runs / legal_balls
mean_innings_run_rate = arithmetic mean of defined individual innings run rates
```

The last two rates answer different questions and must not share an unlabeled
`average_run_rate` field. First-innings average score is the mean of recorded
first regulation innings totals, with curtailed/no-result inclusion disclosed.
For the project's lowest-score record convention, use only innings with at
least 60 legal balls. This is a dataset-specific eligibility rule, not a claim
to reproduce every official record, including short all-out innings.

Proposed phase strike rate is 100 * a player's runs in that phase / that
player's balls faced in that phase. Dismissal-based phase averages require
player_out-aware grouping. Whole-innings milestones and highest scores must
not be computed from partial phases and labeled as full-innings records.

For later advanced metrics, candidate definitions are:

- Consistency: max(0, 1 - sample standard deviation of regulation innings runs /
  mean innings runs), calculated before rounding. Undefined when mean is zero;
  report only with at least ten innings. It describes variability, not quality.
- Run contribution: player runs / team runs in the selected matches where the
  player was selected for that team, multiplied by 100. The denominator must use
  the same team and match scope, not the player's current club or the team's
  entire history.
- Team dependency: explicitly name a share of team batting runs if preserving
  the existing off-bat denominator. Source inspection shows team_dependency
  sums player batting runs for `team_runs`; that is not total team scoring
  including extras. Any total-team-run alternative needs a separate metric ID
  and approval. Do not silently change the denominator behind a familiar label.
- Trend: a fitted historical slope per season, using at least three qualifying
  seasons and at least three relevant innings in each. It is descriptive, not
  a forecast, and must not be extended into future seasons on charts.

These are candidates, not newly released metrics. M01..M04 release blocks remain
in force regardless of the presence of a formula in this section.

## Candidate venue normalization; unresolved design choice

For review, propose one reproducible method, distinct from both legacy methods:

1. Apply the requested season/date/team/result filters to regulation innings.
   For the reference population only, remove the focal venue and venue_id
   filters. Disclose those reference filters with the result.
2. Identify reference venues with at least ten distinct selected matches. Require
   at least three eligible reference venues and positive defined reference
   medians; otherwise the normalized metric is insufficient/undefined.
3. For each eligible venue compute mean first-innings score and pooled team
   run rate. Calculate medians over eligible reference venues only.
4. Compute the unrounded index as
   `0.6 * venue_mean_first / reference_median_first +
    0.4 * venue_pooled_rate / reference_median_pooled_rate`.
5. Compute reference index quantiles at 1/3 and 2/3 with linear interpolation.
   Index strictly below the lower cutoff is Bowling-friendly; strictly above
   the upper cutoff is Batting-friendly; all boundary/equal cases are Balanced.
   This preserves equal values together rather than forcing equal bucket sizes.
6. Venues below ten matches have null classification and insufficient_sample;
   do not assign a reputation-based class. Return reference population size,
   medians, cutoffs, and definition version once the final contract is approved.

The 0.6/0.4 weights are inherited design choices, not learned parameters or
evidence that one venue causes a scoring outcome. Labels are relative to a
filtered historical reference population and may change as that population
changes. M04 keeps the index and labels withheld until the method, response
metadata, implementation, and reconciliation tests are approved and verified.

## Proposed minimum samples and qualification

Existing source thresholds confirmed by inspection include 500 faced balls for
career strike-rate leaders, 30 dismissals for batting-average leaders, 500 legal
balls for economy/dot leaders, 30 wickets for bowling-average/strike-rate
leaders, 300 faced balls for phase batting leaders, 500 legal balls for phase
economy leaders, ten matches for venue classification, ten innings for
consistency, and three seasons with three innings each for trends.

Proposal: retain these as explicit initial publication thresholds, applied
after all relevant filters, rather than treating a career sample as sufficient
for a small selected subset:

- Batting strike rate, boundary share, and batter dot percentage: 500 balls
  faced; use 300 faced balls when phase-filtered.
- Batting average: 30 dismissals, including for a phase-selected population.
- Bowling economy and team-scoreless dot percentage: 500 legal balls, including
  within a selected phase.
- Bowling average and strike rate: 30 bowler-credited wickets.
- Team/role and venue chasing win percentages: ten eligible decided matches.
  This ten-match outcome threshold is a new proposal, not an existing tested rule.
- Venue first-innings average and pooled scoring rate: ten selected matches;
  classification also requires the eligible reference population above.
- Consistency and trend: thresholds specified in the advanced-metric section.

The boundary/dot and outcome publication thresholds extend existing conventions
and require approval. They are not confidence intervals or proof that a sample
is statistically representative. No predictive certainty is implied.

Counts and recorded scorecards remain visible for smaller samples, with their
population disclosed. Dashboard rates below the proposed minimum are
null/insufficient_sample. Single-match scorecards are a distinct population:
descriptive within-match rates use positive denominators with a small-sample
label rather than applying lifetime ranking minima. They still cannot display
disputed metrics. Volume lists retain counts; qualified rate lists exclude
unqualified players. Client overrides may raise, never lower, policy minima.
No threshold authorizes deriving unavailable data or publishing an M01..M04
field. In status precedence, unresolved issues are withheld even if their
sample is also too small; without an unresolved issue, a zero denominator is
undefined before evaluating a positive sample minimum.

## Required verification before later publication

After separate implementation approval, verify:

- Match populations with regulation wins/losses, resolved ties, unresolved ties,
  and no-results; zero denominators; curtailed matches and missing second innings.
- Exact M01 numerator/denominator exclusion and identical role/season policies
  across Python, SQL, and API projections.
- Player identity joins, zero-ball crease appearances, squad matches played,
  non-striker run outs, retired hurt, and wickets not credited to the bowler.
- Wides, no-balls, byes, leg-byes, penalties, repeated over/ball notation, and
  super-over exclusions; display overs versus numeric rate denominators.
- Correct M03 phase identity joins, missing-versus-zero handling, and phase
  totals/rates against independently grouped deliveries.
- M04 reference scope, weighted versus pooled quantities, tied cutoffs, minimum
  venue populations, rounding boundaries, and explicit expected differences
  from the preserved legacy files.
- Combined filters, minimum minus one/exact minimum, aggregation before
  pagination, stable ordering, and unavailable sources.
- Live MySQL facts and aggregate provenance against the corresponding local
  source snapshot. Required reconciliation cannot pass by skipping MySQL tests.

Use real project artifacts for integration reconciliation. Small constructed
edge-case records may be proposed as isolated test fixtures, clearly labeled
and never used as dashboard data. They do not substitute for real-source checks.
Any legacy correction or output regeneration requires a separately approved
change manifest; none is performed or authorized by Phase 1.

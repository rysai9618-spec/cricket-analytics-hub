# Proposed API contract

Status: Phase 1 proposal, 18 October 2026. All routes, types, defaults, and
examples below are specifications, not implemented or tested endpoints.
MySQL connectivity and database reconciliation have not succeeded. Metric
formulas and withholding rules are specified in `metric-policy.md`.

## Transport and scope

Proposed base path: `/api/v1`. Application endpoints use GET and return JSON.
No data upload, refresh, rebuild, arbitrary-query, prediction, or write endpoint
is proposed. Health checks do not initiate schema creation or data loading.
All timestamps use RFC 3339 UTC; match dates use `YYYY-MM-DD`. JSON numbers must
be finite. Missing values are null, never NaN, Infinity, fabricated zeros, or
strings such as `"N/A"`. Dates are not converted to midnight in the browser's
timezone. Counts are integers; rates carry explicit units.

The following TypeScript notation defines response shapes for discussion. It
is documentation only, not generated frontend code or example dashboard data.

## Identifiers

```ts
type PersonId = string; // Cricsheet registry ID: 8 lowercase alphanumeric chars
type MatchId = string;  // recorded Cricsheet match ID; preserve as an opaque string
type TeamId = number;   // positive MySQL dim_teams.team_id, scoped to a source snapshot
type VenueId = number;  // positive MySQL dim_venues.venue_id, scoped to a source snapshot

type PlayerRef = { person_id: PersonId; name: string };
type TeamRef = { team_id: TeamId; name: string };
type VenueRef = { venue_id: VenueId; name: string; city: string | null };
```

Do not expose an ambiguous public `player_id`. In Pandas outputs that name
often means a Cricsheet person ID; in MySQL it is an integer surrogate. Resolve
MySQL player keys through `dim_players.person_id` at the repository boundary.
Names are display/search values, not join keys. Canonical franchise and venue
names come from existing mappings; historical spellings remain audit context.

Team and venue surrogate IDs must come from the API lookup response, not
browser constants. They may change if an operator rebuilds the existing
database. Return source identity with lookup responses and reject invalid IDs;
never reinterpret a numeric ID as a name or a different key type. Match ID URL
segments must be bounded strings, never integers used in arithmetic.

## Common response and metric schemas

```ts
type Sample = {
  unit: "matches" | "innings" | "balls_faced" | "legal_balls" |
        "dismissals" | "wickets" | "seasons" | "venues" | "runs";
  count: number;
  minimum: number | null;
};
type MetricStatus = "available" | "undefined" | "insufficient_sample" | "withheld";
type Metric<T = number> = {
  metric_id: string;
  value: T | null;
  unit: string;
  status: MetricStatus;
  reason_code: string | null;
  sample: Sample;
  numerator: number | null;
  denominator: number | null;
  source_ids: string[];
  definition_version: string;
};
type AppliedFilters = {
  season: number[]; date_from: string | null; date_to: string | null;
  team_id: TeamId[]; venue_id: VenueId[];
  represented_team_id: TeamId[]; opponent_id: TeamId | null;
  phase: ("powerplay" | "middle" | "death")[];
  innings_no: number[]; // analytics accepts 1/2; match deliveries may select later innings
  result_type: ("win" | "tie" | "no_result")[];
  super_overs: "exclude" | "include" | "only";
};
type Source = {
  source_id: string; // response-local reference, not a path or connection string
  kind: "mysql" | "csv" | "report";
  label: string; // logical table/artifact/report name from a server allowlist
  snapshot_id: string | null;
  refreshed_at: string | null; // actual known source refresh, not request time
  coverage: { first_match_date: string | null; last_match_date: string | null };
  verification: "local_artifact_checked" | "database_read" | "reconciled" | "unverified";
  verified_at: string | null;
};
type Meta = {
  api_version: "v1";
  policy_version: string;
  generated_at: string;
  request_id: string;
  applied_filters: AppliedFilters;
  qualification: { metric_id: string; unit: Sample["unit"]; minimum: number }[];
  sources: Source[];
  warnings: { code: string; message: string; metric_ids: string[] }[];
};
type Response<T> = { data: T; meta: Meta };
type Page<T> = {
  items: T[];
  pagination: {
    page: number; page_size: number; total_items: number; total_pages: number;
    has_next: boolean; has_previous: boolean;
  };
};
```

A metric is `available` only after its formula and implementation have passed
their release gate. Every other status requires `value: null` and a reason.
`undefined` means a mathematical denominator is zero or a required quantity is
unknown; `insufficient_sample` means a stated minimum is unmet; `withheld`
means the definition, implementation, or source agreement is under review.
An empty data population is not a data outage. Additive counts may be zero;
undefined rates must remain null. Withheld values cannot be used for sorting,
rankings, chart positions, tooltip calculations, or narrative claims.

Metric IDs are stable and namespaced, such as `batting.average`,
`bowling.average`, and `team.win_pct`, even when their enclosing property is
simply `average` or `win_pct`. `team.win_pct` denotes the proposed
final_outcome_win_pct formula in the metric policy. Definition versions change
when population, formula, or qualification policy changes.

Numerators and denominators use unrounded values for defined ratios. For a
non-ratio metric, or one currently withheld, these fields may be null. A
metric's sample is its actual filtered population before pagination, even when
below its minimum. If a feature needs several minima, all are listed in
`meta.qualification`; the metric sample identifies the principal one.

`Source.verification` is specific to the source and checks actually performed.
`database_read` is not reconciliation. Unknown timestamps and snapshot IDs
remain null. Coverage describes the source snapshot; effective filters and
metric samples describe the selected subset. No credential values, hostnames,
absolute paths, stack traces, or connection URLs appear in these responses.

## Query filters and population semantics

Proposed `MatchScope` parameters:

- `season`: repeated integer parameters, OR within the parameter; no season
  means all observed seasons. A valid season with no records returns empty data.
- `date_from`, `date_to`: inclusive ISO dates; reject an inverted interval.
- `team_id`: repeated IDs; select matches involving any selected franchise.
- `venue_id`: repeated IDs; select matches at any selected ground.
- `result_type`: repeated `win`, `tie`, or `no_result`, based on regulation
  result flags. A super-over-resolved tie remains a `tie` for this filter.

Different parameters combine with AND. Repeated values are deduplicated and
normalized in `meta.applied_filters`. Cap repeated values at 50 per parameter.
Unknown entity IDs in query filters return 422; a valid combination with no
matches returns 200 with an empty population. Unknown query names are rejected.
An empty filter array in metadata means no restriction on that dimension;
unsupplied scalar filters are null. Analytics metadata reports super_overs as
exclude; complete match-detail metadata reports include because its response
explicitly separates the two innings populations.

`team_id` always restricts the fixture population. Consequently a batting
leaderboard for those matches initially includes players from both sides.
Where supported, `represented_team_id` further restricts the franchise for
which a performance was recorded. Do not identify that franchise using a
player's latest or current club. Squad-based matches played uses the selected
player/team/match relationship, even when the player did not bat or bowl.

Proposed `PerformanceScope` parameters:

- `represented_team_id`: repeated franchise IDs on batting, bowling, and player
  performance endpoints only, combined with MatchScope.
- `phase`: repeated `powerplay`, `middle`, `death`; applies to regulation
  delivery-based performances, not match outcomes.
- `innings_no`: repeated `1` and/or `2`; restricts regulation performances.
- `opponent_id`: a single team ID on player detail and focal-team detail only.
  For a player it is the opposing side of that player's represented team; for
  a focal team it is the other side of its fixture.

Performance filters restrict runs, balls, dismissals, and performance innings.
Squad matches played remains a fixture-based count, explicitly labeled as such.
Phase-filtered runs and averages must be labeled as phase performance, not a
full-innings or career record. A batter dismissal is assigned to the dismissed
person, including a non-striker run out, rather than automatically to the
striker. Filters must not turn partial-innings scores into full-innings records.

All analytics endpoints exclude super-over deliveries. The only proposed
`super_overs` query parameter is on the match-deliveries endpoint, with default
`exclude` and alternatives `include` and `only`. Match detail separates
regulation and super-over innings structurally. Final match outcomes can still
include super-over winners; this does not add super-over runs to career totals.

No endpoint may silently drop an accepted filter for one of its output blocks.
Reference populations for venue normalization are the one explicit exception:
their independent `reference_filters` are returned as specified below.

## Pagination, qualification, search, and sorting

Paginated collections use `page` (default 1, integer >= 1) and `page_size`
(default 25, range 1..100). `total_items` counts rows after match/performance
filters and eligibility rules, before pagination. `total_pages` is
`ceil(total_items / page_size)` and is zero for no results. Out-of-range pages
return an empty items array with accurate totals; `has_previous` is true only
when an earlier populated page exists, and `has_next` when a later page exists.

Sorting precedes slicing. `sort` accepts one endpoint-allowlisted field and
`order` is `asc` or `desc`. Null metrics sort last in either direction. Append
an ascending stable identifier as the tie breaker. Match default ordering is
match date descending, then match ID ascending. Player directory default is
name ascending, then person ID. Batting defaults to runs descending; bowling
to wickets descending; teams to wins descending; venues to matches descending.
Sorting on withheld metrics returns 422 `METRIC_UNAVAILABLE`. A response must
not claim stable pagination across changing source snapshots.

Proposed sort allowlists are batting: runs, balls_faced, average, strike_rate,
boundary_run_pct, batter_dot_pct; bowling: wickets, legal_balls, economy,
average, strike_rate, team_scoreless_dot_pct; teams: matches, wins, win_pct,
win_pct_excl_ties; venues: matches, average_first_innings_score, pooled_run_rate,
chasing_win_pct, venue_index; player directory: name; matches: match_date.
Fields still withheld remain invalid sort choices despite their inclusion in
the eventual allowlist. Collection sort values refer to the enclosing row's
metric property and never arbitrary SQL expressions.

Player-directory `q` is a trimmed, case-insensitive substring search, length
1..100 when supplied, applied to existing display names and recorded variants.
Never concatenate it into SQL. Empty or oversized search strings return 422.

Batting and bowling lists accept `view=volume|qualified_rate` (default volume).
Volume views retain observed players and available counts; rate metrics below
their publication minimum are null with `insufficient_sample`. Qualified-rate
views require `sort` to name a supported rate and exclude rows failing that
rate's minimum. They cannot return a disputed rate leaderboard. Effective
minima follow `metric-policy.md`; proposed `min_balls_faced`, `min_dismissals`,
`min_legal_balls`, and `min_wickets` overrides may only increase the applicable
policy minimum. Inapplicable overrides return 422. Profiles retain counts
without pretending that every player qualifies for every rate leaderboard.

## Endpoint catalog and response schemas

All paths below are relative to `/api/v1`. Collection types use the common
`Response<Page<T>>` envelope. Bounded series use the filters' observed seasons
or the three regulation phases and are not independently paginated.

```ts
type Phase = "powerplay" | "middle" | "death";
type BattingMetrics = {
  matches_played: Metric; innings: Metric; runs: Metric; balls_faced: Metric;
  dismissals: Metric; fours: Metric; sixes: Metric;
  average: Metric; strike_rate: Metric; boundary_run_pct: Metric; batter_dot_pct: Metric;
};
type BowlingMetrics = {
  matches_played: Metric; innings: Metric; legal_balls: Metric;
  runs_conceded: Metric; wickets: Metric; economy: Metric;
  average: Metric; strike_rate: Metric; team_scoreless_dot_pct: Metric;
};
type TeamMetrics = {
  matches: Metric; wins: Metric; losses: Metric; ties: Metric;
  no_results: Metric; unresolved_ties: Metric; decided_matches: Metric;
  win_pct: Metric; win_pct_excl_ties: Metric;
  regulation_runs: Metric; legal_balls: Metric; pooled_run_rate: Metric;
};
type VenueMetrics = {
  matches: Metric; average_first_innings_score: Metric;
  pooled_run_rate: Metric; chasing_win_pct: Metric; venue_index: Metric;
  classification: Metric<"Batting-friendly" | "Balanced" | "Bowling-friendly">;
};
type BattingRow = { player: PlayerRef; metrics: BattingMetrics };
type BowlingRow = { player: PlayerRef; metrics: BowlingMetrics };
type TeamRow = { team: TeamRef; metrics: TeamMetrics };
type VenueRow = { venue: VenueRef; metrics: VenueMetrics };
type VenueReference = {
  reference_filters: AppliedFilters;
  eligible_venues: number | null;
  median_first_innings_score: number | null;
  median_pooled_run_rate: number | null;
  lower_index_cutoff: number | null; upper_index_cutoff: number | null;
  definition_version: string;
  status: MetricStatus;
};
type VenueCollection = Page<VenueRow> & { reference: VenueReference };
type PhaseRow = {
  phase: Phase; runs: Metric; legal_balls: Metric; bowler_wickets: Metric;
  batter_dismissals: Metric; run_rate: Metric;
};
type Overview = {
  totals: { matches: Metric; players_in_squads: Metric; venues: Metric; regulation_runs: Metric };
  seasons: { season: number; matches: Metric; regulation_runs: Metric; pooled_run_rate: Metric }[];
  phases: PhaseRow[];
};
type PlayerProfile = {
  player: PlayerRef; batting: BattingMetrics; bowling: BowlingMetrics;
  batting_by_season: { season: number; metrics: BattingMetrics }[];
  bowling_by_season: { season: number; metrics: BowlingMetrics }[];
  batting_by_phase: { phase: Phase; metrics: BattingMetrics }[];
  bowling_by_phase: { phase: Phase; metrics: BowlingMetrics }[];
  advanced: { consistency_score: Metric; run_contribution_pct: Metric };
};
type TeamProfile = TeamRow & {
  seasons: { season: number; metrics: TeamMetrics }[];
  roles: { role: "batting_first" | "chasing"; matches: Metric; win_pct: Metric }[];
  phases: { batting: PhaseRow[]; bowling: PhaseRow[] };
};
type VenueProfile = VenueRow & {
  seasons: { season: number; metrics: VenueMetrics; reference: VenueReference }[];
  phases: PhaseRow[];
  reference: VenueReference;
};
type MatchRow = {
  match_id: MatchId; season: number; match_date: string; venue: VenueRef;
  team1: TeamRef; team2: TeamRef; winner: TeamRef | null;
  regulation_result: "win" | "tie" | "no_result";
  has_super_over: boolean; method: string | null;
  margin_runs: number | null; margin_wickets: number | null;
};
type InningsScore = {
  innings_no: number; batting_team: TeamRef; bowling_team: TeamRef;
  runs: Metric; wickets: Metric; legal_balls: Metric;
  overs_display: string | null; is_super_over: boolean;
  batting: BattingRow[]; bowling: BowlingRow[];
};
type MatchDetail = MatchRow & {
  toss_winner: TeamRef | null; toss_decision: "bat" | "field" | null;
  regulation_innings: InningsScore[]; super_over_innings: InningsScore[];
  player_of_match: PlayerRef | null;
  player_of_match_status: "available" | "not_recorded" | "source_unavailable";
};
type Delivery = {
  match_id: MatchId; innings_no: number; delivery_seq: number;
  over_no: number; ball_in_over: number; is_super_over: boolean;
  batter: PlayerRef; non_striker: PlayerRef | null; bowler: PlayerRef;
  runs_off_bat: number; runs_extras: number; runs_total: number;
  wides: number; noballs: number; byes: number; legbyes: number; penalty: number;
  is_legal_delivery: boolean; is_ball_faced: boolean;
  wicket_kind: string | null; player_out: PlayerRef | null;
};
```

- `GET /health/live`: process liveness only. Returns
  `{status: "ok", api_version: "v1"}` without querying MySQL.
- `GET /health/ready`: bounded source readiness checks. Returns 200
  `{status: "ready", database: "reachable", reconciliation: "unverified"|"verified"}`
  only when required data sources and schema are usable; otherwise 503 error
  envelope. Connectivity alone cannot set reconciliation to verified.
- `GET /filters`: accepts MatchScope; returns `Response<{seasons: number[];
  teams: TeamRef[]; venues: VenueRef[]}>` for the selected fixture population.
  Phase options are fixed contract enums. Player lookup is paginated separately.
- `GET /overview`: accepts MatchScope; returns `Response<Overview>`. Counts
  distinct matches and participants, not delivery rows or sums of player counts.
- `GET /batting`: accepts MatchScope, PerformanceScope except opponent_id,
  batting qualification parameters, and pagination/sort; returns BattingRow page.
- `GET /bowling`: same support, with bowling qualification parameters; returns
  BowlingRow page. Legal balls remain numeric; overs notation is display-only.
- `GET /players`: accepts MatchScope, q, pagination and name sort; returns
  PlayerRef page, including selected squad participants without batting records.
- `GET /players/compare`: accepts exactly two distinct repeated `person_id`
  parameters, MatchScope and PerformanceScope; returns `Response<{players:
  [PlayerProfile, PlayerProfile]}>` in requested order. Missing players return
  404; no automatic player substitution. Register before the dynamic detail path.
- `GET /players/{person_id}`: accepts MatchScope and PerformanceScope; returns
  `Response<PlayerProfile>`. A known player with no selected performances has
  zero applicable counts, null undefined rates, and empty series, not 404.
- `GET /teams`: accepts MatchScope, pagination and team metric sort; returns
  TeamRow page for teams participating in the selected fixtures. PerformanceScope
  is unsupported because this collection includes full-match outcome records.
- `GET /teams/{team_id}`: accepts MatchScope and opponent_id; returns
  `Response<TeamProfile>`. Its path adds a focal-team restriction; AND semantics
  still apply. Outcome rates never use delivery or innings rows as denominators.
- `GET /venues`: accepts MatchScope, pagination and venue metric sort; returns
  `Response<VenueCollection>`. The release gate for index and classification
  still applies; the reference population is computed before pagination.
- `GET /venues/{venue_id}`: accepts MatchScope; returns `Response<VenueProfile>`.
  Proposed normalization reference removes only venue_id restrictions (including
  the focal venue path) while retaining season, date, team and result filters.
  Return those `reference_filters` explicitly. This proposed rule is not yet an
  approved classification method; see `metric-policy.md`.
- `GET /matches`: accepts MatchScope, pagination, and match_date sort; returns
  MatchRow page. Margins and methods retain nulls and original recorded context.
- `GET /matches/{match_id}`: no analytical filters; returns
  `Response<MatchDetail>` for the complete recorded match. Innings scorecards
  show recorded counts; lifetime leaderboard minima do not suppress scorecards.
  Raw match innings numbers are retained for super overs. It does not invent
  target adjustments, player-of-match records, or missing innings.
- `GET /matches/{match_id}/deliveries`: accepts pagination, optional positive
  innings_no (including recorded super-over innings), and super_overs; returns
  Delivery page ordered by innings_no then delivery_seq. Filtering contradictions
  that select no deliveries return an empty page. Natural identity is
  `(match_id, innings_no, delivery_seq)`; over/ball notation can repeat.
- `GET /methodology`: no filters; returns `Response<{definitions:
  MetricDefinition[]; issues: KnownIssue[]}>` using the schemas below.
- `GET /insights`: accepts MatchScope; returns `Response<{items: Insight[]}>`.
  Existing static report prose is labeled with its original scope. It cannot
  masquerade as an insight for newly selected filters or rely on withheld values.

```ts
type MetricDefinition = {
  metric_id: string; label: string; unit: string; formula: string;
  population: string; minimum_samples: {unit: Sample["unit"]; minimum: number}[];
  release_status: "proposed" | "withheld" | "verified";
  definition_version: string; issue_ids: string[];
};
type KnownIssue = {
  issue_id: string; summary: string; affected_metric_ids: string[];
  status: "unresolved" | "approved_for_repair" | "verified_resolved";
};
type Insight = {
  title: string; text: string; scope: AppliedFilters;
  coverage: {first_match_date: string | null; last_match_date: string | null};
  metric_ids: string[]; source_ids: string[];
  kind: "observed_finding" | "hypothesis";
};
```

All definitions remain proposed or withheld at the end of Phase 1; this
document does not mark any web implementation verified. For paginated venue
rows, the shared reference object discloses the population and cutoffs. A venue
profile's season rows carry their own season-specific reference objects. While
M04 is unresolved, reference status is withheld and its calculated numeric
fields remain null, alongside withheld index and classification values.
For team phases, batting rows describe the focal team's batting innings and
bowling rows describe innings bowled by that team. `bowler_wickets` always
means credited bowling dismissals within that particular innings population.

## Errors and partial availability

```ts
type ErrorResponse = {
  error: {
    code: "INVALID_QUERY" | "NOT_FOUND" | "METRIC_UNAVAILABLE" |
          "DATA_SOURCE_UNAVAILABLE" | "DATA_INCONSISTENT" | "INTERNAL_ERROR";
    message: string;
    request_id: string;
    details: {field: string; code: string; message: string}[];
    retryable: boolean;
  };
};
```

- 422 INVALID_QUERY: malformed IDs/dates, unsupported filters, invalid ranges,
  pagination, search, qualification overrides, or sort fields. Details never
  echo secrets or arbitrary raw inputs.
- 422 METRIC_UNAVAILABLE: sorting/ranking specifically requests a withheld rate.
- 404 NOT_FOUND: a valid path identifier or comparison player does not exist.
- 503 DATA_SOURCE_UNAVAILABLE: required database/artifact absent, unreachable,
  or timed out. Never substitute an empty success or fabricated metrics.
- 503 DATA_INCONSISTENT: required joins, source correspondence, or invariants
  fail and a truthful response cannot be assembled. Do not conceal discrepancies.
- 500 INTERNAL_ERROR: unexpected failure with a sanitized message. Keep internal
  diagnostic details server-side without exposing credentials or connection URLs.

No matching results is 200, not 404 or 503. An optional disputed metric can be
null/withheld in an otherwise successful response with an explicit warning.
Required core data failing makes the endpoint fail; it is not enough to attach
a warning while returning unrelated cached data. The UI must distinguish
loading, empty selection, undefined, insufficient sample, withheld, and source
failure states. Responses never imply that a skipped check passed.

// Wire contracts mirror the approved FastAPI models. Dates remain calendar strings.
export type ResultType = 'win' | 'tie' | 'no_result';
export type Phase = 'powerplay' | 'middle' | 'death';
export interface TeamRef { team_id: number; name: string }
export interface VenueRef { venue_id: number; name: string; city: string | null }
export interface PlayerRef { person_id: string; name: string }
export interface Sample { unit: 'matches'|'innings'|'balls_faced'|'legal_balls'|'dismissals'|'wickets'|'seasons'|'venues'|'runs'; count: number; minimum: number | null }
export interface Metric<T = number> {
  metric_id: string; value: T | null; unit: string;
  status: 'available'|'undefined'|'insufficient_sample'|'withheld'; reason_code: string | null;
  sample: Sample; numerator: number | null; denominator: number | null;
  source_ids: string[]; definition_version: string;
}
export interface MatchScope { season: number[]; team_id: number[]; venue_id: number[]; date_from: string | null; date_to: string | null; result_type: ResultType[] }
export interface AppliedFilters extends MatchScope { represented_team_id: number[]; opponent_id: number | null; phase: Phase[]; innings_no: number[]; super_overs: 'exclude'|'include'|'only' }
export interface Source { source_id: string; kind: 'mysql'|'csv'|'report'; label: string; snapshot_id: string | null; refreshed_at: string | null; coverage: { first_match_date: string | null; last_match_date: string | null }; verification: 'local_artifact_checked'|'database_read'|'reconciled'|'unverified'; verified_at: string | null }
export interface Meta { api_version: 'v1'; policy_version: string; generated_at: string; request_id: string; applied_filters: AppliedFilters; qualification: {metric_id: string; unit: Sample['unit']; minimum: number}[]; sources: Source[]; warnings: {code: string; message: string; metric_ids: string[]}[] }
export interface ApiResponse<T> { data: T; meta: Meta }
export interface Pagination { page: number; page_size: number; total_items: number; total_pages: number; has_next: boolean; has_previous: boolean }
export interface Page<T> { items: T[]; pagination: Pagination }
export interface FilterOptions { seasons: number[]; teams: TeamRef[]; venues: VenueRef[] }
export interface ReadyResponse { status: 'ready'; database: 'reachable'; reconciliation: 'unverified' }
export interface ErrorResponse { error: { code: string; message: string; request_id: string; details: {field: string; code: string; message: string}[]; retryable: boolean } }
export interface BattingMetrics { matches_played: Metric; innings: Metric; runs: Metric; balls_faced: Metric; dismissals: Metric; fours: Metric; sixes: Metric; average: Metric; strike_rate: Metric; boundary_run_pct: Metric; batter_dot_pct: Metric }
export interface BowlingMetrics { matches_played: Metric; innings: Metric; legal_balls: Metric; runs_conceded: Metric; wickets: Metric; economy: Metric; average: Metric; strike_rate: Metric; team_scoreless_dot_pct: Metric }
export interface BattingRow { player: PlayerRef; metrics: BattingMetrics }
export interface BowlingRow { player: PlayerRef; metrics: BowlingMetrics }
export interface PhaseRow { phase: Phase; runs: Metric; legal_balls: Metric; bowler_wickets: Metric; batter_dismissals: Metric; run_rate: Metric }
export interface Overview { totals: { matches: Metric; players_in_squads: Metric; venues: Metric; regulation_runs: Metric }; seasons: {season: number; matches: Metric; regulation_runs: Metric; pooled_run_rate: Metric}[]; phases: PhaseRow[] }
export interface MatchRow { match_id: string; season: number; match_date: string; venue: VenueRef; team1: TeamRef; team2: TeamRef; winner: TeamRef | null; regulation_result: ResultType; has_super_over: boolean; method: string | null; margin_runs: number | null; margin_wickets: number | null }
export interface PerformanceOptions { represented_team_id?: number[]; phase?: Phase[]; innings_no?: number[]; page?: number; page_size?: number; sort?: string; order?: 'asc'|'desc'; view?: 'volume'|'qualified_rate' }
export interface CollectionOptions { page?: number; page_size?: number; order?: 'asc'|'desc' }
export interface PlayerOptions { represented_team_id?: number[]; opponent_id?: number; phase?: Phase[]; innings_no?: number[] }
export interface PlayerDirectoryOptions extends CollectionOptions { q?: string; sort?: 'name' }
export interface TeamOptions extends CollectionOptions { sort?: 'matches'|'wins' }
export interface VenueOptions extends CollectionOptions { sort?: 'matches'|'average_first_innings_score'|'pooled_run_rate' }
export interface MatchOptions extends CollectionOptions { sort?: 'match_date' }
export interface PlayerProfile {
  player: PlayerRef; batting: BattingMetrics; bowling: BowlingMetrics;
  batting_by_season: {season:number;metrics:BattingMetrics}[];
  bowling_by_season: {season:number;metrics:BowlingMetrics}[];
  batting_by_phase: {phase:Phase;metrics:BattingMetrics}[];
  bowling_by_phase: {phase:Phase;metrics:BowlingMetrics}[];
  advanced: {consistency_score:Metric;run_contribution_pct:Metric};
}
export interface PlayerComparison { players: [PlayerProfile,PlayerProfile] }
export interface TeamMetrics { matches:Metric;wins:Metric;losses:Metric;ties:Metric;no_results:Metric;unresolved_ties:Metric;decided_matches:Metric;win_pct:Metric;win_pct_excl_ties:Metric;regulation_runs:Metric;legal_balls:Metric;pooled_run_rate:Metric }
export interface TeamRow { team:TeamRef;metrics:TeamMetrics }
export interface TeamProfile extends TeamRow { seasons:{season:number;metrics:TeamMetrics}[];roles:{role:'batting_first'|'chasing';matches:Metric;win_pct:Metric}[];phases:{batting:PhaseRow[];bowling:PhaseRow[]} }
export interface VenueMetrics { matches:Metric;average_first_innings_score:Metric;pooled_run_rate:Metric;chasing_win_pct:Metric;venue_index:Metric;classification:Metric<'Batting-friendly'|'Balanced'|'Bowling-friendly'> }
export interface VenueRow { venue:VenueRef;metrics:VenueMetrics }
export interface VenueReference { reference_filters:AppliedFilters;eligible_venues:number|null;median_first_innings_score:number|null;median_pooled_run_rate:number|null;lower_index_cutoff:number|null;upper_index_cutoff:number|null;definition_version:string;status:'withheld' }
export interface VenueCollection extends Page<VenueRow> { reference:VenueReference }
export interface VenueProfile extends VenueRow { seasons:{season:number;metrics:VenueMetrics;reference:VenueReference}[];phases:PhaseRow[];reference:VenueReference }
export interface InningsScore { innings_no:number;batting_team:TeamRef;bowling_team:TeamRef;runs:Metric;wickets:Metric;legal_balls:Metric;overs_display:string|null;is_super_over:boolean;batting:BattingRow[];bowling:BowlingRow[] }
export interface MatchDetail extends MatchRow { toss_winner:TeamRef|null;toss_decision:'bat'|'field'|null;regulation_innings:InningsScore[];super_over_innings:InningsScore[];player_of_match:PlayerRef|null;player_of_match_status:'source_unavailable' }
export interface Insight { title:string;text:string;scope:AppliedFilters;coverage:Source['coverage'];metric_ids:string[];source_ids:string[];kind:'observed_finding' }
export interface Insights { items:Insight[] }
export interface MetricDefinition { metric_id:string;label:string;unit:string;formula:string;population:string;minimum_samples:{unit:Sample['unit'];minimum:number}[];release_status:'proposed'|'withheld'|'verified';definition_version:string;issue_ids:string[] }
export interface KnownIssue { issue_id:string;summary:string;affected_metric_ids:string[];status:'unresolved' }
export interface Methodology { definitions:MetricDefinition[];issues:KnownIssue[] }
export const EMPTY_SCOPE: MatchScope = {season: [], team_id: [], venue_id: [], date_from: null, date_to: null, result_type: []};

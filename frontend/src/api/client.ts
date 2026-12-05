import type { ApiResponse, BattingRow, BowlingRow, FilterOptions, MatchRow, MatchScope, Overview, Page, PerformanceOptions, ReadyResponse, PlayerDirectoryOptions, PlayerOptions, PlayerRef, PlayerProfile, PlayerComparison, TeamOptions, TeamRow, TeamProfile, VenueOptions, VenueCollection, VenueProfile, MatchOptions, MatchDetail, Insights, Methodology } from './types';

export class ApiError extends Error {
  constructor(public code: string, message: string, public requestId: string | null = null) { super(message); this.name = 'ApiError'; }
}
const messages: Record<string,string> = {
  INVALID_QUERY: 'These filters could not be applied. Check the selection and date range.',
  NOT_FOUND: 'The requested record or endpoint was not found in the running backend.',
  METRIC_UNAVAILABLE: 'This metric is unavailable for the selected scope. Choose another sort.',
  DATA_SOURCE_UNAVAILABLE: 'The database is unavailable. Check the backend connection and try again.',
  DATA_INCONSISTENT: 'The selected source could not be reconciled. Its values have not been displayed.',
};
export function serialize(scope: MatchScope, extra: PerformanceOptions & {q?:string;person_id?:string[];opponent_id?:number} = {}): URLSearchParams {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries({...scope, ...extra})) {
    if (value == null || value === '') continue;
    if (Array.isArray(value)) [...new Set<string|number>(value)].forEach(v => params.append(key, String(v)));
    else params.set(key, String(value));
  }
  return params;
}
function object(value: unknown): value is Record<string,unknown> { return !!value && typeof value === 'object' && !Array.isArray(value); }
function contract(value: unknown, check: (data: unknown)=>boolean): void {
  if (!object(value) || !object(value.meta) || value.meta.api_version !== 'v1' || !Array.isArray(value.meta.sources) || !object(value.meta.applied_filters) || !check(value.data)) {
    throw new ApiError('INVALID_RESPONSE', 'The backend returned an unexpected response. No values were displayed.');
  }
}
export async function request<T>(path: string, params: URLSearchParams, signal: AbortSignal, check: (data: unknown)=>boolean): Promise<ApiResponse<T>> {
  const timeout = new AbortController();
  const cancel = () => timeout.abort();
  signal.addEventListener('abort', cancel, {once:true});
  if (signal.aborted) timeout.abort();
  const timer = setTimeout(cancel, 20000);
  try {
    const response = await fetch(`/api/v1/${path}${params.size ? `?${params}` : ''}`, {signal: timeout.signal, headers: {Accept: 'application/json'}});
    let body: unknown;
    try { body = await response.json(); } catch { throw new ApiError('INVALID_RESPONSE', 'The backend did not return JSON. Check that the API is running.'); }
    if (!response.ok) {
      const code = object(body) && object(body.error) && typeof body.error.code === 'string' ? body.error.code : 'HTTP_ERROR';
      const id = object(body) && object(body.error) && typeof body.error.request_id === 'string' && /^[a-f0-9]{32}$/.test(body.error.request_id) ? body.error.request_id : null;
      // Never reflect arbitrary exception text, HTML, or credentials from a server.
      throw new ApiError(code, messages[code] ?? 'The analytics request failed. Please try again.', id);
    }
    contract(body, check);
    return body as ApiResponse<T>;
  } catch (error) {
    if (signal.aborted) throw new DOMException('Request canceled', 'AbortError');
    if (error instanceof ApiError) throw error;
    throw new ApiError('NETWORK_ERROR', 'Cannot reach the analytics API. Start the backend and try again.');
  } finally { clearTimeout(timer); signal.removeEventListener('abort',cancel); }
}
const list = (data: unknown) => object(data) && Array.isArray(data.items) && object(data.pagination) && typeof data.pagination.total_items === 'number';
const ref = (data:unknown, key:string) => object(data) && typeof data.name==='string' && (key==='person_id'?typeof data[key]==='string':typeof data[key]==='number');
const metric = (data:unknown) => object(data) && typeof data.metric_id==='string' && typeof data.unit==='string' && ['available','undefined','insufficient_sample','withheld'].includes(String(data.status)) && object(data.sample) && (data.value===null || typeof data.value==='number' && Number.isFinite(data.value));
const metrics = (data:unknown, keys:string[]) => object(data) && keys.every(key=>metric(data[key]));
const battingKeys=['matches_played','innings','runs','balls_faced','dismissals','fours','sixes','average','strike_rate','boundary_run_pct','batter_dot_pct'];
const bowlingKeys=['matches_played','innings','legal_balls','runs_conceded','wickets','economy','average','strike_rate','team_scoreless_dot_pct'];
const teamKeys=['matches','wins','losses','ties','no_results','unresolved_ties','decided_matches','win_pct','win_pct_excl_ties','regulation_runs','legal_balls','pooled_run_rate'];
const venueKeys=['matches','average_first_innings_score','pooled_run_rate','chasing_win_pct','venue_index'];
const array = (data:unknown, check:(item:unknown)=>boolean) => Array.isArray(data) && data.every(check);
const series = (data:unknown, keys:string[], dimension:'season'|'phase') => array(data,r=>object(r)&&typeof r[dimension]===(dimension==='season'?'number':'string')&&metrics(r.metrics,keys));
const phaseRows = (data:unknown) => array(data,r=>object(r)&&typeof r.phase==='string'&&metrics(r,['runs','legal_balls','bowler_wickets','batter_dismissals','run_rate']));
const profile = (d:unknown) => object(d)&&ref(d.player,'person_id')&&metrics(d.batting,battingKeys)&&metrics(d.bowling,bowlingKeys)&&series(d.batting_by_season,battingKeys,'season')&&series(d.bowling_by_season,bowlingKeys,'season')&&series(d.batting_by_phase,battingKeys,'phase')&&series(d.bowling_by_phase,bowlingKeys,'phase')&&metrics(d.advanced,['consistency_score','run_contribution_pct']);
const teamRow = (d:unknown) => object(d)&&ref(d.team,'team_id')&&metrics(d.metrics,teamKeys);
const venueRow = (d:unknown) => object(d)&&ref(d.venue,'venue_id')&&metrics(d.metrics,venueKeys)&&object(d.metrics)&&object(d.metrics.classification);
const matchRow = (d:unknown) => object(d)&&typeof d.match_id==='string'&&typeof d.match_date==='string'&&typeof d.season==='number'&&ref(d.team1,'team_id')&&ref(d.team2,'team_id')&&ref(d.venue,'venue_id')&&['win','tie','no_result'].includes(String(d.regulation_result))&&(d.winner===null||ref(d.winner,'team_id'));
const innings = (d:unknown) => object(d)&&typeof d.innings_no==='number'&&ref(d.batting_team,'team_id')&&ref(d.bowling_team,'team_id')&&metrics(d,['runs','wickets','legal_balls'])&&array(d.batting,r=>object(r)&&ref(r.player,'person_id')&&metrics(r.metrics,battingKeys))&&array(d.bowling,r=>object(r)&&ref(r.player,'person_id')&&metrics(r.metrics,bowlingKeys));
export const api = {
  filters: (scope:MatchScope, signal:AbortSignal) => request<FilterOptions>('filters',serialize(scope),signal,d=>object(d)&&Array.isArray(d.seasons)&&Array.isArray(d.teams)&&Array.isArray(d.venues)),
  overview: (scope:MatchScope, signal:AbortSignal) => request<Overview>('overview',serialize(scope),signal,d=>object(d)&&object(d.totals)&&Array.isArray(d.seasons)&&Array.isArray(d.phases)),
  batting: (scope:MatchScope, options:PerformanceOptions, signal:AbortSignal) => request<Page<BattingRow>>('batting',serialize(scope,options),signal,list),
  bowling: (scope:MatchScope, options:PerformanceOptions, signal:AbortSignal) => request<Page<BowlingRow>>('bowling',serialize(scope,options),signal,list),
  matches: (scope:MatchScope,signal:AbortSignal) => request<Page<MatchRow>>('matches',serialize(scope,{page_size:5}),signal,list),
  matchList: (scope:MatchScope,options:MatchOptions,signal:AbortSignal) => request<Page<MatchRow>>('matches',serialize(scope,options),signal,d=>list(d)&&object(d)&&array(d.items,matchRow)),
  players: (scope:MatchScope,options:PlayerDirectoryOptions,signal:AbortSignal) => request<Page<PlayerRef>>('players',serialize(scope,options),signal,d=>list(d)&&object(d)&&array(d.items,r=>ref(r,'person_id'))),
  player: (id:string,scope:MatchScope,options:PlayerOptions,signal:AbortSignal) => request<PlayerProfile>(`players/${encodeURIComponent(id)}`,serialize(scope,options),signal,profile),
  compare: (ids:[string,string],scope:MatchScope,options:PlayerOptions,signal:AbortSignal) => request<PlayerComparison>('players/compare',serialize(scope,{...options,person_id:ids}),signal,d=>object(d)&&Array.isArray(d.players)&&d.players.length===2&&d.players.every(profile)),
  teams: (scope:MatchScope,options:TeamOptions,signal:AbortSignal) => request<Page<TeamRow>>('teams',serialize(scope,options),signal,d=>list(d)&&object(d)&&array(d.items,teamRow)),
  team: (id:number,scope:MatchScope,options:{opponent_id?:number},signal:AbortSignal) => request<TeamProfile>(`teams/${id}`,serialize(scope,options),signal,d=>teamRow(d)&&object(d)&&series(d.seasons,teamKeys,'season')&&Array.isArray(d.roles)&&object(d.phases)&&phaseRows(d.phases.batting)&&phaseRows(d.phases.bowling)),
  venues: (scope:MatchScope,options:VenueOptions,signal:AbortSignal) => request<VenueCollection>('venues',serialize(scope,options),signal,d=>list(d)&&object(d)&&array(d.items,venueRow)&&object(d.reference)),
  venue: (id:number,scope:MatchScope,signal:AbortSignal) => request<VenueProfile>(`venues/${id}`,serialize(scope),signal,d=>venueRow(d)&&object(d)&&series(d.seasons,venueKeys,'season')&&phaseRows(d.phases)&&object(d.reference)),
  match: (id:string,signal:AbortSignal) => request<MatchDetail>(`matches/${encodeURIComponent(id)}`,new URLSearchParams(),signal,d=>matchRow(d)&&object(d)&&array(d.regulation_innings,innings)&&array(d.super_over_innings,innings)&&d.player_of_match_status==='source_unavailable'),
  insights: (scope:MatchScope,signal:AbortSignal) => request<Insights>('insights',serialize(scope),signal,d=>object(d)&&array(d.items,r=>object(r)&&typeof r.title==='string'&&typeof r.text==='string'&&r.kind==='observed_finding'&&object(r.coverage)&&Array.isArray(r.metric_ids)&&Array.isArray(r.source_ids))),
  methodology: (signal:AbortSignal) => request<Methodology>('methodology',new URLSearchParams(),signal,d=>object(d)&&array(d.definitions,r=>object(r)&&typeof r.metric_id==='string'&&typeof r.formula==='string'&&typeof r.population==='string'&&Array.isArray(r.minimum_samples)&&Array.isArray(r.issue_ids)&&['verified','proposed','withheld'].includes(String(r.release_status)))&&array(d.issues,r=>object(r)&&typeof r.issue_id==='string'&&typeof r.summary==='string'&&Array.isArray(r.affected_metric_ids))),
  ready: async (signal:AbortSignal): Promise<ReadyResponse> => {
    try { const r=await fetch('/api/v1/health/ready',{signal}); if(!r.ok) throw new Error(); const body=await r.json(); if(body.status!=='ready'||body.database!=='reachable') throw new Error(); return body; }
    catch { throw new ApiError('UNAVAILABLE','Database connection unavailable'); }
  },
};

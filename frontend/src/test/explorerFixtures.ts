// Constructed contract fixtures for tests only. Runtime pages never import this file.
import { vi } from 'vitest';
import { api } from '../api/client';
import { EMPTY_SCOPE, type ApiResponse, type Metric, type PlayerProfile, type TeamProfile, type VenueProfile, type MatchDetail, type Methodology, type Page, type PlayerRef, type TeamRef, type VenueRef } from '../api/types';
export const playerA:PlayerRef={person_id:'aaaaaaaa',name:'Fixture A'};
export const playerB:PlayerRef={person_id:'bbbbbbbb',name:'Fixture B'};
export const teamA:TeamRef={team_id:101,name:'Fixture franchise A'};
export const teamB:TeamRef={team_id:202,name:'Fixture franchise B'};
export const ground:VenueRef={venue_id:301,name:'Fixture ground',city:null};
export function metric(id:string,value=1,status:Metric['status']='available'):Metric {
  return {metric_id:id,value:status==='available'?value:null,unit:'count',status,reason_code:status==='available'?null:'TEST_STATE',sample:{unit:'matches',count:2,minimum:status==='insufficient_sample'?10:null},numerator:value,denominator:1,source_ids:['analytics'],definition_version:'test-fixture'};
}
export function envelope<T>(data:T,kind:'mysql'|'report'='mysql'):ApiResponse<T> { return {data,meta:{api_version:'v1',policy_version:'test-fixture',generated_at:'2026-10-18T00:00:00Z',request_id:'a'.repeat(32),applied_filters:{...EMPTY_SCOPE,represented_team_id:[],opponent_id:null,phase:[],innings_no:[],super_overs:'exclude'},qualification:[],sources:[{source_id:'analytics',kind,label:'Test source',snapshot_id:null,refreshed_at:null,coverage:{first_match_date:null,last_match_date:null},verification:kind==='mysql'?'database_read':'unverified',verified_at:null}],warnings:[]}}; }
export function page<T>(items:T[],current=1,total=items.length):Page<T> {return {items,pagination:{page:current,page_size:25,total_items:total,total_pages:Math.ceil(total/25),has_next:current<Math.ceil(total/25),has_previous:current>1&&total>0}};}
export function profile(player=playerA):PlayerProfile {
  const batting={matches_played:metric('batting.matches_played'),innings:metric('batting.innings'),runs:metric('batting.runs',24),balls_faced:metric('batting.balls_faced',20),dismissals:metric('batting.dismissals'),fours:metric('batting.fours'),sixes:metric('batting.sixes'),average:metric('batting.average',24,'insufficient_sample'),strike_rate:metric('batting.strike_rate',120),boundary_run_pct:metric('batting.boundary_run_pct'),batter_dot_pct:metric('batting.batter_dot_pct')};
  const bowling={matches_played:metric('bowling.matches_played'),innings:metric('bowling.innings'),legal_balls:metric('bowling.legal_balls',12),runs_conceded:metric('bowling.runs_conceded',15),wickets:metric('bowling.wickets'),economy:metric('bowling.economy',7.5),average:metric('bowling.average',15),strike_rate:metric('bowling.strike_rate',12),team_scoreless_dot_pct:metric('bowling.team_scoreless_dot_pct')};
  return {player,batting,bowling,batting_by_season:[{season:2008,metrics:batting}],bowling_by_season:[{season:2008,metrics:bowling}],batting_by_phase:[{phase:'powerplay',metrics:{...batting,strike_rate:metric('batting.strike_rate',999999)}}],bowling_by_phase:[{phase:'powerplay',metrics:bowling}],advanced:{consistency_score:metric('batting.consistency_score',0,'withheld'),run_contribution_pct:metric('batting.run_contribution_pct',0,'withheld')}};
}
export function teamProfile(team=teamA):TeamProfile {
  const metrics={matches:metric('team.matches',2),wins:metric('team.wins'),losses:metric('team.losses'),ties:metric('team.ties'),no_results:metric('team.no_results',0),unresolved_ties:metric('team.unresolved_ties',0),decided_matches:metric('team.decided_matches',2),win_pct:metric('team.win_pct',999999),win_pct_excl_ties:metric('team.win_pct_excl_ties',999999),regulation_runs:metric('team.regulation_runs',100),legal_balls:metric('team.legal_balls',120),pooled_run_rate:metric('team.pooled_run_rate',5)};
  return {team,metrics,seasons:[{season:2008,metrics}],roles:[{role:'batting_first',matches:metric('team.matches'),win_pct:metric('team.role_win_pct',999999)}],phases:{batting:[],bowling:[]}};
}
export function venueProfile():VenueProfile {
  const metrics={matches:metric('venue.matches',2),average_first_innings_score:metric('venue.average_first_innings_score',100,'insufficient_sample'),pooled_run_rate:metric('venue.pooled_run_rate',5,'insufficient_sample'),chasing_win_pct:metric('venue.chasing_win_pct',999999),venue_index:metric('venue.venue_index',999999),classification:{...metric('venue.classification'),value:'Batting-friendly' as const}};
  const reference={reference_filters:envelope(null).meta.applied_filters,eligible_venues:null,median_first_innings_score:null,median_pooled_run_rate:null,lower_index_cutoff:null,upper_index_cutoff:null,definition_version:'test-fixture',status:'withheld' as const};
  return {venue:ground,metrics,seasons:[{season:2008,metrics,reference}],phases:[],reference};
}
export function matchDetail():MatchDetail {
  const makeInnings=(superOver:boolean)=>({innings_no:superOver?3:1,batting_team:teamA,bowling_team:teamB,runs:metric('match.innings_runs',superOver?6:24),wickets:metric('match.team_wickets',0),legal_balls:metric('match.legal_balls',superOver?6:20),overs_display:superOver?'1.0':'3.2',is_super_over:superOver,batting:[{player:playerA,metrics:profile().batting}],bowling:[{player:playerB,metrics:profile(playerB).bowling}]});
  return {match_id:'fixture-1',season:2008,match_date:'2008-04-18',venue:ground,team1:teamA,team2:teamB,winner:teamA,regulation_result:'tie',has_super_over:true,method:null,margin_runs:null,margin_wickets:null,toss_winner:null,toss_decision:null,regulation_innings:[makeInnings(false)],super_over_innings:[makeInnings(true)],player_of_match:null,player_of_match_status:'source_unavailable'};
}
export const methodology:Methodology={issues:['M01','M02','M03','M04'].map(issue_id=>({issue_id,summary:`Fixture unresolved issue ${issue_id}`,affected_metric_ids:['withheld.fixture'],status:'unresolved'})),definitions:[{metric_id:'overview.matches',label:'Fixture verified definition',unit:'count',formula:'COUNT(DISTINCT selected match_id)',population:'Selected regulation population',minimum_samples:[],release_status:'verified',definition_version:'test-fixture',issue_ids:[]},{metric_id:'team.win_pct_excl_ties',label:'Fixture disputed definition',unit:'percent',formula:'DO NOT PUBLISH THIS FORMULA',population:'Candidate only',minimum_samples:[],release_status:'verified',definition_version:'test-fixture',issue_ids:['M01']}]};
export function foundation() {
  vi.spyOn(api,'ready').mockResolvedValue({status:'ready',database:'reachable',reconciliation:'unverified'});
  vi.spyOn(api,'filters').mockResolvedValue(envelope({seasons:[2008,2009],teams:[teamA,teamB],venues:[ground]}));
}

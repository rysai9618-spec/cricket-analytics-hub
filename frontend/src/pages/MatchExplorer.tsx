import { useState } from 'react';
import { Link, useLocation, useParams } from 'react-router-dom';
import { api, serialize } from '../api/client';
import type { InningsScore } from '../api/types';
import { useWorkspace } from '../App';
import { useQuery } from '../hooks/useQuery';
import { Loading, Failure, Empty } from '../components/QueryState';
import { SourceNote } from '../components/SourceNote';
import { MetricCell } from '../components/MetricCard';
import { MetricTable, Notice, PageControls } from '../components/ExplorerParts';
import { useScopedPage } from '../hooks/useScopedPage';
import { recordedResult } from '../lib/matches';
import { dateText } from '../lib/metrics';

function Scorecard({innings,open}:{innings:InningsScore;open:boolean}) {
  const location=useLocation();
  const player=(id:string,name:string)=><Link className="text-link" to={{pathname:`/players/${encodeURIComponent(id)}`,search:location.search}}>{name}</Link>;
  return <details className="panel innings-card" open={open}><summary><span><span className="section-kicker">{innings.is_super_over?'SUPER OVER':'REGULATION'} · INNINGS {innings.innings_no}</span><strong>{innings.batting_team.name}</strong><small>Bowling: {innings.bowling_team.name}</small></span><span className="innings-total"><MetricCell metric={innings.runs}/> / <MetricCell metric={innings.wickets}/><small>{innings.overs_display??'Overs unavailable'} overs · <MetricCell metric={innings.legal_balls}/> legal balls</small></span></summary>
    <div className="panel-subheading"><h3>Batting performances</h3><p>Includes recorded zero-ball crease appearances. Dismissals are attributed to the dismissed person.</p></div><MetricTable title={`Innings ${innings.innings_no} batting scorecard`} first="Batter" columns={[{label:'Runs'},{label:'Balls faced'},{label:'4s'},{label:'6s'},{label:'Dismissals'},{label:'Strike rate',decimals:2}]} rows={innings.batting.map(r=>({key:r.player.person_id,label:player(r.player.person_id,r.player.name),metrics:[r.metrics.runs,r.metrics.balls_faced,r.metrics.fours,r.metrics.sixes,r.metrics.dismissals,r.metrics.strike_rate]}))}/>
    <div className="panel-subheading"><h3>Bowling performances</h3><p>Bowler wickets differ from team dismissals; conceded runs exclude byes and leg-byes.</p></div><MetricTable title={`Innings ${innings.innings_no} bowling scorecard`} first="Bowler" columns={[{label:'Legal balls'},{label:'Conceded runs'},{label:'Wickets'},{label:'Economy',decimals:2}]} rows={innings.bowling.map(r=>({key:r.player.person_id,label:player(r.player.person_id,r.player.name),metrics:[r.metrics.legal_balls,r.metrics.runs_conceded,r.metrics.wickets,r.metrics.economy]}))}/></details>;
}
function MatchRecord({id}:{id:string}) {
  const location=useLocation();const query=useQuery(`match:${id}`,s=>api.match(id,s));
  if(query.loading)return <Loading label="Loading recorded match"/>;if(query.error)return <Failure error={query.error} retry={query.retry}/>;if(!query.data)return null;
  const {data,meta}=query.data;
  return <div className="page-content"><Link className="text-link" to={{pathname:'/matches',search:location.search}}>← Back to fixture list</Link><article className="panel match-header"><span className="section-kicker">RECORDED MATCH · {data.match_id}</span><h2>{data.team1.name} <span className="muted-text">vs</span> {data.team2.name}</h2><p>{dateText(data.match_date)} · {data.venue.name} · Season {data.season}</p><strong className="result-line">{recordedResult(data)}</strong><dl className="match-facts"><div><dt>Toss</dt><dd>{data.toss_winner?`${data.toss_winner.name}${data.toss_decision?` elected to ${data.toss_decision}`:' · decision not recorded'}`:'Not recorded'}</dd></div><div><dt>Recorded method</dt><dd>{data.method??'Not recorded'}</dd></div><div><dt>Player of the match</dt><dd>Unavailable in the current source</dd></div><div><dt>Super over</dt><dd>{data.has_super_over?'Recorded separately below':'No super over recorded'}</dd></div></dl></article>
    <Notice title="Full recorded match, separate populations"><p>Shared fixture filters apply to the list, not this recorded match detail. Regulation and super-over scorecards are separate. Match rates use positive denominators, not career minima. Delivery-level dismissal descriptions and player-of-match awards are not supplied; nothing is inferred.</p></Notice>
    <section className="page-content" aria-label="Regulation innings"><h2>Regulation innings</h2>{data.regulation_innings.length?data.regulation_innings.map((innings,index)=><Scorecard key={innings.innings_no} innings={innings} open={index===0}/>):<Empty title="No regulation innings recorded" message="No missing innings or scores have been inferred."/>}</section>
    {data.super_over_innings.length>0&&<section className="page-content" aria-label="Super-over innings"><h2>Super-over innings</h2><p className="muted-text">These performances do not enter regulation or career totals.</p>{data.super_over_innings.map(innings=><Scorecard key={innings.innings_no} innings={innings} open/>)}</section>}<SourceNote meta={meta}/></div>;
}
export function MatchExplorerPage() {
  const {matchId}=useParams();return matchId?<MatchRecord id={matchId}/>:<MatchDirectory/>;
}
function MatchDirectory() {
  const {scope}=useWorkspace();const location=useLocation();const [order,setOrder]=useState<'asc'|'desc'>('desc');const paging=useScopedPage(`${serialize(scope)}:${order}`);
  const options={page:paging.page,page_size:25,sort:'match_date' as const,order};const query=useQuery(`matches:${serialize(scope,options)}`,s=>api.matchList(scope,options,s));
  return <div className="page-content"><article className="panel"><div className="panel-heading"><div><span className="section-kicker">THE MATCH ARCHIVE</span><h2>Fixtures in the selection</h2><p>Recorded outcomes retain ties, no-results and final tie-break winners.</p></div><label className="compact-label">Match order<select value={order} onChange={e=>setOrder(e.target.value as typeof order)}><option value="desc">Newest first</option><option value="asc">Oldest first</option></select></label></div>{query.loading?<Loading label="Loading match archive"/>:query.error?<Failure error={query.error} retry={query.retry}/>:query.data&&!query.data.data.items.length?<Empty title="No recorded fixtures" message="Broaden the shared fixture filters or return to a previous page."/>:query.data&&<div className="table-scroll" role="region" tabIndex={0} aria-label="Match archive"><table className="leaderboard explorer-table"><caption className="sr-only">Recorded matches with links to available scorecards.</caption><thead><tr><th scope="col">Date / season</th><th scope="col">Fixture</th><th scope="col">Venue</th><th scope="col">Recorded result</th></tr></thead><tbody>{query.data.data.items.map(m=><tr key={m.match_id}><td>{dateText(m.match_date)}<small className="table-secondary">{m.season}</small></td><th scope="row"><Link className="text-link" to={{pathname:`/matches/${encodeURIComponent(m.match_id)}`,search:location.search}}>{m.team1.name} vs {m.team2.name}</Link><small className="table-secondary">Match {m.match_id}</small></th><td>{m.venue.name}</td><td>{recordedResult(m)}{m.has_super_over&&<span className="quiet-chip">Super over</span>}</td></tr>)}</tbody></table></div>}</article>{!query.loading&&query.data&&<><PageControls pagination={query.data.data.pagination} onPage={paging.onPage} noun="matches"/><SourceNote meta={query.data.meta}/></>}</div>;
}

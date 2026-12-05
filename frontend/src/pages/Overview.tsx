import { useState } from 'react';
import { ArrowUpRight, CalendarDays, CircleDot, MapPin, Users } from 'lucide-react';
import { Link, useLocation } from 'react-router-dom';
import { api, serialize } from '../api/client';
import { useWorkspace } from '../App';
import { useQuery } from '../hooks/useQuery';
import { MetricCard } from '../components/MetricCard';
import { AnalyticsChart } from '../components/AnalyticsChart';
import { Loading, Failure, Empty } from '../components/QueryState';
import { SourceNote } from '../components/SourceNote';
import { dateText, metricValue } from '../lib/metrics';

export function OverviewPage(){
  const {scope}=useWorkspace();const location=useLocation();
  const key=serialize(scope).toString();const query=useQuery(`overview:${key}`,s=>api.overview(scope,s));
  const matches=useQuery(`recent:${key}`,s=>api.matches(scope,s));
  const [measure,setMeasure]=useState<'rate'|'matches'>('rate');
  if(query.loading)return <Loading/>;if(query.error)return <Failure error={query.error} retry={query.retry}/>;
  if(!query.data)return null;
  const {data,meta}=query.data;const total=metricValue(data.totals.matches);
  if(total===0)return <><Empty/><SourceNote meta={meta}/></>;
  const trend=data.seasons.flatMap(row=>{const value=metricValue(measure==='rate'?row.pooled_run_rate:row.matches);return value===null?[]:[{label:String(row.season),value}];});
  const phases=data.phases.flatMap(row=>{const value=metricValue(row.run_rate);return value===null?[]:[{label:row.phase[0].toUpperCase()+row.phase.slice(1),value}];});
  return <div className="page-content"><section className="metric-grid" aria-label="Selection summary"><MetricCard label="Matches recorded" metric={data.totals.matches} icon={<CalendarDays size={17}/>} detail="Distinct fixtures in selection"/><MetricCard label="Regulation runs" metric={data.totals.regulation_runs} icon={<CircleDot size={17}/>} detail="Including recorded extras"/><MetricCard label="Players in squads" metric={data.totals.players_in_squads} icon={<Users size={17}/>} detail="Distinct selected participants"/><MetricCard label="Venues" metric={data.totals.venues} icon={<MapPin size={17}/>} detail="Canonical grounds in selection"/></section>
    <section className="charts-grid"><article className="panel trend-panel"><div className="panel-heading"><div><span className="section-kicker">THE LONG VIEW</span><h2>{measure==='rate'?'How scoring has evolved':'The shape of each season'}</h2><p>{measure==='rate'?'Pooled regulation runs per six legal deliveries.':'Distinct fixtures recorded in the selected seasons.'}</p></div><div className="segmented" aria-label="Season chart measure"><button className={measure==='rate'?'active':''} aria-pressed={measure==='rate'} onClick={()=>setMeasure('rate')}>Run rate</button><button className={measure==='matches'?'active':''} aria-pressed={measure==='matches'} onClick={()=>setMeasure('matches')}>Matches</button></div></div><AnalyticsChart data={trend} kind={measure==='rate'?'area':'bar'} unit={measure==='rate'?'Runs / over':'Matches'}/><div className="chart-caption"><span className="legend-dot"/>Selected seasons · MySQL regulation records</div></article>
      <article className="panel phase-panel"><div className="panel-heading"><div><span className="section-kicker">WITHIN THE INNINGS</span><h2>Three phases. Different rhythms.</h2><p>Pooled scoring rate by regulation phase.</p></div></div><AnalyticsChart data={phases} kind="bar" unit="Runs / over" xLabel="Phase"/><div className="chart-caption">Powerplay 1–6 · Middle 7–15 · Death 16–20</div></article></section>
    <section className="bottom-grid"><article className="panel recent-panel"><div className="panel-heading"><div><span className="section-kicker">FROM THE RECORD</span><h2>Latest recorded fixtures</h2></div><span className="quiet-chip">Current selection</span></div>{matches.loading?<Loading label="Loading recorded fixtures"/>:matches.error?<Failure error={matches.error} retry={matches.retry}/>:!matches.data?.data.items.length?<Empty/>:<div className="fixture-list">{matches.data.data.items.map(match=><div className="fixture-row" key={match.match_id}><div className="fixture-date"><span>{dateText(match.match_date)}</span><small>{match.venue.name}</small></div><div className="fixture-teams"><strong>{match.team1.name}</strong><span>vs</span><strong>{match.team2.name}</strong></div><div className="fixture-result">{match.winner?<><span className="tiny-dot"/>{match.winner.name}{match.regulation_result==='tie'?' · tie-break winner':' won'}</>:match.regulation_result==='tie'?'Unresolved tie':'No result'}</div></div>)}</div>}</article>
      <aside className="discovery-panel"><div className="discovery-mark"><CircleDot size={24}/></div><span className="section-kicker">GO BEYOND THE TOTAL</span><h2>Volume tells one story.<br/>Efficiency tells another.</h2><p>Explore players side by side, with sample sizes and metric definitions kept in view.</p><Link to={{pathname:'/batting',search:location.search}} className="discovery-link">Explore batting<ArrowUpRight size={17}/></Link><Link to={{pathname:'/bowling',search:location.search}} className="discovery-link">Explore bowling<ArrowUpRight size={17}/></Link><div className="discovery-caption">No forecasts. Just the recorded game.</div></aside></section><SourceNote meta={meta}/></div>;
}

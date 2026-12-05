import type { ReactNode } from 'react';
import { ChevronLeft, ChevronRight, Info } from 'lucide-react';
import type { Metric, Pagination, PhaseRow } from '../api/types';
import { MetricCell } from './MetricCard';
import { AnalyticsChart } from './AnalyticsChart';
import { Empty } from './QueryState';
import { metricValue, number } from '../lib/metrics';

export function PageControls({pagination:p,onPage,noun}:{pagination:Pagination;onPage:(page:number)=>void;noun:string}) {
  return <nav className="pagination" aria-label={`${noun} pagination`}><span>{number(p.total_items)} {noun} · {p.total_pages?`Page ${p.page} of ${p.total_pages}`:'No pages'}</span><div><button className="button" aria-label="Previous page" disabled={!p.has_previous} onClick={()=>onPage(p.page-1)}><ChevronLeft size={15}/>Previous</button><button className="button" aria-label="Next page" disabled={!p.has_next} onClick={()=>onPage(p.page+1)}>Next<ChevronRight size={15}/></button></div></nav>;
}
export interface MetricColumn { label:string;decimals?:number }
export interface MetricTableRow { key:string;label:ReactNode;metrics:Metric[] }
export function MetricTable({title,first='Season',columns,rows}:{title:string;first?:string;columns:readonly MetricColumn[];rows:MetricTableRow[]}) {
  if(!rows.length)return <Empty title="No records for this selection" message={`${title}: no records are returned for this population. Missing innings are not inferred.`}/>;
  return <div className="table-scroll" tabIndex={0} role="region" aria-label={title}><table className="leaderboard explorer-table"><caption className="sr-only">{title}. A dash has an explanation for an unavailable value.</caption><thead><tr><th scope="col">{first}</th>{columns.map(c=><th key={c.label} scope="col">{c.label}</th>)}</tr></thead><tbody>{rows.map(r=><tr key={r.key}><th scope="row">{r.label}</th>{r.metrics.map((metric,index)=><td key={columns[index].label}><MetricCell metric={metric} decimals={columns[index].decimals??0}/></td>)}</tr>)}</tbody></table></div>;
}
export function Notice({title,children}:{title:string;children:ReactNode}) {
  return <aside className="method-note"><Info size={17}/><div><strong>{title}</strong><div className="notice-copy">{children}</div></div></aside>;
}
export function PhasePanel({title,rows}:{title:string;rows:PhaseRow[]}) {
  const chart=rows.flatMap(r=>{const value=metricValue(r.run_rate);return value===null?[]:[{label:r.phase,value}];});
  return <article className="panel"><div className="panel-heading"><div><span className="section-kicker">REGULATION PHASES</span><h3>{title}</h3><p>Run rate uses six legal deliveries. Unavailable rates are omitted from the chart.</p></div></div><AnalyticsChart data={chart} kind="bar" unit="Runs / over" xLabel="Phase" height={230}/><MetricTable title={title} first="Phase" columns={[{label:'Runs'},{label:'Legal balls'},{label:'Bowler wickets'},{label:'Run rate',decimals:2}]} rows={rows.map(r=>({key:r.phase,label:r.phase,metrics:[r.runs,r.legal_balls,r.bowler_wickets,r.run_rate]}))}/></article>;
}

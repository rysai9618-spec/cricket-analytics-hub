import { useEffect, useState } from 'react';
import { CalendarDays, ChevronDown, Filter, RotateCcw } from 'lucide-react';
import type { FilterOptions, MatchScope, ResultType } from '../api/types';
import { EMPTY_SCOPE } from '../api/types';

export function Filters({scope,options,onApply,loading}:{scope:MatchScope;options:FilterOptions|null;onApply:(scope:MatchScope)=>void;loading:boolean}) {
  const [draft,setDraft]=useState(scope); const [advanced,setAdvanced]=useState(false); const [error,setError]=useState('');
  useEffect(()=>{setDraft(scope);setError('');},[JSON.stringify(scope)]);
  const choose=(key:'season'|'team_id'|'venue_id',value:string)=>setDraft(d=>({...d,[key]:value?[Number(value)]:[]}));
  const changed=JSON.stringify(scope)!==JSON.stringify(EMPTY_SCOPE);
  return <form className="filters" onSubmit={e=>{e.preventDefault();if(draft.date_from&&draft.date_to&&draft.date_from>draft.date_to){setError('The start date must be on or before the end date.');return;}setError('');onApply(draft);}} aria-label="Fixture filters">
    <div className="filter-main"><span className="filter-caption"><Filter size={15}/>Explore by</span>
      <label className="select-field"><span>Season</span><select aria-label="Season" value={draft.season.length>1?'multiple':draft.season[0]??''} disabled={loading||!options} onChange={e=>choose('season',e.target.value)}><option value="">All seasons</option>{draft.season.length>1&&<option value="multiple" disabled>Multiple seasons</option>}{options?.seasons.slice().reverse().map(s=><option key={s} value={s}>{s}</option>)}</select><ChevronDown size={13}/></label>
      <label className="select-field"><span>Fixture team</span><select aria-label="Fixture team" value={draft.team_id.length>1?'multiple':draft.team_id[0]??''} disabled={loading||!options} onChange={e=>choose('team_id',e.target.value)}><option value="">All teams</option>{draft.team_id.length>1&&<option value="multiple" disabled>Multiple teams</option>}{options?.teams.map(t=><option key={t.team_id} value={t.team_id}>{t.name}</option>)}</select><ChevronDown size={13}/></label>
      <label className="select-field venue-select"><span>Venue</span><select aria-label="Venue" value={draft.venue_id.length>1?'multiple':draft.venue_id[0]??''} disabled={loading||!options} onChange={e=>choose('venue_id',e.target.value)}><option value="">All venues</option>{draft.venue_id.length>1&&<option value="multiple" disabled>Multiple venues</option>}{options?.venues.map(v=><option key={v.venue_id} value={v.venue_id}>{v.name}</option>)}</select><ChevronDown size={13}/></label>
      <button className={`icon-button more-filters ${advanced?'selected':''}`} type="button" onClick={()=>setAdvanced(!advanced)} aria-expanded={advanced} aria-controls="advanced-filters" aria-label="Date and result filters"><CalendarDays size={17}/></button>
      <button className="button primary" type="submit" disabled={loading||!options}>Apply filters</button>
      {changed&&<button className="icon-button" type="button" aria-label="Reset all fixture filters" onClick={()=>{setDraft(EMPTY_SCOPE);onApply(EMPTY_SCOPE);}}><RotateCcw size={16}/></button>}
    </div>
    {advanced&&<div id="advanced-filters" className="advanced-filters"><label>From date<input aria-label="From date" type="date" value={draft.date_from??''} onChange={e=>setDraft(d=>({...d,date_from:e.target.value||null}))}/></label><label>To date<input aria-label="To date" type="date" value={draft.date_to??''} onChange={e=>setDraft(d=>({...d,date_to:e.target.value||null}))}/></label><label>Regulation result<select aria-label="Regulation result" value={draft.result_type.length>1?'multiple':draft.result_type[0]??''} onChange={e=>setDraft(d=>({...d,result_type:e.target.value?[e.target.value as ResultType]:[]}))}><option value="">All results</option>{draft.result_type.length>1&&<option value="multiple" disabled>Multiple results</option>}<option value="win">Win</option><option value="tie">Tie (including super-over results)</option><option value="no_result">No result</option></select></label><p>Fixture team includes either side. Player-side filtering is available on the batting and bowling pages.</p></div>}
    {error&&<p className="form-error" role="alert">{error}</p>}
  </form>;
}

import { useEffect, useRef, useState } from 'react';
import { Link, useLocation, useParams } from 'react-router-dom';
import { Search, Users, X } from 'lucide-react';
import { api, serialize } from '../api/client';
import type { PlayerOptions, PlayerProfile, PlayerRef, Phase } from '../api/types';
import { useWorkspace } from '../App';
import { useQuery } from '../hooks/useQuery';
import { useScopedPage } from '../hooks/useScopedPage';
import { Loading, Failure, Empty } from '../components/QueryState';
import { SourceNote } from '../components/SourceNote';
import { MetricTable, Notice, PageControls } from '../components/ExplorerParts';
import { AnalyticsChart } from '../components/AnalyticsChart';
import { metricValue } from '../lib/metrics';

const battingColumns=[{label:'Innings'},{label:'Runs'},{label:'Balls faced'},{label:'Dismissals'},{label:'Average',decimals:2},{label:'Strike rate',decimals:2}];
const bowlingColumns=[{label:'Innings'},{label:'Wickets'},{label:'Legal balls'},{label:'Conceded runs'},{label:'Economy',decimals:2},{label:'Average',decimals:2},{label:'Strike rate',decimals:2}];
const bat=(m:PlayerProfile['batting'],hideStrikeRate=false)=>[m.innings,m.runs,m.balls_faced,m.dismissals,m.average,...hideStrikeRate?[]:[m.strike_rate]];
const bowl=(m:PlayerProfile['bowling'])=>[m.innings,m.wickets,m.legal_balls,m.runs_conceded,m.economy,m.average,m.strike_rate];

export function PlayerRecord({profile,phaseFiltered=false}:{profile:PlayerProfile;phaseFiltered?:boolean}) {
  const [tab,setTab]=useState<'batting'|'bowling'>('batting');
  const batting=tab==='batting';
  const columns=batting?battingColumns.filter(c=>!phaseFiltered||c.label!=='Strike rate'):bowlingColumns;
  const summary=batting?bat(profile.batting,phaseFiltered):bowl(profile.bowling);
  const seasons=batting?profile.batting_by_season.map(r=>({key:String(r.season),label:String(r.season),metrics:bat(r.metrics,phaseFiltered)})):profile.bowling_by_season.map(r=>({key:String(r.season),label:String(r.season),metrics:bowl(r.metrics)}));
  const phases=batting?profile.batting_by_phase.map(r=>({key:r.phase,label:r.phase,metrics:bat(r.metrics,true)})):profile.bowling_by_phase.map(r=>({key:r.phase,label:r.phase,metrics:bowl(r.metrics)}));
  const trend=(batting?profile.batting_by_season.map(r=>({season:r.season,metric:r.metrics.runs})):profile.bowling_by_season.map(r=>({season:r.season,metric:r.metrics.wickets}))).flatMap(r=>{const value=metricValue(r.metric);return value===null?[]:[{label:String(r.season),value}];});
  return <article className="panel player-record" aria-label={`${profile.player.name} record`}><div className="panel-heading"><div><span className="section-kicker">SELECTED PLAYER RECORD</span><h2>{profile.player.name}</h2><p>Registry ID {profile.player.person_id} · selected fixtures and performances</p></div><div className="segmented" aria-label={`${profile.player.name} discipline`}><button aria-pressed={batting} className={batting?'active':''} onClick={()=>setTab('batting')}>Batting</button><button aria-pressed={!batting} className={!batting?'active':''} onClick={()=>setTab('bowling')}>Bowling</button></div></div>
    <MetricTable title={`${profile.player.name} ${tab} totals`} first="Scope" columns={[{label:'Squad matches'},...columns]} rows={[{key:'totals',label:'Selected record',metrics:[batting?profile.batting.matches_played:profile.bowling.matches_played,...summary]}]}/>
    {!seasons.length&&<p className="panel-copy">No recorded {tab} performances in this selection. Squad matches and zero applicable counts remain distinct from appearances.</p>}
    <div className="panel-subheading"><h3>Season record</h3><p>Counts describe the selected population, not a prediction.</p></div><AnalyticsChart data={trend} unit={batting?'Runs':'Wickets'} kind="bar" height={220}/><MetricTable title={`${profile.player.name} ${tab} seasons`} columns={columns} rows={seasons}/>
    <div className="panel-subheading"><h3>Within the innings</h3><p>Phase batting strike rates remain withheld under M03.</p></div><MetricTable title={`${profile.player.name} ${tab} phases`} first="Phase" columns={batting?battingColumns.filter(c=>c.label!=='Strike rate'):bowlingColumns} rows={phases}/>
  </article>;
}
function Profile({id,options}:{id:string;options:PlayerOptions}) {
  const {scope}=useWorkspace();const query=useQuery(`player:${id}:${serialize(scope,options)}`,s=>api.player(id,scope,options,s));
  return query.loading?<Loading label="Loading player record"/>:query.error?<Failure error={query.error} retry={query.retry}/>:query.data?<><PlayerRecord profile={query.data.data} phaseFiltered={!!options.phase?.length}/><SourceNote meta={query.data.meta}/></>:null;
}
function Comparison({ids,options}:{ids:[string,string];options:PlayerOptions}) {
  const {scope}=useWorkspace();const query=useQuery(`comparison:${ids.join(':')}:${serialize(scope,options)}`,s=>api.compare(ids,scope,options,s));
  const heading=useRef<HTMLHeadingElement>(null);
  useEffect(()=>{heading.current?.focus({preventScroll:true});heading.current?.scrollIntoView?.({block:'start'});},[]);
  return <section aria-label="Player comparison" className="page-content"><div className="section-heading"><Users size={20}/><div><h2 ref={heading} tabIndex={-1} className="scroll-target">Two players. One selection.</h2><p>Requested order is preserved. Both profiles use one backend snapshot and the same filters.</p></div></div>{query.loading?<Loading label="Loading player comparison"/>:query.error?<Failure error={query.error} retry={query.retry}/>:query.data?<><div className="comparison-grid">{query.data.data.players.map(p=><PlayerRecord key={p.player.person_id} profile={p} phaseFiltered={!!options.phase?.length}/>)}</div><SourceNote meta={query.data.meta}/></>:null}</section>;
}
export function PlayerExplorerPage() {
  const {scope,filters}=useWorkspace();const {personId}=useParams();const location=useLocation();
  const [draft,setDraft]=useState('');const [search,setSearch]=useState('');const [selected,setSelected]=useState<PlayerRef[]>([]);const [options,setOptions]=useState<PlayerOptions>({});
  const key=serialize(scope,{q:search}).toString();const paging=useScopedPage(key);
  // The directory has fixture filters only; performance filters apply to profiles.
  return <div className="page-content"><Notice title="Compare the recorded performance"><p>Search includes selected squad participants, even without a batting or bowling appearance. Performance controls below apply to player profiles and comparisons. Rates use backend qualification; advanced consistency and contribution remain unavailable.</p></Notice>
    <div className="explorer-controls" aria-label="Player performance filters"><label>Represented team<select value={options.represented_team_id?.[0]??''} onChange={e=>setOptions({...options,represented_team_id:e.target.value?[Number(e.target.value)]:[]})}><option value="">All represented teams</option>{filters?.teams.map(t=><option key={t.team_id} value={t.team_id}>{t.name}</option>)}</select></label><label>Opponent<select value={options.opponent_id??''} onChange={e=>setOptions({...options,opponent_id:e.target.value?Number(e.target.value):undefined})}><option value="">All opponents</option>{filters?.teams.map(t=><option key={t.team_id} value={t.team_id}>{t.name}</option>)}</select></label><label>Player phase<select value={options.phase?.[0]??''} onChange={e=>setOptions({...options,phase:e.target.value?[e.target.value as Phase]:[]})}><option value="">All phases</option><option value="powerplay">Powerplay</option><option value="middle">Middle</option><option value="death">Death</option></select></label><label>Player innings<select value={options.innings_no?.[0]??''} onChange={e=>setOptions({...options,innings_no:e.target.value?[Number(e.target.value)]:[]})}><option value="">Both innings</option><option value="1">First innings</option><option value="2">Second innings</option></select></label></div>
    {personId?<><Link className="text-link" to={{pathname:'/players',search:location.search}}>← Back to player directory</Link><Profile key={personId} id={personId} options={options}/></>:<>
      <div className="comparison-selection"><strong>Comparison selection ({selected.length}/2)</strong>{selected.map(p=><button key={p.person_id} className="button" aria-label={`Remove ${p.name} from comparison`} onClick={()=>setSelected(selected.filter(v=>v.person_id!==p.person_id))}>{p.name}<X size={14}/></button>)}{selected.length<2&&<span>Choose two distinct players from the directory.</span>}</div>
      {selected.length===2?<Comparison ids={[selected[0].person_id,selected[1].person_id]} options={options}/>:<><form className="search-form panel" aria-label="Player search" onSubmit={e=>{e.preventDefault();setSearch(draft.trim());}}><Search size={19}/><label className="sr-only" htmlFor="player-search">Player name or recorded variant</label><input id="player-search" type="search" placeholder="Search a player or recorded name variant" maxLength={100} value={draft} onChange={e=>setDraft(e.target.value)}/><button className="button primary" type="submit">Search players</button></form><PlayerDirectory scopeKey={key} search={search} page={paging.page} onPage={paging.onPage} selected={selected} onSelect={player=>setSelected([...selected,player])}/></>}
    </>}
    <Notice title="Read the sample alongside the rate"><p>Batting rates require 500 faced balls (300 for supported phase rates); batting average requires 30 dismissals. Bowling economy and dot percentage require 500 legal balls, average and strike rate 30 wickets. Match counts come from squads. A dash means undefined, insufficient sample or withheld, never zero.</p></Notice>
  </div>;
}
function PlayerDirectory({scopeKey,search,page,onPage,selected,onSelect}:{scopeKey:string;search:string;page:number;onPage:(p:number)=>void;selected:PlayerRef[];onSelect:(p:PlayerRef)=>void}) {
  const {scope}=useWorkspace();const location=useLocation();const query=useQuery(`players:${scopeKey}:${page}`,s=>api.players(scope,{q:search||undefined,page,page_size:25,sort:'name',order:'asc'},s));
  if(query.loading)return <Loading label="Searching player directory"/>;if(query.error)return <Failure error={query.error} retry={query.retry}/>;if(!query.data)return null;
  const {data,meta}=query.data;
  return <><article className="panel"><div className="panel-heading"><div><span className="section-kicker">PEOPLE BEHIND THE GAME</span><h2>Player directory</h2><p>Names and variants are searched literally; % and _ are not wildcards.</p></div></div>{!data.items.length?<Empty title="No matching players" message="Try another name or broaden the fixture filters."/>:<ul className="directory-list">{data.items.map(p=><li key={p.person_id}><div><Link className="text-link" to={{pathname:`/players/${encodeURIComponent(p.person_id)}`,search:location.search}}>{p.name}</Link><small>Registry ID {p.person_id}</small></div><button className="button" aria-label={`Add ${p.name} to comparison`} disabled={selected.length===2||selected.some(s=>s.person_id===p.person_id)} onClick={()=>onSelect(p)}>{selected.some(s=>s.person_id===p.person_id)?'Selected':'Compare'}</button></li>)}</ul>}</article><PageControls pagination={data.pagination} onPage={onPage} noun="players"/><SourceNote meta={meta}/></>;
}

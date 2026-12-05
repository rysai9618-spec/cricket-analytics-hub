import { createContext, useContext, useEffect, useRef } from 'react';
import { BrowserRouter, Link, NavLink, Outlet, Route, Routes, useLocation, useSearchParams } from 'react-router-dom';
import { Activity, ArrowUpRight, BarChart3, BookOpen, CircleDot, Database, MapPin, Menu, ShieldCheck, Target, Trophy, Users, X } from 'lucide-react';
import { api, serialize } from './api/client';
import { EMPTY_SCOPE, type FilterOptions, type MatchScope, type ResultType } from './api/types';
import { useQuery } from './hooks/useQuery';
import { Filters } from './components/Filters';
import { OverviewPage } from './pages/Overview';
import { PerformancePage } from './pages/Performance';
import { PlayerExplorerPage } from './pages/PlayerExplorer';
import { TeamAnalyticsPage } from './pages/TeamAnalytics';
import { VenueAnalyticsPage } from './pages/VenueAnalytics';
import { MatchExplorerPage } from './pages/MatchExplorer';
import { InsightsPage } from './pages/Insights';

interface Workspace { scope:MatchScope; filters:FilterOptions|null }
const WorkspaceContext=createContext<Workspace>({scope:EMPTY_SCOPE,filters:null});
export const useWorkspace=()=>useContext(WorkspaceContext);
export function parseScope(params:URLSearchParams):MatchScope {
  const ids=(key:string)=>[...new Set(params.getAll(key).filter(v=>/^\d+$/.test(v)).map(Number).filter(v=>Number.isSafeInteger(v)&&v>0))];
  const date=(key:string)=>/^\d{4}-\d{2}-\d{2}$/.test(params.get(key)??'')?params.get(key):null;
  return {season:ids('season'),team_id:ids('team_id'),venue_id:ids('venue_id'),date_from:date('date_from'),date_to:date('date_to'),result_type:params.getAll('result_type').filter((v):v is ResultType=>['win','tie','no_result'].includes(v))};
}
const navigation=[{to:'/',label:'Overview',icon:BarChart3},{to:'/batting',label:'Batting Analytics',icon:Target},{to:'/bowling',label:'Bowling Analytics',icon:CircleDot}];
const explorers=[{to:'/players',label:'Player Explorer',icon:Users},{to:'/teams',label:'Team Analytics',icon:Trophy},{to:'/venues',label:'Venue Analytics',icon:MapPin},{to:'/matches',label:'Match Explorer',icon:Activity},{to:'/insights',label:'Insights & Methodology',icon:BookOpen}];
const copy:Record<string,{title:string;description:string;tag:string}>={
  '/':{title:'Every ball. A bigger picture.',description:'Explore the patterns behind the game, grounded in real IPL ball-by-ball data.',tag:'THE GAME, IN NUMBERS'},
  '/batting':{title:'Batting, beyond the scoreboard.',description:'Compare scoring volume, efficiency and consistency of the recorded batting performances.',tag:'BATTING ANALYTICS'},
  '/bowling':{title:'The art of taking control.',description:'Explore wicket-taking and run prevention through the lens of legal deliveries.',tag:'BOWLING ANALYTICS'},
  '/players':{title:'The people behind the performances.',description:'Search recorded players and compare their selected career, season and phase records.',tag:'PLAYER EXPLORER'},
  '/teams':{title:'Franchises, through the seasons.',description:'Compare recorded outcomes and scoring, with populations and sample sizes in view.',tag:'TEAM ANALYTICS'},
  '/venues':{title:'Every ground has a record.',description:'Explore observed scoring and match coverage without unverified venue labels.',tag:'VENUE ANALYTICS'},
  '/matches':{title:'Return to the recorded game.',description:'Explore fixtures, outcomes and the available regulation and super-over scorecards.',tag:'MATCH EXPLORER'},
  '/insights':{title:'The findings. And the foundations.',description:'Understand the observed patterns, metric definitions and limits of the source.',tag:'INSIGHTS & METHODOLOGY'},
};
function Shell(){
  const [params,setParams]=useSearchParams();const location=useLocation();
  const scope=parseScope(params);const catalog=useQuery('filter-catalog',s=>api.filters(EMPTY_SCOPE,s));
  const health=useQuery('health',s=>api.ready(s));
  const dialog=useRef<HTMLDialogElement>(null);const main=useRef<HTMLElement>(null);
  useEffect(()=>{dialog.current?.close();main.current?.focus({preventScroll:true});window.scrollTo(0,0);},[location.pathname]);
  const section='/'+location.pathname.split('/')[1];
  const page=copy[location.pathname]??copy[section]??{title:'This page isn’t available.',description:'Return to one of the analytics pages.',tag:'CRICKET ANALYTICS HUB'};
  const nav=<><Link to={{pathname:'/',search:location.search}} onClick={()=>dialog.current?.close()} className="brand"><span className="brand-mark"><svg viewBox="0 0 28 28" aria-hidden="true"><path d="M8 7v15M14 7v15M20 7v15M6 5h9M15 5h7M7 23h14" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round"/></svg></span><span>Cricket<span className="brand-sub">ANALYTICS HUB</span></span></Link>
    <div className="nav-section-label">WORKSPACE</div><nav aria-label="Core analytics">{navigation.map(({to,label,icon:Icon})=><NavLink key={to} to={{pathname:to,search:location.search}} end={to==='/'} onClick={()=>dialog.current?.close()} className={({isActive})=>`nav-item ${isActive?'active':''}`}><Icon size={18}/>{label}<span className="nav-active-dot"/></NavLink>)}</nav>
    <div className="nav-section-label">EXPLORE THE RECORD</div><nav aria-label="Explorers and methodology">{explorers.map(({to,label,icon:Icon})=><NavLink key={to} to={{pathname:to,search:location.search}} onClick={()=>dialog.current?.close()} className={({isActive})=>`nav-item ${isActive?'active':''}`}><Icon size={18}/>{label}<span className="nav-active-dot"/></NavLink>)}</nav>
    <div className="sidebar-bottom"><div className="integrity-card"><ShieldCheck size={19}/><strong>Evidence over estimates.</strong><p>Descriptive analytics. Real project data. Transparent metric rules.</p></div><div className="workspace-label"><span className="workspace-avatar">CA</span><span>Research workspace<small>Read-only analytics</small></span><ArrowUpRight size={14}/></div></div></>;
  return <div className="app-shell"><a href="#main-content" className="skip-link">Skip to analytics</a><aside className="sidebar">{nav}</aside>
    <dialog className="mobile-navigation" ref={dialog} aria-label="Workspace navigation" onClick={e=>{if(e.target===e.currentTarget)dialog.current?.close();}}><button className="icon-button close-navigation" onClick={()=>dialog.current?.close()} aria-label="Close navigation"><X size={20}/></button>{nav}</dialog>
    <div className="workspace-body"><header className="topbar"><div className="breadcrumb"><button className="icon-button mobile-menu" aria-label="Open navigation" onClick={()=>dialog.current?.showModal()}><Menu size={20}/></button><span className="breadcrumb-home">Workspace</span><span className="breadcrumb-separator">/</span><strong>{[...navigation,...explorers].find(n=>n.to===section)?.label??(location.pathname==='/'?'Overview':'Page')}</strong></div><div className={`connection-badge ${health.data?'connected':''}`}><span className="tiny-dot"/>{health.loading?'Connecting…':health.data?'Database connected':'Connection unavailable'}</div></header>
    <main id="main-content" className="main-content" ref={main} tabIndex={-1}><section className="page-intro"><div><div className="eyebrow"><span/>{page.tag}</div><h1>{page.title}</h1><p>{page.description}</p></div><div className="historical-tag"><Database size={15}/><span>Historical IPL data<small>Descriptive analytics</small></span></div></section>
      <Filters scope={scope} options={catalog.data?.data??null} loading={catalog.loading} onApply={next=>setParams(serialize(next))}/>
      {catalog.error&&<div className="inline-warning" role="status">Filter options are unavailable. <button onClick={catalog.retry}>Retry filter connection</button></div>}
      <WorkspaceContext.Provider value={{scope,filters:catalog.data?.data??null}}><Outlet/></WorkspaceContext.Provider>
      <div className="workspace-footnote"><ShieldCheck size={14}/><span>Historical performance, not a prediction. Undefined and unverified metrics are never replaced with invented values.</span></div>
    </main></div></div>;
}
export function AppRoutes(){return <Routes><Route element={<Shell/>}><Route index element={<OverviewPage/>}/><Route path="batting" element={<PerformancePage kind="batting"/>}/><Route path="bowling" element={<PerformancePage kind="bowling"/>}/><Route path="players" element={<PlayerExplorerPage/>}/><Route path="players/:personId" element={<PlayerExplorerPage/>}/><Route path="teams" element={<TeamAnalyticsPage/>}/><Route path="venues" element={<VenueAnalyticsPage/>}/><Route path="matches" element={<MatchExplorerPage/>}/><Route path="matches/:matchId" element={<MatchExplorerPage/>}/><Route path="insights" element={<InsightsPage/>}/><Route path="*" element={<div className="empty-state"><Link className="button" to="/">Back to Overview</Link></div>}/></Route></Routes>;}
export default function App(){return <BrowserRouter><AppRoutes/></BrowserRouter>;}

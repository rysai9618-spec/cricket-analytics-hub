import { Database, Info } from 'lucide-react';
import type { Meta } from '../api/types';
import { dateText } from '../lib/metrics';
export function SourceNote({meta}:{meta:Meta}) {
  const coverage=meta.sources.find(s=>s.coverage.first_match_date)?.coverage;
  const source=meta.sources[0];const population=source?.kind==='report'?'Definition register':meta.applied_filters.super_overs==='include'?'Regulation and separate super overs':'Regulation records';
  return <footer className="source-note"><span><Database size={13}/>Source: {source?.kind==='report'?'project metric policy':source?.kind==='mysql'?'project MySQL':'project records'} · {population}</span><span>{coverage?.first_match_date&&coverage.last_match_date?`${dateText(coverage.first_match_date)} – ${dateText(coverage.last_match_date)}`:'Source coverage unavailable'}</span><span title="Read-only integration checks do not establish full reconciliation"><Info size={13}/>Full reconciliation incomplete</span><details className="source-details"><summary>Scope & source notes</summary>{meta.sources.map(s=><p key={s.source_id}>{s.label} · {s.verification.replaceAll('_',' ')} · snapshot {s.snapshot_id??'unknown'} · refresh {s.refreshed_at??'unknown'}</p>)}{meta.warnings.map(w=><p key={w.code}>{w.message}</p>)}<p>Response generated: {meta.generated_at||'unavailable'}. This is not a source refresh timestamp.</p></details></footer>;
}

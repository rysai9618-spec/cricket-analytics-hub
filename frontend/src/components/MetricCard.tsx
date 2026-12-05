import type { ReactNode } from 'react';
import type { Metric } from '../api/types';
import { metricText, metricReason, metricValue } from '../lib/metrics';
export function MetricCard({label,metric,icon,detail}:{label:string;metric:Metric;icon:ReactNode;detail:string}) {
  const value=metricValue(metric);
  return <article className="metric-card"><div className="metric-label">{label}<span className="metric-icon">{icon}</span></div><div className="metric-value" title={metricReason(metric)}>{metricText(metric)}</div><div className="metric-detail"><span className={`tiny-dot ${value===null?'muted':''}`}/>{value===null?metricReason(metric):detail}</div></article>;
}
export function MetricCell({metric,decimals=0}:{metric:Metric;decimals?:number}) { return <span className={metricValue(metric)===null?'unavailable-number':''} title={metricReason(metric)} aria-label={metricValue(metric)===null?metricReason(metric):undefined}>{metricText(metric,decimals)}</span>; }

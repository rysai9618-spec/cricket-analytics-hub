import type { Metric } from '../api/types';
const forbidden = new Set(['team.win_pct_excl_ties','team.season_win_pct','team.role_win_pct','batting.powerplay_strike_rate','batting.middle_strike_rate','batting.death_strike_rate','venue.venue_index','venue.classification']);
export const isDisputedMetric=(id:string)=>forbidden.has(id);
export function metricValue(metric: Metric | undefined): number | null {
  return metric && !forbidden.has(metric.metric_id) && metric.status==='available' && typeof metric.value==='number' && Number.isFinite(metric.value) ? metric.value : null;
}
export function metricText(metric: Metric | undefined, decimals=0): string {
  const value=metricValue(metric);
  return value===null?'—':new Intl.NumberFormat('en-IN',{maximumFractionDigits:decimals,minimumFractionDigits:decimals}).format(value);
}
export function metricReason(metric: Metric | undefined): string {
  if(!metric) return 'Metric unavailable';
  if(forbidden.has(metric.metric_id)||metric.status==='withheld') return 'Unavailable pending metric verification';
  if(metric.status==='insufficient_sample') return `Minimum sample not met: ${metric.sample.minimum?.toLocaleString('en-IN')} ${metric.sample.unit.replaceAll('_',' ')}`;
  if(metric.status==='undefined') return 'Undefined for this population';
  return metric.unit.replaceAll('_',' ');
}
export const number = (value:number) => new Intl.NumberFormat('en-IN',{maximumFractionDigits:0}).format(value);
export const dateText = (value:string) => new Intl.DateTimeFormat('en-GB',{day:'numeric',month:'short',year:'numeric',timeZone:'UTC'}).format(new Date(`${value}T00:00:00Z`));

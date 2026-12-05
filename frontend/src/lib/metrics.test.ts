import { describe, expect, it } from 'vitest';
import type { Metric } from '../api/types';
import { metricReason, metricText, metricValue, dateText } from './metrics';
// Invalid/suppressed wire fixtures only. No fixture is imported by app pages.
const fixture:Metric={metric_id:'batting.average',value:null,status:'undefined',unit:'runs_per_dismissal',reason_code:'ZERO_DENOMINATOR',sample:{unit:'dismissals',count:0,minimum:30},numerator:null,denominator:0,source_ids:[],definition_version:'test'};
describe('honest metric presentation',()=>{
  it('distinguishes an undefined value from a real zero',()=>{expect(metricText(fixture)).toBe('—');expect(metricReason(fixture)).toContain('Undefined');expect(metricText({...fixture,status:'available',value:0,reason_code:null})).toBe('0');});
  it('suppresses all M01–M04 values even if a server incorrectly marks them available',()=>{
    for(const id of ['team.win_pct_excl_ties','team.season_win_pct','team.role_win_pct','batting.powerplay_strike_rate','batting.middle_strike_rate','batting.death_strike_rate','venue.venue_index','venue.classification']) expect(metricValue({...fixture,metric_id:id,status:'available',value:42})).toBeNull();
  });
  it('suppresses withheld, nonfinite and insufficient samples',()=>{for(const status of ['withheld','insufficient_sample'] as const)expect(metricValue({...fixture,status,value:42})).toBeNull();expect(metricValue({...fixture,status:'available',value:Infinity})).toBeNull();});
  it('formats dates as calendar dates without a timezone day shift',()=>{expect(dateText('2008-04-18')).toBe('18 Apr 2008');});
});

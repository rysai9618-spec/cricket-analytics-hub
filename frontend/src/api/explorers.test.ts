import { afterEach, expect, it, vi } from 'vitest';
import { api } from './client';
import { EMPTY_SCOPE } from './types';
import { envelope, matchDetail, methodology, playerA, playerB, profile } from '../test/explorerFixtures';
afterEach(()=>vi.unstubAllGlobals());
const signal=()=>new AbortController().signal;
it('sends repeated player IDs in order with supported filters and accepts actual profile contract shapes',async()=>{
  const fetch=vi.fn().mockResolvedValue(new Response(JSON.stringify(envelope({players:[profile(playerB),profile(playerA)]}))));
  vi.stubGlobal('fetch',fetch);
  await api.compare([playerB.person_id,playerA.person_id],{...EMPTY_SCOPE,season:[2008]},{opponent_id:202,phase:['death']},signal());
  const url=new URL(fetch.mock.calls[0][0] as string,'http://localhost');
  expect(url.pathname).toBe('/api/v1/players/compare');
  expect(url.searchParams.getAll('person_id')).toEqual(['bbbbbbbb','aaaaaaaa']);
  expect(url.searchParams.get('season')).toBe('2008');expect(url.searchParams.get('opponent_id')).toBe('202');expect(url.searchParams.get('phase')).toBe('death');
});
it('uses the match detail endpoint without attaching fixture-list filters',async()=>{
  const fetch=vi.fn().mockResolvedValue(new Response(JSON.stringify(envelope(matchDetail()))));vi.stubGlobal('fetch',fetch);
  const response=await api.match('fixture-1',signal());
  expect(fetch.mock.calls[0][0]).toBe('/api/v1/matches/fixture-1');
  expect(response.data.super_over_innings).toHaveLength(1);
});
it('requests the global methodology with no analytical filters',async()=>{
  const fetch=vi.fn().mockResolvedValue(new Response(JSON.stringify(envelope(methodology,'report'))));vi.stubGlobal('fetch',fetch);
  await api.methodology(signal());expect(fetch.mock.calls[0][0]).toBe('/api/v1/methodology');
});
it('rejects a successful response missing contracted profile fields instead of inventing a record',async()=>{
  vi.stubGlobal('fetch',vi.fn().mockResolvedValue(new Response(JSON.stringify(envelope({player:playerA,batting:{}})))));
  await expect(api.player(playerA.person_id,EMPTY_SCOPE,{},signal())).rejects.toMatchObject({code:'INVALID_RESPONSE'});
});

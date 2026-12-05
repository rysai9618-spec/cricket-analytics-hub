import { afterEach, describe, expect, it, vi } from 'vitest';
import { ApiError, request, serialize } from './client';
import { EMPTY_SCOPE } from './types';
afterEach(()=>vi.unstubAllGlobals());
describe('API boundary',()=>{
  it('serializes supported repeated filters without empty values',()=>{
    const params=serialize({...EMPTY_SCOPE,season:[2008,2008,2026],date_from:'2008-01-01'},{phase:['death'],page:2});
    expect(params.getAll('season')).toEqual(['2008','2026']);
    expect(params.has('team_id')).toBe(false);
    expect(params.get('date_from')).toBe('2008-01-01');
    expect(params.get('phase')).toBe('death');
    expect(params.get('page')).toBe('2');
  });
  it('does not replace network failure with data',async()=>{
    vi.stubGlobal('fetch',vi.fn().mockRejectedValue(new TypeError('network')));
    await expect(request('overview',new URLSearchParams(),new AbortController().signal,()=>true)).rejects.toMatchObject({code:'NETWORK_ERROR'});
  });
  it('never reflects arbitrary backend exception or credential text',async()=>{
    vi.stubGlobal('fetch',vi.fn().mockResolvedValue(new Response(JSON.stringify({error:{code:'DATA_SOURCE_UNAVAILABLE',message:'fixture-secret-must-stay-private'}}),{status:503})));
    const error=await request('overview',new URLSearchParams(),new AbortController().signal,()=>true).catch(e=>e as ApiError);
    expect(error).toBeInstanceOf(ApiError);expect(String(error)).not.toContain('fixture-secret');
  });
  it('rejects malformed successful JSON instead of treating it as a dashboard',async()=>{
    vi.stubGlobal('fetch',vi.fn().mockResolvedValue(new Response(JSON.stringify({data:[]}))));
    await expect(request('overview',new URLSearchParams(),new AbortController().signal,()=>true)).rejects.toMatchObject({code:'INVALID_RESPONSE'});
  });
  it('propagates cancellation without showing a source error',async()=>{
    const controller=new AbortController();controller.abort();
    vi.stubGlobal('fetch',vi.fn().mockRejectedValue(new DOMException('canceled','AbortError')));
    await expect(request('overview',new URLSearchParams(),controller.signal,()=>true)).rejects.toMatchObject({name:'AbortError'});
  });
});

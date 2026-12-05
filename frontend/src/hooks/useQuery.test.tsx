import { act, renderHook, waitFor } from '@testing-library/react';
import { expect, it, vi } from 'vitest';
import { useQuery } from './useQuery';
it('never lets an obsolete request replace a newer selection',async()=>{
  let finishOld!:(v:string)=>void,finishNew!:(v:string)=>void;
  const old=new Promise<string>(resolve=>{finishOld=resolve;});
  const current=new Promise<string>(resolve=>{finishNew=resolve;});
  const loader=vi.fn().mockReturnValueOnce(old).mockReturnValueOnce(current);
  const {result,rerender}=renderHook(({key})=>useQuery<string>(key,loader),{initialProps:{key:'old'}});
  rerender({key:'new'});expect(result.current.data).toBeNull();
  await act(async()=>finishNew('current selection'));
  await waitFor(()=>expect(result.current.data).toBe('current selection'));
  await act(async()=>finishOld('obsolete selection'));
  expect(result.current.data).toBe('current selection');
});

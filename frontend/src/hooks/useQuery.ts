import { useEffect, useRef, useState } from 'react';
import { ApiError } from '../api/client';

export function useQuery<T>(key: string, load: (signal:AbortSignal)=>Promise<T>) {
  const loadRef=useRef(load); loadRef.current=load;
  const [attempt,setAttempt]=useState(0);
  const [state,setState]=useState<{key:string; data:T|null; error:ApiError|null; loading:boolean}>({key,data:null,error:null,loading:true});
  useEffect(()=>{
    const controller=new AbortController();
    setState({key,data:null,error:null,loading:true});
    loadRef.current(controller.signal).then(data=>{
      if(!controller.signal.aborted) setState({key,data,error:null,loading:false});
    }).catch(error=>{
      if(!controller.signal.aborted) setState({key,data:null,error:error instanceof ApiError?error:new ApiError('UNKNOWN','The analytics request could not be completed.'),loading:false});
    });
    return ()=>controller.abort();
  },[key,attempt]);
  // Old values are hidden synchronously, before the new effect starts.
  const current=state.key===key?state:{key,data:null,error:null,loading:true};
  return {...current,retry:()=>setAttempt(n=>n+1)};
}

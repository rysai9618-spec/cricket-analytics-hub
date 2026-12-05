import { useState } from 'react';

// A changed request population immediately hides its previous page selection.
export function useScopedPage(key:string) {
  const [state,setState]=useState({key,page:1});
  return {page:state.key===key?state.page:1,onPage:(page:number)=>setState({key,page})};
}

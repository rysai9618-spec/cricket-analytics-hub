import type { MatchRow } from '../api/types';

export function recordedResult(match:MatchRow) {
  if(match.regulation_result==='no_result')return 'No result';
  if(match.regulation_result==='tie')return match.winner?`Regulation tie · final winner: ${match.winner.name}`:'Regulation tie · no final winner recorded';
  const margin=match.margin_runs!==null?` by ${match.margin_runs} runs`:match.margin_wickets!==null?` by ${match.margin_wickets} wickets`:'';
  return match.winner?`${match.winner.name} won${margin}`:'Winner not recorded';
}

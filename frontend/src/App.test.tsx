import { render,screen,waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach,expect,it,vi } from 'vitest';
import { AppRoutes } from './App';
import { api,ApiError } from './api/client';
afterEach(()=>vi.restoreAllMocks());
it('shows a real API failure and retry instead of fabricated dashboard cards',async()=>{
  vi.spyOn(api,'ready').mockRejectedValue(new ApiError('UNAVAILABLE','Unavailable'));
  vi.spyOn(api,'filters').mockRejectedValue(new ApiError('UNAVAILABLE','Unavailable'));
  vi.spyOn(api,'overview').mockRejectedValue(new ApiError('NETWORK_ERROR','Start the backend and try again.'));
  vi.spyOn(api,'matches').mockRejectedValue(new ApiError('UNAVAILABLE','Unavailable'));
  render(<MemoryRouter><AppRoutes/></MemoryRouter>);
  await waitFor(()=>expect(screen.getByRole('alert')).toHaveTextContent('Start the backend'));
  expect(screen.getByRole('button',{name:'Try again'})).toBeEnabled();
  expect(screen.queryByText('Matches recorded')).not.toBeInTheDocument();
  expect(screen.getByRole('link',{name:'Batting Analytics'})).toHaveAttribute('href','/batting');
  for(const [name,path] of [['Player Explorer','/players'],['Team Analytics','/teams'],['Venue Analytics','/venues'],['Match Explorer','/matches'],['Insights & Methodology','/insights']])expect(screen.getByRole('link',{name})).toHaveAttribute('href',path);
});

import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, expect, it, vi } from 'vitest';
import { AppRoutes } from '../App';
import { api } from '../api/client';
import { EMPTY_SCOPE } from '../api/types';
import { envelope, foundation, page, teamA, teamProfile } from '../test/explorerFixtures';
afterEach(()=>vi.restoreAllMocks());
it('compares a franchise across explicit seasons, retains other shared filters, and withholds all outcome rates',async()=>{
  foundation();vi.spyOn(api,'teams').mockResolvedValue(envelope(page([teamProfile()])));
  const team=vi.spyOn(api,'team').mockResolvedValue(envelope(teamProfile()));
  render(<MemoryRouter initialEntries={['/teams?season=2009&venue_id=301']}><AppRoutes/></MemoryRouter>);
  const user=userEvent.setup();await screen.findByText('The teams behind each season');
  await user.selectOptions(screen.getByLabelText('Franchise A'),'101');
  await user.selectOptions(screen.getByLabelText('Season A'),'2008');
  await user.selectOptions(screen.getByLabelText('Franchise B'),'101');
  await user.selectOptions(screen.getByLabelText('Season B'),'2009');
  await user.selectOptions(screen.getByLabelText('Franchise opponent'),'202');
  await waitFor(()=>{
    expect(team).toHaveBeenCalledWith(teamA.team_id,{...EMPTY_SCOPE,season:[2008],venue_id:[301]},{opponent_id:202},expect.any(AbortSignal));
    expect(team).toHaveBeenCalledWith(teamA.team_id,{...EMPTY_SCOPE,season:[2009],venue_id:[301]},{opponent_id:202},expect.any(AbortSignal));
  });
  expect(await screen.findByRole('region',{name:'Franchise A record'})).toBeVisible();
  expect(screen.queryByText(/999,999/)).not.toBeInTheDocument();
  expect(screen.queryByRole('columnheader',{name:/win %|percentage/i})).not.toBeInTheDocument();
});
it('uses supported sorting and resets the collection page when sorting changes',async()=>{
  foundation();const teams=vi.spyOn(api,'teams').mockImplementation(async(_scope,options)=>envelope(page([teamProfile()],options.page,26)));
  render(<MemoryRouter initialEntries={['/teams']}><AppRoutes/></MemoryRouter>);
  const user=userEvent.setup();await screen.findByRole('button',{name:'Next page'});
  await user.click(screen.getByRole('button',{name:'Next page'}));
  await waitFor(()=>expect(teams).toHaveBeenLastCalledWith(EMPTY_SCOPE,expect.objectContaining({page:2}),expect.any(AbortSignal)));
  await user.selectOptions(screen.getByLabelText('Team sort'),'matches');
  await waitFor(()=>expect(teams).toHaveBeenLastCalledWith(EMPTY_SCOPE,expect.objectContaining({sort:'matches',page:1}),expect.any(AbortSignal)));
});

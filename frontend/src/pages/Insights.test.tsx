import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, expect, it, vi } from 'vitest';
import { AppRoutes } from '../App';
import { api } from '../api/client';
import { EMPTY_SCOPE } from '../api/types';
import { envelope, foundation, methodology } from '../test/explorerFixtures';
afterEach(()=>vi.restoreAllMocks());
it('shows API observations and global policy, updates only findings with filters and excludes disputed formulas',async()=>{
  foundation();const insights=vi.spyOn(api,'insights').mockResolvedValue(envelope({items:[{title:'Fixture observed finding',text:'Fixture response text, not a runtime example.',scope:envelope(null).meta.applied_filters,coverage:{first_match_date:null,last_match_date:null},metric_ids:['overview.matches'],source_ids:['analytics'],kind:'observed_finding'}]}));
  const policy=vi.spyOn(api,'methodology').mockResolvedValue(envelope(methodology,'report'));
  render(<MemoryRouter initialEntries={['/insights']}><AppRoutes/></MemoryRouter>);
  expect(await screen.findByText('Fixture observed finding')).toBeVisible();
  expect(await screen.findByText('M04: withheld pending verification')).toBeVisible();
  expect(screen.queryByText('DO NOT PUBLISH THIS FORMULA')).not.toBeInTheDocument();
  expect(screen.getByText('Source: project metric policy · Definition register')).toBeVisible();
  const user=userEvent.setup();await user.click(screen.getByText('Fixture verified definition'));
  expect(screen.getByText('COUNT(DISTINCT selected match_id)')).toBeVisible();
  await user.selectOptions(screen.getByLabelText('Season'),'2009');await user.click(screen.getByRole('button',{name:'Apply filters'}));
  await waitFor(()=>expect(insights).toHaveBeenLastCalledWith({...EMPTY_SCOPE,season:[2009]},expect.any(AbortSignal)));
  expect(policy).toHaveBeenCalledTimes(1);
});
it('does not replace an empty finding selection with a static narrative',async()=>{
  foundation();vi.spyOn(api,'insights').mockResolvedValue(envelope({items:[]}));vi.spyOn(api,'methodology').mockResolvedValue(envelope(methodology,'report'));
  render(<MemoryRouter initialEntries={['/insights']}><AppRoutes/></MemoryRouter>);
  expect(await screen.findByText('No findings for this selection')).toBeVisible();
  expect(screen.queryByText('Fixture observed finding')).not.toBeInTheDocument();
});
it('suppresses disputed narratives and mislabeled disputed formulas defensively',async()=>{
  foundation();vi.spyOn(api,'insights').mockResolvedValue(envelope({items:[{title:'Unreleased fixture',text:'DO NOT PUBLISH THIS NARRATIVE',scope:envelope(null).meta.applied_filters,coverage:{first_match_date:null,last_match_date:null},metric_ids:['venue.venue_index'],source_ids:['analytics'],kind:'observed_finding'}]}));
  vi.spyOn(api,'methodology').mockResolvedValue(envelope({...methodology,definitions:methodology.definitions.map(d=>({...d,issue_ids:[]}))},'report'));
  render(<MemoryRouter initialEntries={['/insights']}><AppRoutes/></MemoryRouter>);
  expect(await screen.findByText('Finding unavailable')).toBeVisible();
  expect(screen.queryByText('DO NOT PUBLISH THIS NARRATIVE')).not.toBeInTheDocument();
  expect(screen.queryByText('DO NOT PUBLISH THIS FORMULA')).not.toBeInTheDocument();
  expect(screen.queryByText('Fixture disputed definition')).not.toBeInTheDocument();
});

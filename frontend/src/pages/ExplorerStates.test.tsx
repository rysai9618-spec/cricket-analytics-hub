import { render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, expect, it, vi } from 'vitest';
import { AppRoutes } from '../App';
import { api, ApiError } from '../api/client';
import { envelope, foundation, methodology, page, venueProfile } from '../test/explorerFixtures';
afterEach(()=>vi.restoreAllMocks());
const routes=[['/players','players'],['/teams','teams'],['/venues','venues'],['/matches','matchList'],['/insights','insights']] as const;
it.each(routes)('keeps %s loading without displaying placeholder analytics',async(path,method)=>{
  foundation();vi.spyOn(api,'methodology').mockResolvedValue(envelope(methodology,'report'));
  vi.spyOn(api,method).mockReturnValue(new Promise<never>(()=>{}));
  render(<MemoryRouter initialEntries={[path]}><AppRoutes/></MemoryRouter>);
  expect(screen.getAllByRole('status').some(s=>/loading|searching/i.test(s.textContent??''))).toBe(true);
  expect(screen.queryByText('Fixture A')).not.toBeInTheDocument();
});
it.each(routes)('shows a source failure on %s without a mock fallback',async(path,method)=>{
  foundation();vi.spyOn(api,'methodology').mockResolvedValue(envelope(methodology,'report'));
  vi.spyOn(api,method).mockRejectedValue(new ApiError('DATA_SOURCE_UNAVAILABLE','Fixture source unavailable'));
  render(<MemoryRouter initialEntries={[path]}><AppRoutes/></MemoryRouter>);
  expect((await screen.findAllByRole('alert')).some(a=>a.textContent?.includes('Fixture source unavailable'))).toBe(true);
  expect(screen.queryByText('Fixture A')).not.toBeInTheDocument();
  expect(screen.getByRole('button',{name:'Try again'})).toBeEnabled();
});
it.each([['/teams','teams'],['/venues','venues'],['/matches','matchList']] as const)('shows an empty collection on %s',async(path,method)=>{
  foundation();const data=method==='venues'?{...page([]),reference:venueProfile().reference}:page([]);
  vi.spyOn(api,method).mockResolvedValue(envelope(data));
  render(<MemoryRouter initialEntries={[path]}><AppRoutes/></MemoryRouter>);
  expect(await screen.findByText(path==='/matches'?'No recorded fixtures':'No records for this selection')).toBeVisible();
  expect(screen.getByRole('button',{name:'Next page'})).toBeDisabled();
});

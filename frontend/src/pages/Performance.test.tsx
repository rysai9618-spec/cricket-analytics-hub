import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { expect, it, vi } from 'vitest';
import { AppRoutes } from '../App';
import { api, ApiError } from '../api/client';
import { EMPTY_SCOPE, type ApiResponse, type BattingRow, type Page } from '../api/types';

it('sends phase and innings filters, suppresses phase strike-rate sorting, and handles an empty result', async () => {
  // Isolated empty contract fixture, never imported by the runtime application.
  const response: ApiResponse<Page<BattingRow>> = {
    data: { items: [], pagination: { page: 1, page_size: 25, total_items: 0, total_pages: 0, has_next: false, has_previous: false } },
    meta: {
      api_version: 'v1', policy_version: 'core-regulation-v1', generated_at: '', request_id: '',
      applied_filters: { ...EMPTY_SCOPE, represented_team_id: [], opponent_id: null, phase: [], innings_no: [], super_overs: 'exclude' },
      qualification: [], sources: [], warnings: [],
    },
  };
  vi.spyOn(api, 'ready').mockRejectedValue(new ApiError('UNAVAILABLE', 'Unavailable'));
  vi.spyOn(api, 'filters').mockRejectedValue(new ApiError('UNAVAILABLE', 'Unavailable'));
  const batting = vi.spyOn(api, 'batting').mockResolvedValue(response);
  render(<MemoryRouter initialEntries={['/batting']}><AppRoutes /></MemoryRouter>);
  expect(await screen.findByText('No qualifying performances')).toBeVisible();
  const user = userEvent.setup();
  await user.selectOptions(screen.getByLabelText('Phase'), 'death');
  await user.selectOptions(screen.getByLabelText('Innings'), '2');
  await waitFor(() => expect(batting).toHaveBeenLastCalledWith(
    EMPTY_SCOPE, expect.objectContaining({ phase: ['death'], innings_no: [2], page: 1 }), expect.any(AbortSignal),
  ));
  expect(screen.getByRole('option', { name: 'Strike rate' })).toBeDisabled();
  expect(screen.getByRole('button', { name: 'Next page' })).toBeDisabled();
  expect(screen.queryByText(/Page 1 of 0/)).not.toBeInTheDocument();
});

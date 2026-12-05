import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { expect,it,vi } from 'vitest';
import { Filters } from './Filters';
import { EMPTY_SCOPE } from '../api/types';
it('rejects an inverted date range before sending it to the API',async()=>{
  const apply=vi.fn();const user=userEvent.setup();
  render(<Filters scope={EMPTY_SCOPE} options={{seasons:[],teams:[],venues:[]}} loading={false} onApply={apply}/>);
  await user.click(screen.getByRole('button',{name:'Date and result filters'}));
  const from=screen.getByLabelText('From date'),to=screen.getByLabelText('To date');
  const {fireEvent}=await import('@testing-library/react');
  fireEvent.change(from,{target:{value:'2026-02-01'}});fireEvent.change(to,{target:{value:'2026-01-01'}});
  await user.click(screen.getByRole('button',{name:'Apply filters'}));
  expect(screen.getByRole('alert')).toHaveTextContent('start date');expect(apply).not.toHaveBeenCalled();
});
it('disables unavailable filter options rather than inventing choices',()=>{
  render(<Filters scope={EMPTY_SCOPE} options={null} loading={false} onApply={vi.fn()}/>);
  expect(screen.getByLabelText('Season')).toBeDisabled();expect(screen.getByRole('button',{name:'Apply filters'})).toBeDisabled();
});

import {render, screen} from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import {describe, expect, it, vi} from 'vitest';
import {RecordEditor, RecordsTable, type Mutation} from './management';

describe('RecordsTable', () => {
  it('says when there are no records', () => {
    render(<RecordsTable rows={[]} />);
    expect(screen.getByText('No records found.')).toBeInTheDocument();
  });

  it('shows readable column names and values', () => {
    render(<RecordsTable rows={[{id: '1', values: {duration_minutes: 30}}]} />);
    expect(screen.getByRole('columnheader', {name: 'duration minutes'})).toBeInTheDocument();
    expect(screen.getByRole('cell', {name: '30'})).toBeInTheDocument();
  });
});

describe('RecordEditor', () => {
  it('sends the typed values to the action and shows its message', async () => {
    const action = vi.fn<Mutation>(async () => 'Saved.');
    render(<RecordEditor fields={[{name: 'name', type: 'text'}]} action={action} />);

    await userEvent.type(screen.getByLabelText('name'), 'Beard trim');
    await userEvent.click(screen.getByRole('button', {name: 'Save'}));

    expect(await screen.findByText('Saved.')).toBeInTheDocument();
    expect(action.mock.calls[0]?.[1].get('name')).toBe('Beard trim');
  });
});

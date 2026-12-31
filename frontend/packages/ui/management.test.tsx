import {act, render, screen, waitFor} from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import {useState} from 'react';
import {describe, expect, it, vi} from 'vitest';
import {RecordEditor, type Field, type Mutation, type RecordRow} from './management';

const nameField: Field[] = [{name: 'name', type: 'text'}];
const roleField: Field[] = [{name: 'role', type: 'text', options: ['STYLIST', 'FRONT_DESK']}];
const replies = (message: string) => vi.fn<Mutation>(async () => message);
const save = () => userEvent.click(screen.getByRole('button', {name: 'Save'}));
const sent = (action: ReturnType<typeof replies>, name: string) => action.mock.lastCall?.[1].get(name);

/** Mimics the app: a successful save refreshes the row with what the server stored. */
function SavedRow({fields, initial}: {fields: Field[]; initial: RecordRow}) {
  const [row, setRow] = useState(initial);
  const action: Mutation = async (_previous, form) => {
    const values = Object.fromEntries([...form].map(([key, value]) => [key, String(value).trim()]));
    setRow({id: row.id, values});
    return 'Saved.';
  };
  return <RecordEditor fields={fields} row={row} action={action} />;
}

// RecordsTable moved to table.tsx, where DataTable is; its tests moved with it, to table.test.tsx.

describe('RecordEditor saving', () => {
  it('sends the typed values to the action and shows its message', async () => {
    const action = replies('Saved.');
    render(<RecordEditor fields={nameField} action={action} />);

    await userEvent.type(screen.getByLabelText('name'), 'Beard trim');
    await save();

    expect(await screen.findByText('Saved.')).toBeInTheDocument();
    expect(sent(action, 'name')).toBe('Beard trim');
  });

  it('keeps the typed values when adding fails', async () => {
    render(<RecordEditor fields={nameField} action={replies('Request rejected by backend.')} />);

    await userEvent.type(screen.getByLabelText('name'), 'Beard trim');
    await save();

    await screen.findByText('Request rejected by backend.');
    expect(screen.getByLabelText('name')).toHaveValue('Beard trim');
  });

  it('keeps the edited value, not the stored one, when editing fails', async () => {
    const row = {id: '1', values: {name: 'Haircut'}};
    render(<RecordEditor fields={nameField} row={row} action={replies('Service unavailable.')} />);

    await userEvent.clear(screen.getByLabelText('name'));
    await userEvent.type(screen.getByLabelText('name'), 'Hair spa');
    await save();

    await screen.findByText('Service unavailable.');
    expect(screen.getByLabelText('name')).toHaveValue('Hair spa');
  });

  it('clears the add form after every successful save', async () => {
    render(<RecordEditor fields={nameField} action={replies('Saved.')} />);

    for (const name of ['Beard trim', 'Head massage']) {
      await userEvent.type(screen.getByLabelText('name'), name);
      await save();
      await waitFor(() => expect(screen.getByLabelText('name')).toHaveValue(''));
    }
  });

  it('shows the stored value after a successful edit', async () => {
    render(<SavedRow fields={nameField} initial={{id: '1', values: {name: 'Haircut'}}} />);

    await userEvent.clear(screen.getByLabelText('name'));
    await userEvent.type(screen.getByLabelText('name'), '  Hair spa  ');
    await save();

    await screen.findByText('Saved.');
    await waitFor(() => expect(screen.getByLabelText('name')).toHaveValue('Hair spa'));
  });

  it('disables the button while the save is running', async () => {
    let finish: (message: string) => void = () => {};
    const action: Mutation = () => new Promise((resolve) => (finish = resolve));
    render(<RecordEditor fields={nameField} action={action} />);

    await userEvent.type(screen.getByLabelText('name'), 'Beard trim');
    await save();

    expect(await screen.findByRole('button', {name: 'Saving…'})).toBeDisabled();
    finish('Saved.');
    expect(await screen.findByRole('button', {name: 'Save'})).toBeEnabled();
  });
});

describe('RecordEditor pressed twice', () => {
  it('sends one request for two clicks in one tick, and saves again afterwards', async () => {
    let finish: (message: string) => void = () => {};
    const action = vi.fn<Mutation>(() => new Promise((resolve) => (finish = resolve)));
    render(<RecordEditor fields={nameField} row={{id: '1', values: {name: 'Haircut'}}} action={action} />);
    const button = screen.getByRole('button', {name: 'Save'});
    act(() => {
      button.click();
      button.click();
    });
    await act(async () => finish('Service unavailable.'));
    expect(action).toHaveBeenCalledTimes(1);
    await save();
    expect(action).toHaveBeenCalledTimes(2);
    await act(async () => finish('Saved.'));
  });
});

describe('RecordEditor option fields', () => {
  it('offers only the listed values and sends the chosen one', async () => {
    const action = replies('Saved.');
    render(<RecordEditor fields={roleField} action={action} />);

    const select = screen.getByRole('combobox', {name: 'role'});
    expect(screen.getAllByRole('option').map((option) => option.textContent)).toEqual(['Select…', 'STYLIST', 'FRONT DESK']);
    await userEvent.selectOptions(select, 'FRONT_DESK');
    await save();

    await screen.findByText('Saved.');
    expect(sent(action, 'role')).toBe('FRONT_DESK');
    await waitFor(() => expect(select).toHaveValue(''));
  });

  it('requires a choice', async () => {
    const action = replies('Saved.');
    render(<RecordEditor fields={roleField} action={action} />);

    await save();

    expect(action).not.toHaveBeenCalled();
  });

  it('keeps the chosen option when saving fails', async () => {
    render(<RecordEditor fields={roleField} row={{id: '1', values: {role: 'STYLIST'}}} action={replies('Request rejected by backend.')} />);

    const select = screen.getByRole('combobox', {name: 'role'});
    expect(select).toHaveValue('STYLIST');
    await userEvent.selectOptions(select, 'FRONT_DESK');
    await save();

    await screen.findByText('Request rejected by backend.');
    expect(select).toHaveValue('FRONT_DESK');
  });

  it('shows the stored option after a successful edit', async () => {
    render(<SavedRow fields={roleField} initial={{id: '1', values: {role: 'STYLIST'}}} />);

    await userEvent.selectOptions(screen.getByRole('combobox'), 'FRONT_DESK');
    await save();

    await screen.findByText('Saved.');
    await waitFor(() => expect(screen.getByRole('combobox')).toHaveValue('FRONT_DESK'));
  });

  it('does not silently replace a stored value that is not in the list', async () => {
    const action = replies('Saved.');
    render(<RecordEditor fields={roleField} row={{id: '1', values: {role: 'SUPER_ADMIN'}}} action={action} />);

    expect(screen.getByRole('combobox')).toHaveValue('');
    await save();

    expect(action).not.toHaveBeenCalled();
  });
});

describe('RecordEditor default value', () => {
  const intervalField: Field[] = [{name: 'billing_interval', type: 'text', options: ['monthly', 'yearly'], defaultValue: 'monthly'}];
  const interval = () => screen.getByRole('combobox', {name: 'billing interval'});

  it('starts the add form on the default and sends it when nothing else is chosen', async () => {
    const action = replies('Saved.');
    render(<RecordEditor fields={intervalField} action={action} />);

    expect(interval()).toHaveValue('monthly');
    await save();

    await screen.findByText('Saved.');
    expect(sent(action, 'billing_interval')).toBe('monthly');
  });

  it('starts an edit form on the stored value, or empty when none is stored', () => {
    const {unmount} = render(<RecordEditor fields={intervalField} row={{id: '1', values: {billing_interval: 'yearly'}}} action={replies('Saved.')} />);
    expect(interval()).toHaveValue('yearly');
    unmount();

    render(<RecordEditor fields={intervalField} row={{id: '1', values: {billing_interval: null}}} action={replies('Saved.')} />);
    expect(interval()).toHaveValue('');
  });

  it('goes back to the default after a successful add', async () => {
    render(<RecordEditor fields={intervalField} action={replies('Saved.')} />);

    await userEvent.selectOptions(interval(), 'yearly');
    await save();

    await screen.findByText('Saved.');
    await waitFor(() => expect(interval()).toHaveValue('monthly'));
  });
});

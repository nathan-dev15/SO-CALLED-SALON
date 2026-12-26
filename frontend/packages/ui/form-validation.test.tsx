import {fireEvent, render, screen} from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import {describe, expect, it, vi} from 'vitest';
import {FormValidation} from './form-validation';

const submitted = vi.fn();
const draw = () => render(
  <>
    <FormValidation />
    <form aria-label="f" onSubmit={(e) => { e.preventDefault(); submitted(); }}>
      <label>Shop name<input name="name" required /></label>
      <label>Owner email<input name="email" type="email" required /></label>
      <label>PIN code<input name="pin" pattern="[0-9]{6}" data-error="Enter a 6-digit PIN code." /></label>
      <label>Plan<select name="plan" required defaultValue=""><option value="">Pick</option><option value="a">Basic</option></select></label>
      <label>New password<input name="next" type="password" /></label>
      <label>New password again<input name="again" type="password" data-match="next" /></label>
      <button>Save</button>
      <button type="reset">Reset</button>
    </form>
  </>,
);
const save = () => userEvent.click(screen.getByRole('button', {name: 'Save'}));
const field = (name: string) => screen.getByLabelText(name);

describe('form validation', () => {
  it('words each wrong field, focuses the first and stops the submit', async () => {
    submitted.mockClear();
    draw();
    await userEvent.type(field('PIN code'), '12');
    await save();
    for (const text of ['Enter shop name.', 'Enter owner email.', 'Enter a 6-digit PIN code.', 'Choose plan.']) expect(screen.getByText(text)).toBeInTheDocument();
    expect(field('Shop name')).toHaveFocus();
    expect(field('Shop name')).toHaveAttribute('aria-invalid', 'true');
    expect(field('Shop name')).toHaveAccessibleDescription('Enter shop name.');
    expect(submitted).not.toHaveBeenCalled();
  });

  it('updates the message while typing and removes it once the value is right', async () => {
    draw();
    await save();
    await userEvent.type(field('Owner email'), 'nobody');
    expect(screen.getByText('Enter a valid email address, like name@example.com.')).toBeInTheDocument();
    await userEvent.type(field('Owner email'), '@example.test');
    expect(screen.queryByText(/valid email/)).not.toBeInTheDocument();
    expect(field('Owner email')).not.toHaveAttribute('aria-invalid');
    expect(field('Owner email')).not.toHaveAttribute('aria-describedby');
  });

  it('refuses spaces alone and passwords that differ', async () => {
    submitted.mockClear();
    draw();
    await userEvent.type(field('Shop name'), '   ');
    await userEvent.type(field('Owner email'), 'a@example.test');
    await userEvent.selectOptions(field('Plan'), 'a');
    await userEvent.type(field('New password again'), 'one');
    await userEvent.type(field('New password'), 'two');
    await save();
    expect(screen.getByText('Enter shop name.')).toBeInTheDocument();
    expect(screen.getByText('The two passwords do not match.')).toBeInTheDocument();
    await userEvent.type(field('Shop name'), 'Studio');
    await userEvent.clear(field('New password'));
    await userEvent.type(field('New password'), 'one');
    expect(screen.queryByText('The two passwords do not match.')).not.toBeInTheDocument();
    await save();
    expect(submitted).toHaveBeenCalledTimes(1);
  });

  it('clears the messages when the form is reset', async () => {
    draw();
    await save();
    fireEvent.click(screen.getByRole('button', {name: 'Reset'}));
    expect(screen.queryByText('Enter shop name.')).not.toBeInTheDocument();
  });
});

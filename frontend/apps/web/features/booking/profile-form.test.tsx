import {render, screen} from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import {describe, expect, it, vi} from 'vitest';
import {registerCustomer, updateProfile} from './actions';
import {ProfileForm} from './profile-form';

vi.mock('./actions', () => ({updateProfile: vi.fn(), registerCustomer: vi.fn()}));

const UNAVAILABLE = 'Service unavailable.';
const ACCEPTED = 'Registration accepted. Follow any verification instructions from the service.';
const stored = {name: 'Stored Name', email: 'stored@example.test', phone: '1111'};
const typed = {name: 'New Name', email: 'new@example.test', phone: '2222'};

const field = (label: string) => screen.getByLabelText(label);

async function fill(values: typeof typed) {
  for (const [label, value] of Object.entries(values)) {
    await userEvent.clear(field(label));
    // Pasted, not typed: a key press at a time can run past the test timeout on a busy machine.
    await userEvent.paste(value);
  }
}

async function submit(button: string, message: string) {
  await userEvent.click(screen.getByRole('button', {name: button}));
  await screen.findByText(message);
}

function expectValues(values: typeof typed) {
  for (const [label, value] of Object.entries(values)) expect(field(label)).toHaveValue(value);
}

const sent = (action: typeof updateProfile) => Object.fromEntries(vi.mocked(action).mock.lastCall![1]);

describe('profile form', () => {
  it.each([
    ['fails', UNAVAILABLE],
    ['is refused', 'Check profile fields.'],
    ['succeeds', 'Profile updated.'],
  ])('keeps the typed values when the save %s', async (_name, message) => {
    vi.mocked(updateProfile).mockResolvedValue(message);
    render(<ProfileForm values={stored} />);

    await fill(typed);
    await submit('Save profile', message);

    expectValues(typed);
    expect(sent(updateProfile)).toEqual(typed);
  });
});

describe('registration form', () => {
  const register = async (message: string) => {
    vi.mocked(registerCustomer).mockResolvedValue(message);
    render(<ProfileForm register />);
    await fill(typed);
    await userEvent.type(field('Password'), 'a-test-only-password');
    await submit('Register', message);
  };

  it('keeps name, email and phone after a failure, and clears the password as before', async () => {
    await register(UNAVAILABLE);

    expectValues(typed);
    expect(field('Password')).toHaveValue('');
    expect(sent(registerCustomer)).toEqual({...typed, password: 'a-test-only-password'});
  });

  it('clears the password again when a retry fails with the same message', async () => {
    await register(UNAVAILABLE);
    await userEvent.type(field('Password'), 'a-second-test-password');
    await submit('Register', UNAVAILABLE);

    await vi.waitFor(() => expect(field('Password')).toHaveValue(''));
    expect(registerCustomer).toHaveBeenCalledTimes(2);
  });

  it('empties the whole form once registration is accepted', async () => {
    await register(ACCEPTED);

    await vi.waitFor(() => expectValues({name: '', email: '', phone: ''}));
    expect(field('Password')).toHaveValue('');
  });
});

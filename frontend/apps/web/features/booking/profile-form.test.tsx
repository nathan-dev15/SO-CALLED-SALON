import {fireEvent, render, screen} from '@testing-library/react';
import {describe, expect, it, vi} from 'vitest';
import {registerCustomer, updateProfile} from './actions';
import {ProfileForm} from './profile-form';

vi.mock('./actions', () => ({updateProfile: vi.fn(), registerCustomer: vi.fn()}));

const UNAVAILABLE = 'Service unavailable.';
const ACCEPTED = 'Registration accepted. Follow any verification instructions from the service.';
const stored = {name: 'Stored Name', email: 'stored@example.test', phone: '1111'};
const typed = {name: 'New Name', email: 'new@example.test', phone: '2222'};

const field = (label: string) => screen.getByLabelText(label);

// These tests are about what the form keeps and submits, not about key presses, so each field takes one change
// event. Simulated typing and role queries cost enough in jsdom to exceed the test timeout on a slow machine.
const enter = (label: string, value: string) => fireEvent.change(field(label), {target: {value}});

function fill(values: typeof typed) {
  for (const [label, value] of Object.entries(values)) enter(label, value);
}

async function submit(button: string, message: string) {
  fireEvent.click(screen.getByText(button, {selector: 'button'}));
  await screen.findByText(message);
}

// The form clears the password in an effect, which can run after the reply's message is already on screen.
const passwordCleared = () => vi.waitFor(() => expect(field('Password')).toHaveValue(''));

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

    fill(typed);
    await submit('Save profile', message);

    expectValues(typed);
    expect(sent(updateProfile)).toEqual(typed);
  });
});

describe('registration form', () => {
  const register = async (message: string) => {
    vi.mocked(registerCustomer).mockResolvedValue(message);
    render(<ProfileForm register />);
    fill(typed);
    enter('Password', 'a-test-only-password');
    await submit('Register', message);
  };

  it('keeps name, email and phone after a failure, and clears the password as before', async () => {
    await register(UNAVAILABLE);

    await passwordCleared();
    expectValues(typed);
    expect(sent(registerCustomer)).toEqual({...typed, password: 'a-test-only-password'});
  });

  it('clears the password again when a retry fails with the same message', async () => {
    await register(UNAVAILABLE);
    await passwordCleared();
    enter('Password', 'a-second-test-password');
    await submit('Register', UNAVAILABLE);

    // The same message is still on screen from the first reply, so only the field shows the second one.
    await passwordCleared();
    expect(registerCustomer).toHaveBeenCalledTimes(2);
  });

  it('empties the whole form once registration is accepted', async () => {
    await register(ACCEPTED);

    await vi.waitFor(() => expectValues({name: '', email: '', phone: ''}));
    await passwordCleared();
  });
});

describe('browser autofill (WCAG 1.3.5, identify input purpose)', () => {
  it.each([
    ['name', 'name'],
    ['email', 'email'],
    ['phone', 'tel'],
  ])('names the purpose of the %s field as "%s"', (label, token) => {
    render(<ProfileForm register />);
    expect(field(label)).toHaveAttribute('autocomplete', token);
  });

  it('keeps a new password out of saved-password autofill', () => {
    render(<ProfileForm register />);
    expect(field('Password')).toHaveAttribute('autocomplete', 'new-password');
  });
});

describe('email address (D-018 rule 10)', () => {
  it('is read only on the profile and explained, but still sent unchanged', async () => {
    vi.mocked(updateProfile).mockResolvedValue('Profile updated.');
    render(<ProfileForm values={stored} />);
    expect(field('email')).toHaveAttribute('readonly');
    expect(field('email')).toHaveAccessibleDescription('Your email address cannot be changed.');
    enter('name', 'Changed Name');
    await submit('Save profile', 'Profile updated.');
    expect(sent(updateProfile)).toEqual({...stored, name: 'Changed Name'});
  });

  it('is editable when registering', () => {
    render(<ProfileForm register />);
    expect(field('email')).not.toHaveAttribute('readonly');
  });
});

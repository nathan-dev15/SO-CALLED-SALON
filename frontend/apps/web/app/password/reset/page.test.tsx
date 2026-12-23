import {cleanup, render, screen} from '@testing-library/react';
import {describe, expect, it, vi} from 'vitest';
import ResetPage from './page';

// The form has its own tests; here only what the page hands to it matters.
vi.mock('../../../components/new-password-form', () => ({
  NewPasswordForm: ({kind, customerSignIn}: {kind: string; customerSignIn?: boolean}) => <p data-testid="form">{`${kind} customerSignIn=${customerSignIn}`}</p>,
}));

describe('password reset page', () => {
  it('offers customer sign-in afterwards only while customer booking is on', () => {
    vi.stubEnv('BOOKING_ENABLED', 'true');
    render(<ResetPage />);
    expect(screen.getByTestId('form')).toHaveTextContent('reset customerSignIn=true');
    cleanup();

    vi.stubEnv('BOOKING_ENABLED', undefined);
    render(<ResetPage />);
    expect(screen.getByTestId('form')).toHaveTextContent('reset customerSignIn=false');
  });
});

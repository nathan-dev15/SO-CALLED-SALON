import {render, screen} from '@testing-library/react';
import {describe, expect, it, vi} from 'vitest';
import PartnerLogin from '../../app/partner/login/page';

vi.mock('../../lib/actions', () => ({signIn: vi.fn()}));

describe('owner sign-in page', () => {
  it('shows the two-panel brand and sign-in: form, Forgot password, register and switch links', () => {
    render(PartnerLogin());
    expect(screen.getByRole('heading', {level: 1, name: 'Log in to your salon'})).toBeInTheDocument();
    // Brand panel and the Partner-login chip.
    expect(screen.getByText('Run your whole salon from one place.')).toBeInTheDocument();
    expect(screen.getByText('Partner login')).toBeInTheDocument();
    expect(screen.getByText('For salon owners and managers. Use your partner email and password.')).toBeInTheDocument();
    // The sign-in form. A branch signs in here too, so the field takes an email or a User ID.
    expect(screen.getByLabelText('Email or User ID')).toBeInTheDocument();
    expect(screen.getByLabelText('Password')).toBeInTheDocument();
    expect(screen.getByRole('button', {name: 'Log in'})).toBeInTheDocument();
    expect(screen.getByRole('button', {name: 'Show'})).toBeInTheDocument();
    expect(screen.getByRole('link', {name: 'Forgot password?'})).toHaveAttribute('href', '/password/forgot');
    expect(screen.getByRole('link', {name: 'Register your salon'})).toHaveAttribute('href', '/for-salons');
    expect(screen.getByRole('link', {name: 'Stylist login'})).toHaveAttribute('href', '/stylist/login');
  });
});

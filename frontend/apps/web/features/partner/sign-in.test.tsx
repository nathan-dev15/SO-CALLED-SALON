import {render, screen} from '@testing-library/react';
import {describe, expect, it, vi} from 'vitest';
import PartnerLogin from '../../app/partner/login/page';

vi.mock('../../lib/actions', () => ({signIn: vi.fn()}));

describe('owner sign-in page', () => {
  it('shows the branded card with the sign-in form, Forgot password and Home links', () => {
    render(PartnerLogin());
    expect(screen.getByRole('heading', {level: 1, name: 'Salon owner sign in'})).toBeInTheDocument();
    // The redesign adds a branded badge and a lead line.
    expect(screen.getByText('Salon owner')).toBeInTheDocument();
    expect(screen.getByText('Manage your salon, team and bookings.')).toBeInTheDocument();
    expect(screen.getByLabelText('Email')).toBeInTheDocument();
    expect(screen.getByLabelText('Password')).toBeInTheDocument();
    expect(screen.getByRole('button', {name: 'Sign in'})).toBeInTheDocument();
    expect(screen.getByRole('link', {name: 'Forgot password?'})).toBeInTheDocument();
    expect(screen.getByRole('link', {name: 'Home'})).toHaveAttribute('href', '/');
  });
});

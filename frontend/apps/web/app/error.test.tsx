import {fireEvent, render, screen} from '@testing-library/react';
import {renderToStaticMarkup} from 'react-dom/server';
import {describe, expect, it, vi} from 'vitest';
import ErrorPage from './error';
import GlobalError from './global-error';

describe('error page', () => {
  it('says something went wrong, and offers to try again and to go home', () => {
    const retry = vi.fn();
    render(<ErrorPage error={new Error('boom')} retry={retry} />);
    expect(screen.getByRole('alert')).toBeInTheDocument();
    expect(screen.getByRole('heading', {level: 1, name: 'Something went wrong'})).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', {name: 'Try again'}));
    expect(retry).toHaveBeenCalledOnce();
    expect(screen.getByRole('link', {name: 'Home'})).toHaveAttribute('href', '/');
    expect(screen.getByRole('link', {name: 'SO-CALLED SALON'})).toHaveAttribute('href', '/');
  });

  it('shows the digest for the server log, never the message of the error', () => {
    const error = Object.assign(new Error('internal detail that must not reach a visitor'), {digest: 'abc123'});
    const {container} = render(<ErrorPage error={error} retry={vi.fn()} />);
    expect(container).toHaveTextContent('Reference: abc123');
    expect(container).not.toHaveTextContent('internal detail');
  });

  it.each([['an error without a digest', new Error('boom')], ['a value that is not an error', 'boom'], ['nothing', undefined]])(
    'shows no reference for %s',
    (_label, error) => {
      const {container} = render(<ErrorPage error={error} retry={vi.fn()} />);
      expect(container).not.toHaveTextContent('Reference');
      expect(screen.getByRole('button', {name: 'Try again'})).toBeInTheDocument();
    },
  );
});

describe('global error page', () => {
  it('brings its own html, language and title, and the same notice', () => {
    const html = renderToStaticMarkup(<GlobalError error={new Error('boom')} retry={vi.fn()} />);
    expect(html).toContain('<html lang="en">');
    expect(html).toContain('<title>Something went wrong | SO-CALLED SALON</title>');
    expect(html).toContain('Something went wrong');
    expect(html).toContain('Try again');
  });
});

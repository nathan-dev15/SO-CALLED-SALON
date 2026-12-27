import {render, screen} from '@testing-library/react';
import {describe, expect, it} from 'vitest';
import {BusinessTypes} from './home-sections';

describe('business types on the home page', () => {
  it('shows each name with its own picture address', () => {
    const {container} = render(<BusinessTypes items={[{id: 'a1', name: 'Spa'}]} />);
    expect(screen.getByRole('heading', {name: 'Browse by business type'})).toBeInTheDocument();
    expect(screen.getByText('Spa')).toBeInTheDocument();
    expect(container.querySelector('img')).toHaveAttribute('src', '/category-image/a1');
  });

  it('is left out when there is none', () => {
    const {container} = render(<BusinessTypes items={[]} />);
    expect(container).toBeEmptyDOMElement();
  });
});

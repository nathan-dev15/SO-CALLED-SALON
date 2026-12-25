import {render, screen} from '@testing-library/react';
import {describe, expect, it} from 'vitest';
import {BarChart, Sparkline} from './chart';
import {money} from './format';

const week = [{label: 'Mon', value: 4}, {label: 'Tue', value: 9}, {label: 'Wed', value: 0}];

describe('Sparkline', () => {
  it('says in words what the line shows', () => {
    render(<Sparkline values={[100, 250, 180, 400]} label="Revenue, last 4 weeks" format={money} />);
    const chart = screen.getByRole('img');
    expect(chart).toHaveAccessibleName('Revenue, last 4 weeks: 4 points, rising from ₹100 to ₹400. Lowest ₹100, highest ₹400.');
  });

  it('names a fall a fall', () => {
    render(<Sparkline values={[9, 4]} label="Bookings" />);
    expect(screen.getByRole('img')).toHaveAccessibleName(expect.stringContaining('falling from 9 to 4'));
  });

  it('draws the points inside the box, in attributes rather than a style', () => {
    const {container} = render(<Sparkline values={[0, 5, 10]} label="Bookings" />);
    const points = container.querySelector('polyline')?.getAttribute('points')?.split(' ') ?? [];
    expect(points).toHaveLength(3);
    expect(points.map((pair) => Number(pair.split(',')[0]))).toEqual([0, 50, 100]);
    expect(points.every((pair) => Number(pair.split(',')[1]) >= 0 && Number(pair.split(',')[1]) <= 32)).toBe(true);
    expect(container.querySelector('[style]')).toBeNull();
  });

  it('survives a flat line, where every value is the same', () => {
    const {container} = render(<Sparkline values={[7, 7, 7]} label="Bookings" />);
    expect(screen.getByRole('img')).toHaveAccessibleName(expect.stringContaining('flat from 7 to 7'));
    expect(container.querySelector('polyline')?.getAttribute('points')).toBe('0,16 50,16 100,16');
  });

  it('says so instead of drawing a line through one point', () => {
    render(<Sparkline values={[5]} label="Revenue" />);
    expect(screen.queryByRole('img')).toBeNull();
    expect(screen.getByText('Revenue: not enough history to draw yet.')).toBeInTheDocument();
  });
});

describe('BarChart', () => {
  it('lists every bar and its value in the accessible name', () => {
    render(<BarChart data={week} label="Bookings this week" />);
    expect(screen.getByRole('img')).toHaveAccessibleName('Bookings this week: Mon 4, Tue 9, Wed 0.');
  });

  it('scales the bars to the tallest one and keeps an empty day visible', () => {
    const {container} = render(<BarChart data={week} label="Bookings this week" />);
    const heights = [...container.querySelectorAll('rect')].map((bar) => Number(bar.getAttribute('height')));
    expect(heights[1]).toBeGreaterThan(heights[0] as number);
    expect(heights[2]).toBe(2);
    expect(Math.max(...heights)).toBeLessThanOrEqual(100);
  });

  it('writes the day names under the bars and no inline style anywhere', () => {
    const {container} = render(<BarChart data={week} label="Bookings" format={money} />);
    expect([...container.querySelectorAll('text')].map((text) => text.textContent)).toEqual(['Mon', 'Tue', 'Wed']);
    expect(container.querySelector('[style]')).toBeNull();
  });

  it('says so when there is nothing to draw', () => {
    render(<BarChart data={[]} label="Bookings" />);
    expect(screen.getByText('Bookings: nothing to show yet.')).toBeInTheDocument();
  });
});

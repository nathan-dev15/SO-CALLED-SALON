import {render, screen} from '@testing-library/react';
import {describe, expect, it} from 'vitest';
import {money} from './format';
import {DataTable, RecordsTable} from './table';

const rows = [{id: '1', values: {name: 'Cut', price: 450}}, {id: '2', values: {name: 'Hair spa', price: 1200}}];

describe('DataTable', () => {
  it('shows the columns it is given, in that order', () => {
    render(<DataTable columns={[{key: 'name', label: 'Service'}, {key: 'price', label: 'Price'}]} rows={rows} />);
    expect(screen.getAllByRole('columnheader').map((head) => head.textContent)).toEqual(['Service', 'Price']);
    expect(screen.getByRole('cell', {name: 'Hair spa'})).toBeInTheDocument();
  });

  it('draws a cell with `render`, so money and badges keep their shape', () => {
    render(<DataTable columns={[{key: 'price', label: 'Price', align: 'right', render: (row) => money(Number(row.values.price))}]} rows={rows} />);
    expect(screen.getAllByRole('cell').map((cell) => cell.textContent?.replace(/\s/g, ' '))).toEqual(['₹450', '₹1,200']);
  });

  it('keeps the hooks responsive.css needs to show one card per row on a phone', () => {
    const {container} = render(<DataTable columns={[{key: 'name', label: 'Service'}, {key: 'price', label: 'Price'}]} rows={rows} />);
    expect(container.querySelector('table')).toHaveClass('records');
    expect(screen.getAllByRole('cell').map((cell) => cell.dataset.label)).toEqual(['Service', 'Price', 'Service', 'Price']);
  });

  it('says when there is nothing to show, and takes a richer empty state', () => {
    const {rerender} = render(<DataTable columns={[]} rows={[]} />);
    expect(screen.getByText('No records found.')).toBeInTheDocument();
    rerender(<DataTable columns={[]} rows={[]} empty={<p>No bookings this week.</p>} />);
    expect(screen.getByText('No bookings this week.')).toBeInTheDocument();
  });

  it('writes no inline style, which the Content-Security-Policy would block', () => {
    const {container} = render(<DataTable columns={[{key: 'name', label: 'Service'}]} rows={rows} />);
    expect(container.querySelector('[style]')).toBeNull();
  });
});

// The owner and stylist portals still call this one; its behaviour must not drift.
describe('RecordsTable', () => {
  it('says when there are no records', () => {
    render(<RecordsTable rows={[]} />);
    expect(screen.getByText('No records found.')).toBeInTheDocument();
  });

  it('shows readable column names and values', () => {
    render(<RecordsTable rows={[{id: '1', values: {duration_minutes: 30}}]} />);
    expect(screen.getByRole('columnheader', {name: 'duration minutes'})).toBeInTheDocument();
    expect(screen.getByRole('cell', {name: '30'})).toBeInTheDocument();
  });

  it('labels each cell with its column, which narrow screens show beside the value', () => {
    render(<RecordsTable rows={[{id: '1', values: {name: 'Cut', duration_minutes: 30}}]} />);
    expect(screen.getAllByRole('cell').map((cell) => cell.dataset.label)).toEqual(['name', 'duration minutes']);
  });

  it('takes every key any row carries, and dashes the ones a row is missing', () => {
    render(<RecordsTable rows={[{id: '1', values: {name: 'Cut'}}, {id: '2', values: {name: 'Spa', stylist: 'Asha'}}]} />);
    expect(screen.getAllByRole('columnheader').map((head) => head.textContent)).toEqual(['name', 'stylist']);
    expect(screen.getAllByRole('cell').map((cell) => cell.textContent)).toEqual(['Cut', '—', 'Spa', 'Asha']);
  });
});

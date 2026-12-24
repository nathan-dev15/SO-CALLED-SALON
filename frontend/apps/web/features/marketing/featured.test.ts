import {describe, expect, it} from 'vitest';
import type {Salon} from '../marketplace/model';
import {pickSalons} from './featured';

const salon = (id: string, city: string): Salon => ({id, name: id, city, area: '', description: '', rating: null, services: [], stylists: []});

describe('pickSalons', () => {
  it('takes salons in turn from each city', () => {
    const list = [salon('c1', 'Chennai'), salon('c2', 'Chennai'), salon('c3', 'Chennai'), salon('b1', 'Coimbatore'), salon('t1', 'Trichy'), salon('t2', 'Trichy')];
    expect(pickSalons(list, 5).map((s) => s.id)).toEqual(['c1', 'b1', 't1', 'c2', 't2']);
  });

  it('treats the same city written in different letter case as one city', () => {
    expect(pickSalons([salon('a', 'Chennai'), salon('b', ' chennai '), salon('c', 'Trichy')], 3).map((s) => s.id)).toEqual(['a', 'c', 'b']);
  });

  it('returns fewer when there are fewer, and none for none', () => {
    expect(pickSalons([salon('a', 'Chennai')])).toHaveLength(1);
    expect(pickSalons([])).toEqual([]);
  });

  it('never returns more than the limit', () => {
    const many = Array.from({length: 20}, (_, i) => salon(`s${i}`, ['Chennai', 'Coimbatore', 'Trichy'][i % 3]));
    expect(pickSalons(many)).toHaveLength(6);
    expect(pickSalons(many, 2)).toHaveLength(2);
  });
});

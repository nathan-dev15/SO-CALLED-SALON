import {renderHook, act} from '@testing-library/react';
import {describe, expect, test} from 'vitest';
import {useOffers} from './useOffers';
import type {Offer, OffersData} from './types';

const today = '2027-01-02';

const services = [
  {id: 'haircut', name: 'Haircut', minutes: 30, price: 200},
  {id: 'beard', name: 'Beard Trim', minutes: 20, price: 100},
  {id: 'spa', name: 'Hair Spa', minutes: 60, price: 650},
];
const stylists = [{id: 'arun', name: 'Arun'}, {id: 'ravi', name: 'Ravi'}];

function mkOffer(patch: Partial<Offer> & {id: string}): Offer {
  return {
    name: 'Test', serviceIds: ['haircut'], kind: 'percent', value: 20,
    start: '2026-12-29', end: '2027-01-28', stylistId: null,
    from: '09:00', until: '20:00', active: true, blocked: false, ...patch,
  };
}

const live = mkOffer({id: 'live-1', name: 'Live Offer'});
const scheduled = mkOffer({id: 'sched-1', name: 'Scheduled Offer', start: '2027-01-10', end: '2027-01-31'});
const paused = mkOffer({id: 'paused-1', name: 'Paused Offer', active: false});
const ended = mkOffer({id: 'ended-1', name: 'Ended Offer', start: '2026-12-01', end: '2026-12-31'});
const blocked = mkOffer({id: 'blocked-1', name: 'Blocked Offer', blocked: true});

const data: OffersData = {stylists, services, offers: [live, scheduled, paused, ended, blocked]};

describe('useOffers', () => {
  test('initial state has all offers shown and filter "All"', () => {
    const {result} = renderHook(() => useOffers(data, today));
    expect(result.current.filter).toBe('All');
    expect(result.current.shown).toHaveLength(5);
    expect(result.current.isEmpty).toBe(false);
  });

  test('setFilter narrows shown list to matching state', () => {
    const {result} = renderHook(() => useOffers(data, today));
    act(() => result.current.setFilter('Live'));
    expect(result.current.shown).toHaveLength(1);
    expect(result.current.shown[0].id).toBe('live-1');
  });

  test('setSearch filters by offer name', () => {
    const {result} = renderHook(() => useOffers(data, today));
    act(() => result.current.setSearch('paused'));
    expect(result.current.shown).toHaveLength(1);
    expect(result.current.shown[0].id).toBe('paused-1');
  });

  test('count returns per-state counts', () => {
    const {result} = renderHook(() => useOffers(data, today));
    expect(result.current.count('All')).toBe(5);
    expect(result.current.count('Live')).toBe(1);
    expect(result.current.count('Scheduled')).toBe(1);
    expect(result.current.count('Paused')).toBe(1);
    expect(result.current.count('Ended')).toBe(1);
    expect(result.current.count('Blocked')).toBe(1);
  });

  test('create opens editor at step 1 with empty draft', () => {
    const {result} = renderHook(() => useOffers(data, today));
    act(() => result.current.create());
    expect(result.current.editor).not.toBeNull();
    expect(result.current.editor!.step).toBe(1);
    expect(result.current.editor!.isNew).toBe(true);
    expect(result.current.editor!.draft.serviceIds).toEqual([]);
  });

  test('toggle flips active and shows notice with undo', () => {
    const {result} = renderHook(() => useOffers(data, today));
    act(() => result.current.toggle(live));
    expect(result.current.notice).not.toBeNull();
    expect(result.current.notice!.text).toContain('paused');
    const toggled = result.current.offers.find((o) => o.id === 'live-1');
    expect(toggled!.active).toBe(false);
  });

  test('undo restores previous offers', () => {
    const {result} = renderHook(() => useOffers(data, today));
    act(() => result.current.toggle(live));
    expect(result.current.offers.find((o) => o.id === 'live-1')!.active).toBe(false);
    act(() => result.current.undo());
    expect(result.current.offers.find((o) => o.id === 'live-1')!.active).toBe(true);
    expect(result.current.notice!.text).toContain('undone');
  });

  test('editor.next advances step when valid', () => {
    const {result} = renderHook(() => useOffers(data, today));
    act(() => result.current.create());
    act(() => result.current.editor!.change({serviceIds: ['haircut']}));
    act(() => result.current.editor!.next());
    expect(result.current.editor!.step).toBe(2);
  });

  test('editor.next shows problem when step is invalid', () => {
    const {result} = renderHook(() => useOffers(data, today));
    act(() => result.current.create());
    act(() => result.current.editor!.next());
    expect(result.current.editor!.problem).toBeTruthy();
    expect(result.current.editor!.step).toBe(1);
  });

  test('editor.back returns to previous step', () => {
    const {result} = renderHook(() => useOffers(data, today));
    act(() => result.current.create());
    act(() => result.current.editor!.change({serviceIds: ['haircut']}));
    act(() => result.current.editor!.next());
    expect(result.current.editor!.step).toBe(2);
    act(() => result.current.editor!.back());
    expect(result.current.editor!.step).toBe(1);
  });

  test('editor.save with active=true adds offer and closes editor', () => {
    const {result} = renderHook(() => useOffers(data, today));
    act(() => result.current.create());
    act(() => result.current.editor!.change({serviceIds: ['haircut']}));
    act(() => result.current.editor!.next());
    act(() => result.current.editor!.change({kind: 'percent', value: 10}));
    act(() => result.current.editor!.next());
    act(() => result.current.editor!.next());
    act(() => result.current.editor!.change({name: 'New Offer'}));
    act(() => result.current.editor!.save(true));
    expect(result.current.editor).toBeNull();
    expect(result.current.offers).toHaveLength(6);
    expect(result.current.notice!.text).toContain('live');
  });

  test('editor.save rejects when a step has errors', () => {
    const {result} = renderHook(() => useOffers(data, today));
    act(() => result.current.create());
    act(() => result.current.editor!.save(true));
    expect(result.current.editor).not.toBeNull();
    expect(result.current.editor!.problem).toBeTruthy();
  });

  test('editor.cancel on clean draft closes immediately', () => {
    const {result} = renderHook(() => useOffers(data, today));
    act(() => result.current.create());
    act(() => result.current.editor!.cancel());
    expect(result.current.editor).toBeNull();
  });

  test('editor.cancel on dirty draft shows asking confirmation', () => {
    const {result} = renderHook(() => useOffers(data, today));
    act(() => result.current.create());
    act(() => result.current.editor!.change({name: 'Changed'}));
    act(() => result.current.editor!.cancel());
    expect(result.current.editor).not.toBeNull();
    expect(result.current.editor!.asking).toBe(true);
  });
});

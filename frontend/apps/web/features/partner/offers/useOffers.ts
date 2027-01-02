'use client';

import {useState} from 'react';
import {
  addDays,
  canMeet,
  checkStep,
  checkVisit,
  savingFor,
  servicesOf,
  shortDay,
  stateOf,
  STATES,
  STEPS,
  totalMinutes,
  totalPrice,
  windowLength,
} from './rules';
import type {Offer, OffersData, OfferState, Sort, Step, Visit} from './types';

export type OffersState = ReturnType<typeof useOffers>;

type Editing = {
  draft: Offer;
  original: string;
  step: Step;
  furthest: Step;
  tried: boolean;
  asking: boolean;
  visit: Visit;
};

export function useOffers(data: OffersData, today: string) {
  const [offers, setOffers] = useState(data.offers);
  const [filter, setFilter] = useState<OfferState | 'All'>('All');
  const [search, setSearch] = useState('');
  const [sort, setSort] = useState<Sort>('live');
  const [page, setPage] = useState(1);
  const [editing, setEditing] = useState<Editing | null>(null);
  const [notice, setNotice] = useState<{text: string; undo?: Offer[]} | null>(null);
  const pageSize = 9;

  const stylistName = (id: string | null) =>
    data.stylists.find((s) => s.id === id)?.name ?? 'Any stylist';

  const priceOf = (offer: Offer) => {
    const matched = servicesOf(offer, data.services);
    const regular = totalPrice(matched);
    const saving = savingFor(offer, regular);
    return {
      services: matched,
      names: matched.map((s) => s.name).join(' + '),
      minutes: totalMinutes(matched),
      regular,
      saving,
      pay: regular - saving,
    };
  };

  const problemOn = (offer: Offer, step: Step) => checkStep(offer, step, priceOf(offer).regular);

  const query = search.trim().toLowerCase();
  const rank = (o: Offer) => STATES.indexOf(stateOf(o, today));
  const sorters: Record<Sort, (a: Offer, b: Offer) => number> = {
    live: (a, b) => rank(a) - rank(b),
    ends: (a, b) => a.end.localeCompare(b.end),
    saving: (a, b) => priceOf(b).saving - priceOf(a).saving,
    name: (a, b) => a.name.localeCompare(b.name),
  };
  const shown = offers
    .filter(
      (o) =>
        (filter === 'All' || stateOf(o, today) === filter) &&
        `${o.name} ${priceOf(o).names} ${stylistName(o.stylistId)}`
          .toLowerCase()
          .includes(query),
    )
    .sort(sorters[sort]);

  const totalPages = Math.max(1, Math.ceil(shown.length / pageSize));
  const safePage = Math.min(page, totalPages);
  const paged = shown.slice((safePage - 1) * pageSize, safePage * pageSize);

  const showAll = () => {
    setFilter('All');
    setSearch('');
    setPage(1);
  };

  const open = (draft: Offer, step: Step, furthest: Step) => {
    setEditing({
      draft,
      original: JSON.stringify(draft),
      step,
      furthest,
      tried: false,
      asking: false,
      visit: {
        date: draft.start < today ? today : draft.start,
        time: draft.from,
        stylistId: draft.stylistId ?? data.stylists[0]?.id ?? '',
      },
    });
    setNotice(null);
  };

  const create = () =>
    open(
      {
        id: '',
        name: '',
        serviceIds: [],
        kind: 'percent',
        value: null,
        start: today,
        end: addDays(today, 30),
        stylistId: null,
        from: '09:00',
        until: '20:00',
        active: true,
        blocked: false,
      },
      1,
      1,
    );

  const toggle = (offer: Offer) => {
    setOffers(offers.map((o) => (o.id === offer.id ? {...o, active: !o.active} : o)));
    setNotice({
      text: offer.active
        ? 'Offer paused. New bookings pay the regular price.'
        : 'Offer turned on.',
      undo: offers,
    });
  };

  return {
    data,
    today,
    offers,
    filter,
    search,
    sort,
    shown: paged,
    totalShown: shown.length,
    page: safePage,
    totalPages,
    editing,
    notice,
    stylistName,
    priceOf,
    isEmpty: offers.length === 0,
    count: (state: OfferState | 'All') =>
      offers.filter((o) => state === 'All' || stateOf(o, today) === state).length,
    setFilter: (f: OfferState | 'All') => { setFilter(f); setPage(1); },
    setSearch: (s: string) => { setSearch(s); setPage(1); },
    setSort: (s: Sort) => { setSort(s); setPage(1); },
    setPage,
    showAll,
    create,
    toggle,
    edit: (offer: Offer) => open(offer, 4, 4),
    runAgain: (offer: Offer) => open(offer, 3, 4),
    undo: () => {
      if (!notice?.undo) return;
      setOffers(notice.undo);
      setNotice({text: 'Change undone.'});
    },
    dismiss: () => setNotice(null),
    editor: editing && buildEditor(editing),
  };

  function buildEditor(now: Editing) {
    const {draft, step, furthest, visit} = now;
    const price = priceOf(draft);
    const firstProblem = STEPS.find((n) => problemOn(draft, n)) ?? null;
    const datesReady = firstProblem === null || firstProblem === 4;
    const canOpen = (n: Step) => n <= furthest && (firstProblem === null || n <= firstProblem);
    const windowMinutes = windowLength(draft);
    const rival = datesReady
      ? offers
          .filter(
            (o) =>
              o.id !== draft.id &&
              ['Live', 'Scheduled'].includes(stateOf(o, today)) &&
              canMeet(draft, o),
          )
          .sort((a, b) => priceOf(b).saving - priceOf(a).saving)[0]
      : undefined;
    const goTo = (n: Step) => canOpen(n) && setEditing({...now, step: n, tried: false});
    const close = () => setEditing(null);
    const cancel = () =>
      JSON.stringify(draft) === now.original ? close() : setEditing({...now, asking: true});

    return {
      draft,
      step,
      visit,
      price,
      goTo,
      cancel,
      canOpen,
      asking: now.asking,
      isNew: draft.id === '',
      discountReady: !problemOn(draft, 2) && draft.serviceIds.length > 0,
      isDone: (n: Step) => n !== step && n <= furthest && (firstProblem === null || n < firstProblem),
      problem: now.tried ? problemOn(draft, step) : null,
      warning: problemOn(draft, 3)
        ? null
        : draft.end < today
          ? 'These dates are over, so the offer won\'t go live.'
          : windowMinutes < price.minutes
            ? `These services take ${price.minutes} min, but the offer hours last ${windowMinutes} min. No booking can use it.`
            : null,
      rivalNote: !rival
        ? null
        : priceOf(rival).saving > price.saving
          ? `"${rival.name}" saves more on the same booking, so customers will get that one instead.`
          : `"${rival.name}" can match the same booking. Customers get only one offer, the one that saves the most.`,
      windowMinutes,
      canTest: datesReady && furthest >= 3,
      visitProblem: checkVisit(draft, visit, price.minutes, stylistName(draft.stylistId)),
      setVisit: (change: Partial<Visit>) => setEditing({...now, visit: {...visit, ...change}}),
      change: (change: Partial<Offer>) =>
        setEditing({
          ...now,
          draft: {...draft, ...change},
          tried: false,
          visit: {
            date: change.start || visit.date,
            time: change.from || visit.time,
            stylistId: change.stylistId || visit.stylistId,
          },
        }),
      next: () => {
        if (problemOn(draft, step)) return setEditing({...now, tried: true});
        const following = STEPS[step];
        if (following)
          setEditing({
            ...now,
            step: following,
            furthest: following > furthest ? following : furthest,
            tried: false,
          });
      },
      back: () => {
        const previous = STEPS[step - 2];
        if (previous) setEditing({...now, step: previous, tried: false});
        else cancel();
      },
      stay: () => setEditing({...now, asking: false}),
      discard: close,
      save: (active: boolean) => {
        if (firstProblem) return setEditing({...now, step: firstProblem, tried: true});
        const offer: Offer = {
          ...draft,
          name: draft.name.trim(),
          active,
          id: draft.id || crypto.randomUUID(),
        };
        const state = stateOf(offer, today);
        setOffers(
          draft.id ? offers.map((o) => (o.id === draft.id ? offer : o)) : [offer, ...offers],
        );
        setNotice({
          text:
            state === 'Live'
              ? 'Offer is live.'
              : state === 'Scheduled'
                ? `Offer starts on ${shortDay(offer.start)}.`
                : 'Offer saved.',
          undo: offers,
        });
        showAll();
        close();
      },
    };
  }
}

export type OfferEditorState = NonNullable<OffersState['editor']>;

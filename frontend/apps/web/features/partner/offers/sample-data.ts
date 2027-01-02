import type {Offer, OffersData, OfferService} from './types';

const services: OfferService[] = [
  {id: 'classic-haircut', name: 'Classic Haircut', minutes: 30, price: 200},
  {id: 'beard-trim', name: 'Beard Trim', minutes: 20, price: 100},
  {id: 'hair-spa', name: 'Hair Spa', minutes: 60, price: 650},
];

const stylists = [
  {id: 'arun', name: 'Arun'},
  {id: 'ravi', name: 'Ravi'},
];

const base = {stylistId: null, from: '09:00', until: '20:00', active: true, blocked: false};

const offers: Offer[] = [
  {...base, id: 'fresh-cut', name: 'Fresh Cut Special', serviceIds: ['classic-haircut'], kind: 'percent' as const, value: 20, start: '2026-12-29', end: '2027-01-28'},
  {...base, id: 'spa-launch', name: 'New Year Spa Launch', serviceIds: ['hair-spa'], kind: 'set-price' as const, value: 499, start: '2027-01-10', end: '2027-01-31', stylistId: 'arun'},
  {...base, id: 'beard-deal', name: 'Afternoon Beard Deal', serviceIds: ['beard-trim'], kind: 'amount' as const, value: 20, start: '2026-12-15', end: '2027-01-15', from: '14:00', until: '17:00', active: false},
  {...base, id: 'christmas-cut', name: 'Christmas Cut', serviceIds: ['classic-haircut', 'beard-trim'], kind: 'amount' as const, value: 50, start: '2026-12-20', end: '2026-12-31'},
  {...base, id: 'ravi-combo', name: 'Ravi Combo', serviceIds: ['classic-haircut', 'hair-spa'], kind: 'percent' as const, value: 15, start: '2026-12-25', end: '2027-01-25', stylistId: 'ravi', blocked: true},
];

export const SAMPLE_OFFERS: OffersData = {stylists, services, offers};

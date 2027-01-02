import {z} from 'zod';

export const offerKindSchema = z.enum(['percent', 'amount', 'set-price']);
export type OfferKind = z.infer<typeof offerKindSchema>;

export const offerSchema = z.object({
  id: z.string(),
  name: z.string(),
  serviceIds: z.array(z.string()),
  kind: offerKindSchema,
  value: z.number().nullable(),
  start: z.string(),
  end: z.string(),
  stylistId: z.string().nullable(),
  from: z.string(),
  until: z.string(),
  active: z.boolean(),
  blocked: z.boolean(),
});
export type Offer = z.infer<typeof offerSchema>;

export type OfferService = {id: string; name: string; minutes: number; price: number};
export type OfferState = 'Live' | 'Scheduled' | 'Paused' | 'Ended' | 'Blocked';
export type OffersData = {stylists: {id: string; name: string}[]; services: OfferService[]; offers: Offer[]};
export type Visit = {date: string; time: string; stylistId: string};
export type Step = 1 | 2 | 3 | 4;
export type Sort = 'live' | 'ends' | 'saving' | 'name';

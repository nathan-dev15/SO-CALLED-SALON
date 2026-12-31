import {z} from 'zod';
import {indiaToday} from './date';
export const id=z.string().min(1).max(128);
export const selection=z.object({salon_id:id,service_ids:z.array(id).min(1).max(20).refine(x=>new Set(x).size===x.length),stylist_id:id.optional(),date:z.iso.date().refine(date=>date>=indiaToday())});
/** The dates the server offers for a choice of services and stylist. `next_opening` is null when booking is open 60 days ahead. */
export const datesRequest=selection.omit({date:true}).extend({reschedule_id:id.optional()});
export const dateList=z.object({dates:z.array(z.iso.date()).max(62),open_until:z.iso.date(),next_opening:z.iso.date().nullable()});
export const slot=z.object({id,start:z.iso.datetime({offset:true}),end:z.iso.datetime({offset:true})});
/** The backend sends booked services as plain names (`AppointmentResponse.services: list[str] | None`), not objects with an id/price. */
/** `total` is a pydantic `Decimal`, which FastAPI serialises as a JSON string (e.g. `"300.00"`), not a number. */
const money=z.coerce.number().nonnegative();
/** A declared-but-unset backend field (`x: T | None = None`) is sent as JSON `null`, not omitted; `.optional()` alone rejects that. */
const optionalString=z.string().nullish();
const optionalServices=z.array(z.string()).nullish();
export const hold=z.object({id,expires_at:z.iso.datetime({offset:true}),total:money,currency:z.literal('INR'),stylist_name:optionalString,services:optionalServices});
/** Availability and hold calls also carry the appointment being moved, so its own time is not shown as taken (M2). */
export const availabilityRequest=selection.extend({reschedule_id:id.optional()});
export const appointment=z.object({id,salon_id:id,salon_name:z.string(),start:z.iso.datetime({offset:true}),status:z.string(),total:money,can_cancel:z.boolean(),can_reschedule:z.boolean(),end:z.iso.datetime({offset:true}).optional(),stylist_id:id.optional(),stylist_name:optionalString,services:optionalServices});
export const profile=z.object({name:z.string().min(1).max(120),email:z.email(),phone:z.string().max(30)});
export type DatesRequest=z.infer<typeof datesRequest>;export type DateList=z.infer<typeof dateList>;export type Selection=z.infer<typeof selection>;export type Slot=z.infer<typeof slot>;export type Hold=z.infer<typeof hold>;export type Appointment=z.infer<typeof appointment>;
/** `code` and `status` come from a backend refusal; they are absent for local checks and network failures. */
export type Result<T>={ok:true;data:T}|{ok:false;error:string;code?:string;status?:number};

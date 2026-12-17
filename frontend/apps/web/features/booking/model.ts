import {z} from 'zod';
import {indiaToday} from './date';
export const id=z.string().min(1).max(128);
export const selection=z.object({salon_id:id,service_ids:z.array(id).min(1).max(20).refine(x=>new Set(x).size===x.length),stylist_id:id.optional(),date:z.iso.date().refine(date=>date>=indiaToday())});
export const slot=z.object({id,start:z.iso.datetime({offset:true}),end:z.iso.datetime({offset:true})});
export const hold=z.object({id,expires_at:z.iso.datetime({offset:true}),total:z.number().nonnegative(),currency:z.literal('INR')});
export const appointment=z.object({id,salon_id:id,salon_name:z.string(),start:z.iso.datetime({offset:true}),status:z.string(),total:z.number().nonnegative(),can_cancel:z.boolean(),can_reschedule:z.boolean()});
export const profile=z.object({name:z.string().min(1).max(120),email:z.email(),phone:z.string().max(30)});
export type Selection=z.infer<typeof selection>;export type Slot=z.infer<typeof slot>;export type Hold=z.infer<typeof hold>;export type Appointment=z.infer<typeof appointment>;
/** `code` and `status` come from a backend refusal; they are absent for local checks and network failures. */
export type Result<T>={ok:true;data:T}|{ok:false;error:string;code?:string;status?:number};

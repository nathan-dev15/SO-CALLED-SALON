'use server';
import {z} from 'zod';import {selection,availabilityRequest,datesRequest,dateList,slot,hold,appointment,id,profile} from './model';import {request} from './repository';import {revalidatePath} from 'next/cache';
const invalid={ok:false as const,error:'Invalid request.'};
const reject=(error:z.ZodError)=>error.issues.some(issue=>issue.path[0]==='date')?{ok:false as const,error:'Choose a valid date, today or later.'}:invalid;
/** A server action can be called with any argument, so anything but a form is parsed as missing input. */
const fields=(form:unknown)=>form instanceof FormData?Object.fromEntries(form):undefined;
export async function availability(input:unknown){const p=availabilityRequest.safeParse(input);return p.success?request('BOOKING_AVAILABILITY_PATH',slot.array(),p.data):reject(p.error);}
export async function availableDates(input:unknown){const p=datesRequest.safeParse(input);return p.success?request('BOOKING_AVAILABLE_DATES_PATH',dateList,p.data):invalid;}
export async function createHold(input:unknown){const p=selection.extend({slot_id:id,request_id:z.uuid(),reschedule_id:id.optional()}).safeParse(input);return p.success?request('BOOKING_HOLD_PATH',hold,p.data):reject(p.error);}
export async function confirmHold(input:unknown){const p=z.object({hold_id:id,request_id:z.uuid()}).safeParse(input);if(!p.success)return invalid;const r=await request('BOOKING_CONFIRM_PATH',appointment,p.data);if(r.ok)revalidatePath('/account/appointments');return r;}
export async function releaseHold(input:unknown){const p=id.safeParse(input);return p.success?request('BOOKING_RELEASE_PATH',z.object({released:z.boolean()}),{hold_id:p.data}):invalid;}
export async function cancelAppointment(input:unknown){const p=id.safeParse(input);if(!p.success)return invalid;const r=await request('BOOKING_CANCEL_PATH',appointment,{appointment_id:p.data});if(r.ok)revalidatePath('/account/appointments');return r;}
export async function updateProfile(_prev:string,form:FormData){const p=profile.safeParse(fields(form));if(!p.success)return 'Check profile fields.';const r=await request('CUSTOMER_PROFILE_PATH',profile,p.data,'PATCH');return r.ok?'Profile updated.':r.error;}
export async function registerCustomer(_prev:string,form:FormData){const p=profile.extend({password:z.string().min(12).max(128)}).safeParse(fields(form));if(!p.success)return 'Check fields; password must contain at least 12 characters.';const r=await request('CUSTOMER_REGISTER_PATH',z.object({accepted:z.literal(true)}),p.data,'POST',true);return r.ok?'Registration accepted. Follow any verification instructions from the service.':r.error;}

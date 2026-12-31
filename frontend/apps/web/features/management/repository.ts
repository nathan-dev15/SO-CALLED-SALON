import 'server-only';
import {cookies} from 'next/headers';import {notFound,redirect} from 'next/navigation';import {z} from 'zod';import {backend} from '../../lib/backend';import {actsAs,cookieName,getSession} from '../../lib/session';import {moduleFor,type Module} from './config';import {adaptOwnerResponse} from './adapt';import {adaptStylistResponse} from './adapt-stylist';import {EDITING_OFF,EDITING_OFF_CODE} from './day-off-model';import {clashMessage} from './booking-clash';
const row=z.object({id:z.string().min(1),values:z.record(z.string(),z.union([z.string(),z.number(),z.boolean(),z.null()]))});
const event=z.object({id:z.string(),title:z.string(),start:z.iso.datetime({offset:true}),end:z.iso.datetime({offset:true}),stylist_id:z.string(),stylist_name:z.string(),status:z.string()});
const dataSchema=z.object({rows:z.array(row).optional(),metrics:z.array(z.object({label:z.string(),value:z.union([z.string(),z.number()])})).optional(),events:z.array(event).optional(),next_cursor:z.string().nullable().optional()});
// The values a screen needs from each row (BACKEND_API_DESIGN.md 7.4, 7.5). Missing text is "", never null.
function valueSchema({name,type}:{name:string;type:string}){
  if(type==='number')return z.number();
  if(type==='time')return z.string().regex(/^([01]\d|2[0-3]):[0-5]\d$/);
  if(type==='date')return z.iso.date();
  // A service saved before categories were required has none; the form then asks for one.
  if(name==='category')return z.string().nullable();
  return z.string();
}
// A response without the list its screen shows is a failed load, not an empty one.
function parseData(mod:Module,slug:string,body:unknown){
  const data=dataSchema.parse(body);
  const list=slug==='calendar'||slug==='stylist-calendar'?data.events:slug==='dashboard'?data.metrics:data.rows;
  if(!list)throw new Error('Response list missing');
  const shape:Record<string,z.ZodType>=Object.fromEntries((mod.columns??mod.fields).map(column=>[column.name,valueSchema(column)]));
  // The stylist buttons depend on it.
  if(slug==='stylists')shape.status=z.enum(['invited','active','disabled']);
  const values=z.object(shape);
  for(const {values:received} of data.rows??[])values.parse(received);
  return {...data,rows:data.rows??[],metrics:data.metrics??[],events:data.events??[]};
}
export async function authorize(role:string,slug:string,write=false){const mod=moduleFor(role,slug);const token=(await cookies()).get(cookieName)?.value;const session=token?await getSession():null;if(session?.must_change_password)redirect('/password/change');if(!mod||!token||!session||!actsAs(session.role,role)||(role==='SUPER_ADMIN'&&!session.mfa_verified)||!session.permissions.includes(write?mod.writePermission:mod.permission)||(write&&!mod.editable))notFound();return {mod,token,session};}
// The owner customer list is offset-paged by the backend (no cursor); the screen carries the offset as a cursor.
const CUSTOMERS_PAGE=50;
const offsetOf=(cursor:string)=>{try{const n=Number(Buffer.from(cursor,'base64url').toString('ascii'));return Number.isInteger(n)&&n>=0&&n<=1e9?n:0;}catch{return 0;}};
const cursorFor=(offset:number)=>Buffer.from(String(offset)).toString('base64url');

export async function readModule(role:string,slug:string,filters:Record<string,string>={}){const {mod,token}=await authorize(role,slug);
  const ownerCustomers=role==='TENANT_ADMIN'&&slug==='customers';
  let offset=0;let query=filters;
  if(ownerCustomers){offset=filters.cursor?offsetOf(filters.cursor):0;const {cursor:_drop,limit:_l,...rest}=filters;query={...rest,limit:String(CUSTOMERS_PAGE),offset:String(offset)};}
  try{const response=await backend(mod.endpoint,{method:'GET',headers:{Authorization:`Bearer ${token}`}},query);if(response.status===404&&role==='TENANT_ADMIN'&&slug==='subscriptions')return parseData(mod,slug,{rows:[]});if(!response.ok)return null;const raw=await response.json();const adapted=role==='TENANT_ADMIN'?adaptOwnerResponse(slug,raw):role==='STYLIST'?adaptStylistResponse(slug,raw):raw;const data=parseData(mod,slug,adapted);
  // A full page means there may be more; the backend sends no marker of its own here.
  if(ownerCustomers&&data)return {...data,next_cursor:data.rows.length>=CUSTOMERS_PAGE?cursorFor(offset+CUSTOMERS_PAGE):null};
  return data;}catch{return null;}}

const subscriptionState=z.object({rows:z.array(z.object({values:z.object({subscription_status:z.string()})})).min(1)});
/** True only when the backend says the owner's salon is suspended. Any failure shows no banner: it is a notice, not a gate. */
export async function salonSuspended(token:string):Promise<boolean>{try{const response=await backend('TENANT_ADMIN_SUBSCRIPTIONS_PATH',{method:'GET',headers:{Authorization:`Bearer ${token}`}});if(!response.ok)return false;const parsed=subscriptionState.safeParse(await response.json());return parsed.success&&parsed.data.rows[0].values.subscription_status==='suspended';}catch{return false;}}
/** A stylist's salon status comes with the session, so it costs no read. The backend sends it to nobody else; an owner's comes from `salonSuspended`. */
export function stylistSalonSuspended(session:{role:string;salon_status?:string|null}):boolean{return session.role==='STYLIST'&&session.salon_status==='suspended';}

// ---------------------------------------------------------------------------
// Appointment status update (owner marks completed / no_show)
// ---------------------------------------------------------------------------
const appointmentId = z.guid();

export async function updateAppointmentStatus(id: string, status: 'completed' | 'no_show'): Promise<string> {
  const {token} = await authorize('TENANT_ADMIN', 'appointments');
  if (!appointmentId.safeParse(id).success) return 'Invalid request.';
  try {
    const response = await backend(
      'TENANT_ADMIN_APPOINTMENTS_PATH',
      {method: 'PATCH', headers: {Authorization: `Bearer ${token}`, 'Content-Type': 'application/json'}, body: JSON.stringify({status})},
      {},
      `/${id}/status`,
    );
    if (response.ok) return status === 'completed' ? 'Marked as completed.' : 'Marked as no-show.';
    if (response.status === 409) return 'Cannot update: appointment not finished yet or already updated.';
    return response.status === 401 ? 'Your session has ended. Sign in again.' : 'Could not update appointment.';
  } catch {
    return 'Service unavailable.';
  }
}
const recordId=/^[A-Za-z0-9_-]{1,64}$/;
const overlap='These hours overlap hours already saved for that day.';
const conflicts:Record<string,string>={
  branches:'A branch with this name already exists.',
  services:'A service with this name already exists.',
  stylists:'This email is already in use, so the stylist was not saved.',
  holidays:'This holiday clashes with an existing holiday or with confirmed appointments on that date.',
  'working-hours':overlap,
  availability:overlap,
};
const errorBody=z.object({error:z.object({code:z.string()})});
const errorCode=(body:unknown)=>{const parsed=errorBody.safeParse(body);return parsed.success?parsed.data.error.code:undefined;};
/** Why a save was refused. The salon's hours and holidays also list the bookings in the way. */
async function refused(slug:string,response:Response){const body:unknown=await response.json().catch(()=>null);
  const clash=slug==='working-hours'||slug==='holidays'?clashMessage(body):null;
  return clash??refusal(slug,response.status,errorCode(body));}
// The message is chosen here by status and code; the backend's own text is not shown.
function refusal(slug:string,status:number,code?:string){
  if(status===409)return conflicts[slug]??'This conflicts with an existing record.';
  if(status===422)return slug==='stylists'
    ?'The server did not accept these values. To correct a stylist’s email, deactivate them and invite them at the new address.'
    :'The server did not accept these values. Check them and try again.';
  if(status===401)return 'Your session has ended. Sign in again.';
  if(status===403)return code===EDITING_OFF_CODE?EDITING_OFF:'You do not have permission to save this.';
  if(status===404)return 'This record no longer exists. Reload the page.';
  if(status===429)return 'Too many requests. Wait a moment and try again.';
  return status>=500?'Service unavailable.':'Request rejected by backend.';
}
export async function saveModule(role:string,slug:string,id:string|undefined,form:FormData){const {mod,token}=await authorize(role,slug,true);
// A screen with no fields saves through actions of its own, never through this general one.
if(!mod.fields.length)notFound();
// Server action arguments are whatever the caller sent, so the declared types are no guarantee.
if(id!==undefined&&(typeof id!=='string'||!recordId.test(id)))return 'Invalid request.';
if(mod.singleton&&id===undefined)return 'This screen has one record. Edit it instead.';
if(!(form instanceof FormData))return 'Invalid request.';
const values:Record<string,string|number>={};for(const field of mod.fields){const raw=form.get(field.name);if(typeof raw!=='string'||!raw.trim()||raw.length>500)return 'Check all fields.';
// Spread counts characters as the backend does; `length` would count an emoji twice.
if(field.maxLength&&[...raw.trim()].length>field.maxLength)return `The ${field.name} can have at most ${field.maxLength} characters.`;if(field.options&&!field.options.includes(raw))return 'Invalid choice.';if(field.type==='number'){const n=Number(raw);if(!Number.isFinite(n)||n<0||(field.name==='duration_minutes'&&(!Number.isInteger(n)||n===0)))return 'Invalid number.';values[field.name]=n;}else{if(field.type==='email'&&!z.email().safeParse(raw).success)return 'Invalid email.';if(field.type==='date'&&!z.iso.date().safeParse(raw).success)return 'Invalid date.';if(field.type==='time'&&!/^([01]\d|2[0-3]):[0-5]\d$/.test(raw))return 'Invalid time.';values[field.name]=raw.trim();}}
const {start,end}=values;if(typeof start==='string'&&typeof end==='string'&&end<=start)return 'End time must be after start time.';
try{const response=await backend(mod.endpoint,{method:id?'PATCH':'POST',headers:{Authorization:`Bearer ${token}`,'Content-Type':'application/json'},body:JSON.stringify({id,values})});return response.ok?'Saved.':await refused(slug,response);}catch{return 'Service unavailable.';}}


const stylistId = z.guid();

// Only the stylist ID comes from the caller. Each action always requires owner write access.
async function stylistAction(
  id: string,
  done: string,
  conflict: string,
  send: (endpoint: string, authorization: string) => Promise<Response>,
) {
  const {mod, token} = await authorize('TENANT_ADMIN', 'stylists', true);
  if (!stylistId.safeParse(id).success) return 'Invalid request.';
  try {
    const response = await send(mod.endpoint, `Bearer ${token}`);
    if (response.ok) return done;
    return response.status === 409 ? conflict : refusal('', response.status);
  } catch {
    return 'Service unavailable.';
  }
}

export async function deactivate(id: string) {
  return stylistAction(id, 'Stylist deactivated.', 'This stylist could not be deactivated. Reload the page.', (endpoint, Authorization) =>
    backend(endpoint, {
      method: 'PATCH',
      headers: {Authorization, 'Content-Type': 'application/json'},
      body: JSON.stringify({id, values: {status: 'disabled'}}),
    }));
}

export async function resendInvitation(id: string) {
  return stylistAction(id, 'Invitation resend requested.', 'This stylist has already accepted the invitation or is deactivated. Reload the page.', (endpoint, Authorization) =>
    backend(endpoint, {method: 'POST', headers: {Authorization}}, {}, `/${id}/invite`));
}

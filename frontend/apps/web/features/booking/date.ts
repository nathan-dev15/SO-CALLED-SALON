/** Today's calendar date in India (UTC+05:30, no daylight saving) as YYYY-MM-DD. */
export function indiaToday(){return new Date(Date.now()+330*60_000).toISOString().slice(0,10);}

/** "25 Dec 2026, 10:30 am" for an instant, in India time. Callers add "IST" where the zone should be said. */
export const formatDateTime=(iso:string)=>new Date(iso).toLocaleString('en-IN',{timeZone:'Asia/Kolkata',dateStyle:'medium',timeStyle:'short'});

// A YYYY-MM-DD date has no zone: it is read and written in UTC so the browser's own zone cannot move it a day.
const part=(date:string,options:Intl.DateTimeFormatOptions)=>new Date(`${date}T00:00:00Z`).toLocaleDateString('en-GB',{timeZone:'UTC',...options});
/** "Thu 31 Dec" */
export const formatDay=(date:string)=>`${part(date,{weekday:'short'})} ${part(date,{day:'numeric',month:'short'})}`;
/** "Monday 4 January" */
export const formatDayLong=(date:string)=>`${part(date,{weekday:'long'})} ${part(date,{day:'numeric',month:'long'})}`;

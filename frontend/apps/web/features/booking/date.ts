/** Today's calendar date in India (UTC+05:30, no daylight saving) as YYYY-MM-DD. */
export function indiaToday(){return new Date(Date.now()+330*60_000).toISOString().slice(0,10);}

/** "25 Dec 2026, 10:30 am" for an instant, in India time. Callers add "IST" where the zone should be said. */
export const formatDateTime=(iso:string)=>new Date(iso).toLocaleString('en-IN',{timeZone:'Asia/Kolkata',dateStyle:'medium',timeStyle:'short'});

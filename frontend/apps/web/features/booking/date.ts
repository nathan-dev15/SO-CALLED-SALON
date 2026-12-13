/** Today's calendar date in India (UTC+05:30, no daylight saving) as YYYY-MM-DD. */
export function indiaToday(){return new Date(Date.now()+330*60_000).toISOString().slice(0,10);}

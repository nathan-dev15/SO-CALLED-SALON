import 'server-only';
export async function backend(endpoint:string,init:RequestInit={},query:Record<string,string>={}){
 const base=process.env.API_BASE_URL;const path=process.env[endpoint];
 if(!base||!path||!path.startsWith('/')||path.startsWith('//'))throw new Error('Backend configuration missing');
 const origin=new URL(base);const url=new URL(path,origin);if(url.origin!==origin.origin)throw new Error('Invalid API origin');
 if(process.env.NODE_ENV==='production'&&origin.protocol!=='https:')throw new Error('HTTPS required');
 for(const [key,value] of Object.entries(query))url.searchParams.set(key,value);
 return fetch(url,{...init,cache:'no-store',redirect:'error',signal:AbortSignal.timeout(10000)});
}

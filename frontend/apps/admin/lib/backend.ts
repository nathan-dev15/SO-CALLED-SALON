import 'server-only';
import {randomUUID} from 'node:crypto';
import {isIP} from 'node:net';
import {headers} from 'next/headers';
// Tells the backend who is calling (BACKEND_API_DESIGN.md 4.5). The key proves the call comes from this server.
// A browser can send any request header, so the client IP is read only from the header named in CLIENT_IP_HEADER,
// which the hosting platform's proxy must overwrite or append to. In a list, only the last entry comes from it.
async function callerHeaders(init?:HeadersInit){
 const result=new Headers(init);result.set('X-Request-ID',randomUUID());
 const key=process.env.BFF_KEY;if(key)result.set('X-BFF-Key',key);
 const source=process.env.CLIENT_IP_HEADER;
 if(source){const ip=(await headers()).get(source)?.split(',').at(-1)?.trim();if(ip&&isIP(ip))result.set('X-Client-IP',ip);}
 return result;
}
// `suffix` addresses one record under a configured path, for example `/<id>/invite`. The caller validates the id.
export async function backend(endpoint:string,init:RequestInit={},query:Record<string,string|string[]>={},suffix=''){
 const base=process.env.API_BASE_URL;const path=process.env[endpoint];
 if(!base||!path||!path.startsWith('/')||path.startsWith('//'))throw new Error('Backend configuration missing');
 const origin=new URL(base);const url=new URL(path+suffix,origin);if(url.origin!==origin.origin)throw new Error('Invalid API origin');
 if(process.env.NODE_ENV==='production'&&origin.protocol!=='https:')throw new Error('HTTPS required');
 // A list sends its key once per value: ?status=pending&status=closed
 for(const [key,value] of Object.entries(query))for(const one of [value].flat())url.searchParams.append(key,one);
 return fetch(url,{...init,headers:await callerHeaders(init.headers),cache:'no-store',redirect:'error',signal:AbortSignal.timeout(10000)});
}

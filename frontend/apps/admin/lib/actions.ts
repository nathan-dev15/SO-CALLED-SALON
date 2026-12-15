'use server';
import {cookies,headers} from 'next/headers';
import {redirect} from 'next/navigation';
import {z} from 'zod';
import {backend} from './backend';
import {cookieName,validateToken} from './session';
import {validEntry} from './entry';
const input=z.object({email:z.email().max(254),password:z.string().min(1).max(256),otp:z.string().regex(/^\d{6}$/)});
const tokenSchema=z.object({access_token:z.string().min(1).max(3800),expires_in:z.number().int().positive().max(86400)});
// SEC-13. True once the backend no longer accepts the token; 401 means it already did not.
async function revoke(token:string){try{const res=await backend('LOGOUT_ENDPOINT',{method:'POST',headers:{Authorization:`Bearer ${token}`}});return res.ok||res.status===401;}catch{return false;}}
export async function signIn(role:string,entry:string,_previous:string,form:FormData):Promise<string>{
 if(role!=='SUPER_ADMIN'||!validEntry(entry))return 'Sign in unavailable';
 if(!(form instanceof FormData))return 'Check your credentials.';
 const parsed=input.safeParse({email:form.get('email'),password:form.get('password'),otp:form.get('otp')});if(!parsed.success)return 'Check your credentials.';
 // The old token is revoked first. If that fails its cookie is kept, so that a retry can still revoke it.
 const jar=await cookies();const previous=jar.get(cookieName)?.value;
 if(previous){if(!await revoke(previous))return 'Could not end your previous session. Try again.';jar.delete(cookieName);}
 let destination='';try{
 const response=await backend('LOGIN_ENDPOINT',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({...parsed.data,role})});
 if(!response.ok)return 'Sign in failed.';
 const result=tokenSchema.safeParse(await response.json());if(!result.success)return 'Sign in unavailable.';
 const session=await validateToken(result.data.access_token);if(!session||session.role!==role||session.mfa_verified!==true)return 'Sign in failed.';
 jar.set(cookieName,result.data.access_token,{httpOnly:true,secure:process.env.NODE_ENV==='production',sameSite:'strict',path:'/',maxAge:Math.min(result.data.expires_in,3600)});
 destination='/dashboard/tenants';
 }catch{return 'Authentication service unavailable.';}
 redirect(destination);
}
export async function signOut(){const jar=await cookies();const token=jar.get(cookieName)?.value;jar.delete(cookieName);const revoked=!token||await revoke(token);redirect(revoked?'/signed-out':'/signed-out/unconfirmed');}

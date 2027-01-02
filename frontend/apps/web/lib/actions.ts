'use server';
import {cookies,headers} from 'next/headers';
import {redirect} from 'next/navigation';
import {z} from 'zod';
import {backend} from './backend';
import {cookieName,validateToken} from './session';
const input=z.object({email:z.string().trim().min(1).max(254),password:z.string().min(1).max(256),otp:z.string().max(12).optional()});
const tokenSchema=z.object({access_token:z.string().min(1).max(3800),expires_in:z.number().int().positive().max(86400)});
// SEC-13. True once the backend no longer accepts the token; 401 means it already did not.
async function revoke(token:string){try{const res=await backend('LOGOUT_ENDPOINT',{method:'POST',headers:{Authorization:`Bearer ${token}`}});return res.ok||res.status===401;}catch{return false;}}
export async function signIn(role:string,entry:string,_previous:string,form:FormData):Promise<string>{
 if(!['CUSTOMER','TENANT_ADMIN','STYLIST'].includes(role))return 'Sign in unavailable';
 if(!(form instanceof FormData))return 'Check your credentials.';
 const parsed=input.safeParse({email:form.get('email'),password:form.get('password'),otp:form.get('otp')||undefined});if(!parsed.success)return 'Check your credentials.';
 // On the owner sign-in page a value without @ is a branch's User ID.
 const as=role==='TENANT_ADMIN'&&!parsed.data.email.includes('@')?'BRANCH':role;
 if(as!=='BRANCH'&&!z.email().safeParse(parsed.data.email).success)return 'Check your credentials.';
 // The old token is revoked first. If that fails its cookie is kept, so that a retry can still revoke it.
 const jar=await cookies();const previous=jar.get(cookieName)?.value;
 if(previous){if(!await revoke(previous))return 'Could not end your previous session. Try again.';jar.delete(cookieName);}
 let destination='';try{
 const response=await backend('LOGIN_ENDPOINT',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({...parsed.data,role:as})});
 if(!response.ok)return 'Sign in failed.';
 const result=tokenSchema.safeParse(await response.json());if(!result.success)return 'Sign in unavailable.';
 const session=await validateToken(result.data.access_token);if(!session||session.role!==as)return 'Sign in failed.';
 jar.set(cookieName,result.data.access_token,{httpOnly:true,secure:process.env.NODE_ENV==='production',sameSite:'strict',path:'/',maxAge:Math.min(result.data.expires_in,3600)});
 destination=session.must_change_password?'/password/change':role==='CUSTOMER'?'/account':as==='BRANCH'?'/partner/branches':role==='TENANT_ADMIN'?'/partner/salon':'/stylist/availability';
 }catch{return 'Authentication service unavailable.';}
 redirect(destination);
}
export async function signOut(){const jar=await cookies();const token=jar.get(cookieName)?.value;jar.delete(cookieName);const revoked=!token||await revoke(token);redirect(revoked?'/':'/login/sign-out-unconfirmed');}

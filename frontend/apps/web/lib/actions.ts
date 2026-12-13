'use server';
import {cookies,headers} from 'next/headers';
import {redirect} from 'next/navigation';
import {z} from 'zod';
import {backend} from './backend';
import {cookieName,validateToken} from './session';
const input=z.object({email:z.email().max(254),password:z.string().min(1).max(256),otp:z.string().max(12).optional()});
const tokenSchema=z.object({access_token:z.string().min(1).max(3800),expires_in:z.number().int().positive().max(86400)});
export async function signIn(role:string,entry:string,_previous:string,form:FormData):Promise<string>{
 if(!['CUSTOMER','TENANT_ADMIN','STYLIST'].includes(role))return 'Sign in unavailable';
 if(!(form instanceof FormData))return 'Check your credentials.';
 const parsed=input.safeParse({email:form.get('email'),password:form.get('password'),otp:form.get('otp')||undefined});if(!parsed.success)return 'Check your credentials.';
 let destination='';try{
 const response=await backend('LOGIN_ENDPOINT',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({...parsed.data,role})});
 if(!response.ok)return 'Sign in failed.';
 const result=tokenSchema.safeParse(await response.json());if(!result.success)return 'Sign in unavailable.';
 const session=await validateToken(result.data.access_token);if(!session||session.role!==role)return 'Sign in failed.';
 (await cookies()).set(cookieName,result.data.access_token,{httpOnly:true,secure:process.env.NODE_ENV==='production',sameSite:'strict',path:'/',maxAge:Math.min(result.data.expires_in,3600)});
 destination=role==='CUSTOMER'?'/account':role==='TENANT_ADMIN'?'/partner/dashboard':'/stylist/dashboard';
 }catch{return 'Authentication service unavailable.';}
 redirect(destination);
}
export async function signOut(){const jar=await cookies();const token=jar.get(cookieName)?.value;jar.delete(cookieName);if(token){try{await backend('LOGOUT_ENDPOINT',{method:'POST',headers:{Authorization:`Bearer ${token}`}});}catch{/* Local session cleared; backend must expire tokens. */}}redirect('/');}

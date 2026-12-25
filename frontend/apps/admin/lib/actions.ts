'use server';
import {cookies,headers} from 'next/headers';
import {redirect} from 'next/navigation';
import {z} from 'zod';
import {backend} from './backend';
import {cookieName,validateToken} from './session';
import {validEntry} from './entry';
import {signInFailure,type SignInResult} from './sign-in-error';
/** A refusal the page shows with no reference and no wait: the form itself, not the backend, refused it. */
const says=(message:string):SignInResult=>({message});
const emailField=z.email().max(254);
const passwordField=z.string().min(1).max(256);
// ASCII digits only: `\d` does not match other numerals, so a code in another script is refused.
const otpField=z.string().regex(/^\d{6}$/);
/** Form values arrive as a string or a File; a File must fail the checks below, so it reads as empty. */
const text=(value:FormDataEntryValue|null)=>typeof value==='string'?value:'';
const tokenSchema=z.object({access_token:z.string().min(1).max(3800),expires_in:z.number().int().positive().max(86400)});
// SEC-13. True once the backend no longer accepts the token; 401 means it already did not.
async function revoke(token:string){try{const res=await backend('LOGOUT_ENDPOINT',{method:'POST',headers:{Authorization:`Bearer ${token}`}});return res.ok||res.status===401;}catch{return false;}}
export async function signIn(role:string,entry:string,_previous:SignInResult,form:FormData):Promise<SignInResult>{
 if(role!=='SUPER_ADMIN'||!validEntry(entry))return says('Sign in unavailable');
 if(!(form instanceof FormData))return says('Check your credentials.');
 // Each field is reported on its own, so a mistyped form says which field to fix. None of these messages
 // depends on the account: they are about the shape of what was typed, so they reveal nothing about it.
 // An authenticator app shows the code as "123 456", so whitespace a copy brings along is removed first.
 const typed={email:text(form.get('email')).trim(),password:text(form.get('password')),otp:text(form.get('otp')).replace(/\s+/g,'')};
 if(!emailField.safeParse(typed.email).success)return says('Enter the email address of your administrator account.');
 if(!passwordField.safeParse(typed.password).success)return says('Enter your password.');
 if(!otpField.safeParse(typed.otp).success)return says('Enter the 6-digit code from your authenticator app.');
 const parsed={data:typed};
 // The old token is revoked first. If that fails its cookie is kept, so that a retry can still revoke it.
 const jar=await cookies();const previous=jar.get(cookieName)?.value;
 if(previous){if(!await revoke(previous))return says('Could not end your previous session. Try again.');jar.delete(cookieName);}
 let destination='';try{
 const response=await backend('LOGIN_ENDPOINT',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({...parsed.data,role})});
 // What the backend refused and why is read from its own answer: a rate limit is not a bad password,
 // and telling an operator to check their details while the limiter is holding them off wastes their time.
 if(!response.ok)return await signInFailure(response);
 const result=tokenSchema.safeParse(await response.json());if(!result.success)return says('Sign in unavailable.');
 const session=await validateToken(result.data.access_token);if(!session||session.role!==role||session.mfa_verified!==true)return says('Sign in failed.');
 jar.set(cookieName,result.data.access_token,{httpOnly:true,secure:process.env.NODE_ENV==='production',sameSite:'strict',path:'/',maxAge:Math.min(result.data.expires_in,3600)});
 destination='/dashboard/tenants';
 }catch{return says('Cannot reach the sign-in service. Check that the API is running, then try again.');}
 redirect(destination);
}
export async function signOut(){const jar=await cookies();const token=jar.get(cookieName)?.value;jar.delete(cookieName);const revoked=!token||await revoke(token);redirect(revoked?'/signed-out':'/signed-out/unconfirmed');}

'use client';
import {useActionState,useEffect,useState,type FormEvent} from 'react';
import {signIn} from '../lib/actions';
import type {SignInResult} from '../lib/sign-in-error';
// React resets the form after its action, even on a failed sign-in. The submitted email becomes the reset value;
// the password and any code still clear.
function keepEmail(event:FormEvent<HTMLFormElement>){const email=event.currentTarget.elements.namedItem('email') as HTMLInputElement;email.defaultValue=email.value;}
const field='block w-full rounded border p-3';
/** Counts a rate limit down to zero, so the operator is not left guessing and does not retry into the lock.
 * `start` changes on each refused attempt, which restarts the count; it is undefined when nothing is waiting. */
function useCountdown(start:number|undefined){
 const [left,setLeft]=useState(start??0);
 useEffect(()=>{setLeft(start??0);if(!start)return;const id=setInterval(()=>setLeft(n=>n<=1?0:n-1),1000);return ()=>clearInterval(id);},[start]);
 return left;
}
export function LoginForm({role,entry=''}:{role:string;entry?:string}){
 const [state,action,pending]=useActionState<SignInResult,FormData>(signIn.bind(null,role,entry),{message:''});
 const waiting=useCountdown(state.retryAfter);
 return <form action={action} onSubmit={keepEmail} className="grid gap-4">
  <label>Email<input name="email" type="email" autoComplete="username" required className={field}/></label>
  <label>Password<input name="password" type="password" autoComplete="current-password" required className={field}/></label>
  {role==='SUPER_ADMIN'&&<div><label>Authenticator code<input name="otp" autoComplete="one-time-code" inputMode="numeric" required className={field} aria-describedby="otp-help"/></label>
   <span id="otp-help" className="mt-1 block text-sm text-[#4b4e46]">6 digits from your authenticator app. Each code lasts 30 seconds, so take the one showing now.</span></div>}
  {state.message&&<div role="alert" className="rounded border border-[#a3261b] bg-[#fdecea] p-3 text-[15px] text-[#8a1f16]">
   <p className="font-medium">{waiting>0?`Too many sign-in attempts. Try again in ${waiting} seconds.`:state.message}</p>
   {state.reference&&<p className="mt-1 text-[13px] text-[#8a1f16]/80">Reference: {state.reference}</p>}
  </div>}
  <button disabled={pending||waiting>0} className="rounded bg-[#d9f76e] p-3 font-bold disabled:opacity-60">{pending?'Signing in…':waiting>0?`Wait ${waiting}s`:'Sign in'}</button>
 </form>;
}

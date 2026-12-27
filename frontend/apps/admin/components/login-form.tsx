'use client';
import {useActionState,useEffect,useState,type FormEvent} from 'react';
import {signIn} from '../lib/actions';
import type {SignInResult} from '../lib/sign-in-error';
import styles from './login-form.module.css';

// React resets the form after its action, even on a failed sign-in. The submitted email becomes the reset value;
// the password and any code still clear.
function keepEmail(form:HTMLFormElement){const email=form.elements.namedItem('email') as HTMLInputElement;email.defaultValue=email.value;}

/** Counts a rate limit down to zero, so the operator is not left guessing and does not retry into the lock.
 * `start` changes on each refused attempt, which restarts the count; it is undefined when nothing is waiting. */
function useCountdown(start:number|undefined){
 const [left,setLeft]=useState(start??0);
 useEffect(()=>{setLeft(start??0);if(!start)return;const id=setInterval(()=>setLeft(n=>n<=1?0:n-1),1000);return ()=>clearInterval(id);},[start]);
 return left;
}

/** Two steps on screen, one request to the server: the email and password stay in the form, hidden, while
 * the code is typed. Nothing is checked until both are sent, so step one never says whether a password is right. */
export function LoginForm({role,entry=''}:{role:string;entry?:string}){
 const [state,action,pending]=useActionState<SignInResult,FormData>(signIn.bind(null,role,entry),{message:''});
 const waiting=useCountdown(state.retryAfter);
 const [step,setStep]=useState<'password'|'code'>('password');
 const [shown,setShown]=useState(false);
 const code=step==='code';
 // A refused attempt clears the password, so the operator starts again from step one.
 useEffect(()=>{if(state.message)setStep('password');},[state]);
 function submit(event:FormEvent<HTMLFormElement>){
  if(!code){event.preventDefault();setShown(false);setStep('code');return;}
  keepEmail(event.currentTarget);
 }
 return <section className={styles.card}>
  <ol className={styles.steps} aria-label="Sign-in steps">
   <li aria-current={code?undefined:'step'} data-done={code?'':undefined}>1. Password</li>
   <li aria-current={code?'step':undefined}>2. Security code</li>
  </ol>
  <div className={styles.body}>
   <p className={styles.badge}><svg className={styles.icon} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinejoin="round" aria-hidden="true"><path d="m12 3 9 4v6c0 4-9 8-9 8s-9-4-9-8V7z"/><path d="m8 12 3 3 5-6"/></svg>Super Admin login</p>
   <h1 className={styles.title}>{code?'Multi-factor verification':'Super Admin'}</h1>
   <p className={styles.lead}>{code?'Enter the six-digit code from your authenticator app.':'Authorised SO-CALLED platform staff only.'}</p>
   <form action={action} onSubmit={submit} className={styles.form}>
    {state.message&&<div role="alert" className={styles.alert}>
     <p>{waiting>0?`Too many sign-in attempts. Try again in ${waiting} seconds.`:state.message}</p>
     {state.reference&&<p className={styles.reference}>Reference: {state.reference}</p>}
    </div>}
    <div className={styles.fields} hidden={code}>
     <div className={styles.field}><label htmlFor="sign-in-email">Email</label>
      <input id="sign-in-email" name="email" type="email" autoComplete="username" required className={styles.input}/></div>
     <div className={styles.field}><label htmlFor="sign-in-password">Password</label>
      <div className={styles.password}>
       <input id="sign-in-password" name="password" type={shown?'text':'password'} autoComplete="current-password" required className={styles.input}/>
       <button type="button" className={styles.show} aria-label={shown?'Hide password':'Show password'} onClick={()=>setShown(v=>!v)}>{shown?'Hide':'Show'}</button>
      </div></div>
    </div>
    {code&&<div className={styles.field}><label htmlFor="sign-in-otp">Authenticator code</label>
     <input id="sign-in-otp" name="otp" autoComplete="one-time-code" inputMode="numeric" maxLength={6} required autoFocus className={`${styles.input} ${styles.code}`} aria-describedby="otp-help"/>
     <span id="otp-help" className={styles.help}>Each code lasts 30 seconds, so take the one showing now.</span></div>}
    <button type="submit" disabled={pending||waiting>0} className={styles.submit}>{pending?'Signing in…':waiting>0?`Wait ${waiting}s`:code?'Sign in':'Continue to security code'}</button>
    {code&&!pending&&<button type="button" className={styles.back} onClick={()=>setStep('password')}>Change email or password</button>}
   </form>
  </div>
 </section>;
}

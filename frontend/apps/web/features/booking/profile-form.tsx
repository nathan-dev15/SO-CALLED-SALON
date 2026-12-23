'use client';
import {startTransition,useActionState,useEffect,useRef,type FormEvent} from 'react';
import {updateProfile,registerCustomer} from './actions';
/** The message registerCustomer returns on success. */
const ACCEPTED='Registration accepted. Follow any verification instructions from the service.';
export function ProfileForm({register=false,values}:{register?:boolean;values?:{name:string;email:string;phone:string}}){
  const [message,action,pending]=useActionState(register?registerCustomer:updateProfile,'');
  const formRef=useRef<HTMLFormElement>(null);
  const passwordRef=useRef<HTMLInputElement>(null);
  // React resets a form after its `action` runs, even when the save failed. Submitting from onSubmit avoids
  // that; `action` stays so the form still posts before hydration.
  const send=(event:FormEvent<HTMLFormElement>)=>{event.preventDefault();const data=new FormData(event.currentTarget);startTransition(()=>action(data));};
  // The password is cleared after every reply. The other fields are emptied only by an accepted registration.
  useEffect(()=>{if(pending||!message)return;if(message===ACCEPTED)formRef.current?.reset();else if(passwordRef.current)passwordRef.current.value='';},[pending,message]);
  return <form ref={formRef} action={action} onSubmit={send} className="grid max-w-md gap-4 rounded-xl border bg-white p-6">{(['name','email','phone'] as const).map(key=>{const locked=key==='email'&&!register;return <div key={key}><label className="capitalize">{key}<input className={`block w-full rounded border p-2${locked?' bg-neutral-100 text-neutral-700':''}`} name={key} type={key==='email'?'email':key==='phone'?'tel':'text'} autoComplete={key==='phone'?'tel':key} defaultValue={values?.[key]} required={key!=='phone'} readOnly={locked} aria-describedby={locked?'email-note':undefined}/></label>{locked&&<p id="email-note" className="text-sm">Your email address cannot be changed.</p>}</div>})}{register&&<label>Password<input ref={passwordRef} className="block w-full rounded border p-2" type="password" name="password" minLength={12} maxLength={128} autoComplete="new-password" required/></label>}<button disabled={pending} className="rounded-xl bg-[#d9f76e] p-3 font-bold">{register?'Register':'Save profile'}</button><p role="status">{message}</p></form>}

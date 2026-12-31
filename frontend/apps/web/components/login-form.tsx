'use client';
import Link from 'next/link';
import {useActionState,type FormEvent} from 'react';
import {signIn} from '../lib/actions';
// React resets the form after its action, even on a failed sign-in. The submitted email becomes the reset value;
// the password and any code still clear.
function keepEmail(event:FormEvent<HTMLFormElement>){const email=event.currentTarget.elements.namedItem('email') as HTMLInputElement;email.defaultValue=email.value;}
export function LoginForm({role,entry=''}:{role:string;entry?:string}){const owner=role==='TENANT_ADMIN';const [error,action,pending]=useActionState(signIn.bind(null,role,entry),'');return <form action={action} onSubmit={keepEmail} className="grid gap-4"><label>{owner?'Email or User ID':'Email'}<input name="email" type={owner?'text':'email'} autoCapitalize="none" spellCheck={false} autoComplete="username" required className="block w-full rounded border p-3"/></label><label>Password<input name="password" type="password" autoComplete="current-password" required className="block w-full rounded border p-3"/></label>{role==='SUPER_ADMIN'&&<label>Authenticator code<input name="otp" autoComplete="one-time-code" inputMode="numeric" required className="block w-full rounded border p-3"/></label>}<p role="alert">{error}</p><button disabled={pending} className="rounded bg-[#d9f76e] p-3 font-bold">{pending?'Signing in…':'Sign in'}</button><Link className="tap underline" href="/password/forgot">Forgot password?</Link></form>}

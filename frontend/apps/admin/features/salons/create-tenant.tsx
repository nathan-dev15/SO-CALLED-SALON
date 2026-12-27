'use client';
import Link from 'next/link';
import {startTransition, useActionState, useEffect, useRef, useState, type FormEvent, type ReactNode} from 'react';
import {AccessCard} from './access-card';
import {createSalon, type SalonResult} from './actions';
import {EmailVerify} from './email-verify';
import {PHONE_PREFIX} from './phone';

const initial: SalonResult = {ok: false, message: ''};
const input = 'w-full min-h-11 rounded-xl border border-[color:var(--line)] bg-[color:var(--white)] px-3 font-normal';

export type PlanOption = {id: string; label: string};

/** The new-tenant screen: the shop on one side, its owner on the other. The owner's email is proven with a code,
    and the server makes a temporary password, so none is asked for here. */
export function CreateTenant({plans, categories}: {plans: PlanOption[] | null; categories: PlanOption[] | null}) {
  const [result, submit, pending] = useActionState(createSalon, initial);
  const form = useRef<HTMLFormElement>(null);
  // Submitting from onSubmit keeps what was typed when the save fails; `action` covers a post before hydration.
  const save = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    startTransition(() => submit(data));
  };
  const [codeId, setCodeId] = useState('');
  // A new number draws the email block afresh for the next tenant.
  const [round, setRound] = useState(0);
  useEffect(() => {
    if (!pending && result.ok) {
      form.current?.reset();
      setCodeId('');
      setRound((n) => n + 1);
    }
  }, [pending, result]);

  return (
    <div className="grid max-w-6xl gap-5">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <p className="ui-eyebrow ui-muted">SO-CALLED / Platform</p>
          <h1 className="ui-display text-4xl font-extrabold tracking-tight max-md:text-3xl">Create tenant</h1>
          <p className="mt-2 text-[color:var(--muted)]">Shop details, owner account and subscription.</p>
        </div>
        <Link className="ui-btn ui-btn-outline" href="/dashboard/tenants"><span aria-hidden="true">← </span>Back to tenants</Link>
      </div>
      {result.access && <AccessCard access={result.access} />}
      <form ref={form} action={submit} onSubmit={save} aria-label="Create tenant" className="grid gap-4">
        <div className="grid items-stretch gap-4 lg:grid-cols-2">
          <Card title="Shop address">
            <Field label="Shop name"><input name="name" required maxLength={120} className={input} /></Field>
            <Field label="Category">
              <select name="category_id" required defaultValue="" className={input}>
                <option value="" disabled>Choose a category</option>
                {categories?.map((category) => <option key={category.id} value={category.id}>{category.label}</option>)}
              </select>
            </Field>
            {categories === null && <p role="alert" className="ui-field-error">Categories could not be loaded. Reload the page.</p>}
            {categories?.length === 0 && <p className="ui-muted">There are no active categories yet. <Link className="underline" href="/dashboard/tenant-categories">Add a category</Link></p>}
            <Field label="Street / building address"><input name="address" maxLength={500} autoComplete="off" className={input} /></Field>
            <Field label="Locality"><input name="area" required maxLength={200} className={input} /></Field>
            <Field label="City"><input name="city" required maxLength={200} defaultValue="Chennai" className={input} /></Field>
            <Field label="State"><input name="state" maxLength={500} defaultValue="Tamil Nadu" className={input} /></Field>
            <Field label="PIN code"><input name="postal_code" inputMode="numeric" pattern="[1-9][0-9]{5}" maxLength={6} data-error="Enter a 6-digit PIN code." className={input} /></Field>
            <Field label="Shop phone" hint="Shown on the salon's public page."><input name="phone" type="tel" maxLength={30} defaultValue={PHONE_PREFIX} className={input} /></Field>
          </Card>
          <Card title="Owner account">
            <EmailVerify key={round} onVerified={setCodeId} />
            <input type="hidden" name="email_code_id" value={codeId} readOnly />
            <Field label="Subscription plan">
              <select name="plan_id" defaultValue="" className={input}>
                <option value="">No plan yet (trial)</option>
                {plans?.map((plan) => <option key={plan.id} value={plan.id}>{plan.label}</option>)}
              </select>
            </Field>
            {plans === null && <p role="alert" className="ui-field-error">Plans could not be loaded. Reload the page, or give the salon a plan later.</p>}
            {plans?.length === 0 && <p className="ui-muted">There are no active plans yet. <Link className="underline" href="/dashboard/plans">Add a subscription plan</Link></p>}
            <Field label="Tenant status" hint="Active salons are listed to the public at once.">
              <select name="status" defaultValue="pending" className={input}>
                <option value="pending">Pending</option>
                <option value="approved">Active</option>
              </select>
            </Field>
          </Card>
        </div>
        <p role="status" className={result.message ? `rounded-xl p-3 text-sm ${result.ok ? 'bg-[color:var(--tone-ok-bg)] text-[color:var(--tone-ok-fg)]' : 'bg-[color:var(--tone-bad-bg)] text-[color:var(--tone-bad-fg)]'}` : undefined}>{result.message}</p>
        {!codeId && <p className="ui-muted">Verify the owner email to save.</p>}
        <button disabled={pending || !codeId} className="ui-btn ui-btn-primary w-full">{pending ? 'Saving…' : 'Save tenant'}</button>
      </form>
    </div>
  );
}

function Card({title, children}: {title: string; children: ReactNode}) {
  return (
    <fieldset className="ui-card grid content-start gap-3">
      <legend className="ui-sr-only">{title}</legend>
      <h2 aria-hidden="true" className="ui-display text-xl font-bold">{title}</h2>
      {children}
    </fieldset>
  );
}

/** The hint sits outside the label, so the control's name stays the label alone. */
function Field({label, hint, children}: {label: string; hint?: string; children: ReactNode}) {
  return (
    <div className="grid gap-1">
      <label className="grid gap-1 text-sm font-bold">{label}{children}</label>
      {hint && <p className="ui-muted">{hint}</p>}
    </div>
  );
}

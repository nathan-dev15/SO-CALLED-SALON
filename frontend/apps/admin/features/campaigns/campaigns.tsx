'use client';
import Link from 'next/link';
import {startTransition, useActionState, useState, type FormEvent} from 'react';
import {ConfirmAction, Drawer, istDate, money, type ActionResult} from '@salon/ui';
import listStyles from '@salon/ui/list.module.css';
import {ListView, type Column} from '../list/list-view';
import type {Item, ListQuery, ListResult} from '../list/query';
import {deleteDraft, saveDraft} from './actions';
import styles from './campaigns.module.css';
import {CAMPAIGNS, KIND_LABELS, type Kind} from './query';

const initial: ActionResult = {ok: false, message: ''};
const str = (item: Item | null | undefined, key: string) => String(item?.values[key] ?? '');

const COLUMNS: Column[] = [
  {sort: 'name', label: 'Draft', className: listStyles.colName},
  {sort: 'kind', label: 'Type', className: listStyles.colStatus},
  {label: 'Configuration', className: listStyles.colWide},
  {label: 'Actions'},
];

const NEW_TITLES: Record<Kind, string> = {referral: 'Referral settings', sponsored: 'New sponsored listing', package: 'New service package'};

function summary(item: Item) {
  const v = (key: string) => str(item, key);
  if (v('kind') === 'referral') return `Referrer ${v('referrer_points')} points · Friend ${v('friend_points')} points · Invite limit ${v('invite_limit')}`;
  if (v('kind') === 'sponsored') return `${v('placement_note')} · ${istDate(v('starts_on'))} to ${istDate(v('ends_on'))}`;
  return `${v('visits')} visits · ${money(Number(v('price')))} · ${v('services')}`;
}

type Props = {query: ListQuery; result: ListResult; referral: Item | null; canWrite: boolean};

export function CampaignsView({query, result, referral, canWrite}: Props) {
  return (
    <>
      <section className={styles.referral} aria-labelledby="refer-and-earn">
        <div className={styles.referralHead}>
          <div>
            <p className={styles.kicker}>Referral policy</p>
            <h2 id="refer-and-earn">Refer &amp; earn campaign</h2>
          </div>
          <span className={styles.badge}>Draft / inactive</span>
        </div>
        <p className={styles.lead}>Reward after the referred customer completes a verified first booking.</p>
        <dl className={styles.stats}>
          {[['Referrer points', 'referrer_points'], ['Friend points', 'friend_points'], ['Invite limit', 'invite_limit']].map(([label, key]) => (
            <div key={key}>
              <dt>{label}</dt>
              <dd>{str(referral, key!) || 'Not set'}</dd>
            </div>
          ))}
        </dl>
        <div className={styles.referralFoot}>
          <p>Reward grant and link issuance require production identity, abuse prevention, and transaction validation.</p>
          {canWrite && <DraftDialog kind="referral" draft={referral} label="Edit referral settings" className={styles.action} />}
        </div>
      </section>

      <h2 className={styles.sectionTitle}>Start a new draft</h2>
      <ul className={styles.cards}>
        <li className={styles.card}>
          <h3>Sponsored listings</h3>
          <p>Clearly labelled placements, separate from fair organic rotation. Paid campaigns disabled.</p>
          {canWrite && <DraftDialog kind="sponsored" label="Configure draft" name="Configure draft: Sponsored listings" className={styles.action} />}
        </li>
        <li className={styles.card}>
          <h3>Service packages</h3>
          <p>Multi-visit packages; purchases and entitlement redemption disabled in pilot.</p>
          {canWrite && <DraftDialog kind="package" label="Create package draft" className={styles.action} />}
        </li>
        <li className={styles.card}>
          <h3>Last-minute deals</h3>
          <p>Uses the existing service offer rules.</p>
          <Link href="/dashboard/salon-offers" className={styles.link}>Manage service offers</Link>
        </li>
      </ul>

      <h2 className={styles.sectionTitle}>Saved drafts</h2>
      <ListView config={CAMPAIGNS} query={query} result={result} columns={canWrite ? COLUMNS : COLUMNS.slice(0, -1)}
        empty={{title: 'No drafts yet.', body: 'Start one from the cards above.'}}
        row={(item: Item) => <Row key={item.id} item={item} canWrite={canWrite} />} />
    </>
  );
}

function Row({item, canWrite}: {item: Item; canWrite: boolean}) {
  const name = str(item, 'name');
  const kind = str(item, 'kind') as Kind;
  return (
    <tr>
      <th scope="row"><strong>{name}</strong></th>
      <td>{KIND_LABELS[kind] ?? kind}</td>
      <td className={styles.config}>{summary(item)}</td>
      {canWrite && (
        <td>
          <div className={listStyles.actions}>
            <DraftDialog kind={kind} draft={item} label="Edit" name={`Edit ${name}`} className={listStyles.outline} />
            <ConfirmAction label="Delete" question={`Delete the draft ${name}?`} confirmLabel="Yes, delete" formLabel={`Confirm delete ${name}`} action={deleteDraft.bind(null, item.id)} />
          </div>
        </td>
      )}
    </tr>
  );
}

/** A button and the pop-up it opens: a new draft of `kind` without `draft`, otherwise that draft. */
function DraftDialog({kind, draft, label, name, className}: {kind: Kind; draft?: Item | null; label: string; name?: string; className?: string | undefined}) {
  const [open, setOpen] = useState(false);
  const title = kind === 'referral' ? NEW_TITLES.referral : draft ? `Edit ${str(draft, 'name')}` : NEW_TITLES[kind];
  return (
    <>
      <button type="button" className={className} aria-label={name} onClick={() => setOpen(true)}>{label}</button>
      <Drawer className="ui-modal" open={open} title={title} onClose={() => setOpen(false)}>
        <DraftForm kind={kind} draft={draft} title={title} onCancel={() => setOpen(false)} />
      </Drawer>
    </>
  );
}

function DraftForm({kind, draft, title, onCancel}: {kind: Kind; draft: Item | null | undefined; title: string; onCancel: () => void}) {
  const [result, submit, pending] = useActionState(saveDraft.bind(null, kind, draft?.id), initial);
  // Submitting from onSubmit keeps the typed values when a save fails.
  const save = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    startTransition(() => submit(data));
  };
  // A new draft that was saved stays on screen with its message; a second press would add it again.
  const added = !draft && result.ok;
  const field = (key: string, label: string, props: React.InputHTMLAttributes<HTMLInputElement>) => (
    <label className="grid gap-1 text-sm">{label}<input name={key} required defaultValue={str(draft, key)} className="ui-chip" {...props} /></label>
  );
  const points = {type: 'number', min: 0, max: 1_000_000, step: 1};
  return (
    <form action={submit} onSubmit={save} aria-label={title} className="grid gap-3">
      {kind === 'referral' && (
        <>
          {field('referrer_points', 'Referrer points', points)}
          {field('friend_points', 'Friend points', points)}
          {field('invite_limit', 'Invite limit', {type: 'number', min: 1, max: 10_000, step: 1})}
        </>
      )}
      {kind !== 'referral' && field('name', 'Name', {maxLength: 120})}
      {kind === 'sponsored' && (
        <>
          {field('placement_note', 'Placement note', {maxLength: 500})}
          {field('starts_on', 'Start date', {type: 'date'})}
          {field('ends_on', 'End date', {type: 'date'})}
        </>
      )}
      {kind === 'package' && (
        <>
          <label className="grid gap-1 text-sm">Services<textarea name="services" required maxLength={500} rows={3} defaultValue={str(draft, 'services')} className="ui-chip" /></label>
          {field('visits', 'Visits', {type: 'number', min: 2, max: 1000, step: 1})}
          {field('price', 'Total price (₹)', {type: 'number', min: 0.01, step: 0.01})}
        </>
      )}
      <div className={styles.dialogButtons}>
        <button type="button" className="ui-btn ui-btn-outline" onClick={onCancel}>{added ? 'Close' : 'Cancel'}</button>
        <button disabled={pending || added} className="ui-btn ui-btn-primary">{pending ? 'Saving…' : 'Save draft'}</button>
      </div>
      <p role="status">{result.message}</p>
    </form>
  );
}

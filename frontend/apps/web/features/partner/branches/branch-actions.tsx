'use client';
import {useRef, useState, useTransition} from 'react';
import {ConfirmAction, type ActionResult} from '@salon/ui/confirm';
import {Drawer} from '@salon/ui/drawer';
import {Skeleton} from '@salon/ui/skeleton';
import {branchStylists, deleteBranch, type BranchStylist} from './actions';
import {BranchAvatar} from './branch-avatar';
import {BranchForm} from './branch-form';
import type {Branch} from './model';
import styles from './branches.module.css';

/** The Add button and its panel. */
export function AddBranch() {
  const [open, setOpen] = useState(false);
  const [done, setDone] = useState('');
  return (
    <div className={styles.add}>
      <button type="button" className="ui-btn ui-btn-primary" onClick={() => {setDone(''); setOpen(true);}}>Add branch</button>
      <p role="status" className={styles.success}>{done}</p>
      <Drawer open={open} title="Add branch" onClose={() => setOpen(false)}>
        <BranchForm onSaved={(message) => {setDone(message); setOpen(false);}} />
      </Drawer>
    </div>
  );
}

const STATUS: Record<string, string> = {invited: 'Invited', active: 'Active', disabled: 'Deactivated'};

function Details({branch, stylists}: {branch: Branch; stylists: BranchStylist[] | null | undefined}) {
  const v = branch.values;
  const facts: [string, string][] = [
    ['User ID', v.login_id || 'No sign-in yet'],
    ['Address', [v.address, v.city, v.state, v.postal_code].filter(Boolean).join(', ') || '—'],
    ['Phone', v.phone || '—'],
    ['Status', v.status === 'active' ? 'Active' : 'Inactive'],
  ];
  return (
    <div className={`grid gap-4 ${styles.details}`}>
      <div className={styles.identity}><BranchAvatar id={branch.id} name={v.name} logo={v.logo_upload_id} /><strong>{v.name}</strong></div>
      <dl className={styles.facts}>{facts.map(([term, value]) => <div key={term}><dt>{term}</dt><dd>{value}</dd></div>)}</dl>
      <h3 className="ui-display text-base font-bold">Stylists</h3>
      {stylists === undefined ? <Skeleton label="Loading stylists…" />
        : stylists === null ? <p role="alert">The stylists could not be loaded. Close this and try again.</p>
          : stylists.length === 0 ? <p>No stylists at this branch yet.</p>
            : <ul className={styles.stylists}>{stylists.map((s) => <li key={s.id}><span>{s.name}<small>{s.email}</small></span><span className="ui-pill ui-pill-muted">{STATUS[s.status] ?? s.status}</span></li>)}</ul>}
    </div>
  );
}

/** View for everyone who sees the row; Edit and Delete for the owner. */
export function BranchRowActions({branch, canWrite}: {branch: Branch; canWrite: boolean}) {
  const [panel, setPanel] = useState<'view' | 'edit' | null>(null);
  const [stylists, setStylists] = useState<BranchStylist[] | null>();
  const [done, setDone] = useState('');
  const [, start] = useTransition();
  const asked = useRef(0);
  const name = branch.values.name;

  const view = () => {
    setPanel('view');
    setStylists(undefined);
    const mine = (asked.current += 1);
    start(async () => {
      let found: BranchStylist[] | null = null;
      try {
        found = await branchStylists(branch.id);
      } catch {
        found = null;
      }
      if (mine === asked.current) setStylists(found);
    });
  };
  const remove = (_previous: ActionResult) => deleteBranch(branch.id);

  return (
    <div className={styles.rowActions}>
      <button type="button" className="ui-btn ui-btn-outline" aria-label={`View ${name}`} onClick={view}>View</button>
      {canWrite && <button type="button" className="ui-btn ui-btn-outline" aria-label={`Edit ${name}`} onClick={() => {setDone(''); setPanel('edit');}}>Edit</button>}
      {canWrite && !branch.values.is_main && (
        <ConfirmAction label="Delete" question={`Delete ${name}? Its sign-in stops working.`} confirmLabel="Delete branch" formLabel={`Confirm delete of ${name}`} busyLabel="Deleting…" action={remove} />
      )}
      <p role="status" className={styles.success}>{done}</p>
      <Drawer open={panel === 'view'} title={name} onClose={() => setPanel(null)}>
        <Details branch={branch} stylists={stylists} />
      </Drawer>
      <Drawer open={panel === 'edit'} title="Edit branch" onClose={() => setPanel(null)}>
        <BranchForm branch={branch} onSaved={(message) => {setDone(message); setPanel(null);}} />
      </Drawer>
    </div>
  );
}

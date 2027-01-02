'use client';
import Link from 'next/link';
import list from '@salon/ui/list.module.css';
import {BranchSelect} from './branch-select';
import type {BranchOption} from './options';
import styles from '../branches/branches.module.css';

/** The stylist list's branch filter. A plain GET form, so the choice stays in the address. */
export function StylistFilter({branches, chosen}: {branches: BranchOption[]; chosen: string}) {
  return (
    <form method="get" action="/partner/stylists" role="search" className={`${list.card} ${styles.filters}`}>
      <BranchSelect name="branch_id" label="Branch" placeholder="All branches" defaultValue={chosen}
        choices={branches.map((branch) => ({value: branch.id, label: branch.label}))} />
      <div className={styles.filterButtons}>
        <button type="submit" className="ui-btn ui-btn-primary">Apply</button>
        <Link href="/partner/stylists" className="ui-btn ui-btn-outline">Reset</Link>
      </div>
    </form>
  );
}

import Link from 'next/link';
import {getList} from '../list/get-list';
import styles from '@salon/ui/list.module.css';
import {ListPage} from '../list/page';
import type {RawSearchParams} from '../list/query';
import {activeCategories} from '../tenant-categories/options';
import {NEW_SALON, TENANTS, parseQuery} from './query';
import {TenantsView} from './tenants-view';

export const TENANTS_HEADING = {title: 'Manage tenants', lead: 'Shop address, owner access, subscriptions and salon activity.'};

export async function TenantsScreen({query: raw}: {query: RawSearchParams}) {
  const query = parseQuery(raw);
  const {result, canWrite} = await getList('tenants', TENANTS, query);
  const categories = canWrite ? await activeCategories() : null;
  return (
    <ListPage {...TENANTS_HEADING} action={canWrite && <Link href={NEW_SALON} className={styles.add}><span aria-hidden="true">+</span> Add tenant</Link>}>
      {result && <TenantsView query={query} result={result} canWrite={canWrite} categories={categories ?? []} />}
    </ListPage>
  );
}

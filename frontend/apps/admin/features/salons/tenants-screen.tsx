import {getTenants} from './get-tenants';
import {TenantsHeading} from './heading';
import {parseQuery, type RawSearchParams} from './query';
import styles from './tenants.module.css';
import {TenantsView} from './tenants-view';

export async function TenantsScreen({query: raw}: {query: RawSearchParams}) {
  const query = parseQuery(raw);
  const {result, canWrite} = await getTenants(query);
  return (
    <main className={styles.page}>
      <TenantsHeading canWrite={canWrite} />
      {result
        ? <TenantsView query={query} result={result} canWrite={canWrite} />
        : <p role="alert" className={`${styles.card} ${styles.error}`}>Service unavailable or invalid response. No live data displayed.</p>}
    </main>
  );
}

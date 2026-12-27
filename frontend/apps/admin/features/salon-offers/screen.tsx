import {ListPage} from '../list/page';
import listStyles from '../list/list.module.css';
import {authorize} from '../management/repository';

/** Placeholder. `query` is the address's search parameters, for the list to read. */
export async function SalonOffersScreen(_props: {query: Record<string, string | string[] | undefined>}) {
  await authorize('SUPER_ADMIN', 'salon-offers');
  return (
    <ListPage title="Salon offers" lead="Review and moderate salon-funded offers.">
      <p className={listStyles.card}>This page is not built yet.</p>
    </ListPage>
  );
}

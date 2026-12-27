import {ManagementPage} from '../management/page';
import {authorize, readModule, salonSuspended} from '../management/repository';
import {PartnerFrame} from './frame';
import {TableScreen, addAction, type Descriptor} from './table-screen';
import {servicesScreen} from './views/services';
import {branchesScreen} from './views/branches';
import {stylistsScreen} from './views/stylists';
import {appointmentsScreen} from './views/appointments';
import {customersScreen} from './views/customers';

type Query = Record<string, string | string[] | undefined>;

const SCREENS: Record<string, Descriptor> = {services: servicesScreen, branches: branchesScreen, stylists: stylistsScreen, appointments: appointmentsScreen, customers: customersScreen};
const unavailable = <p role="alert" className="ui-card">Service unavailable or invalid response. No live data displayed.</p>;

/** An owner screen. A slug with a redesigned view is drawn here; the rest still use the general management page. */
export async function PartnerPage({slug, query}: {slug: string; query: Query}) {
  const desc = SCREENS[slug];
  if (!desc) return <ManagementPage role="TENANT_ADMIN" slug={slug} query={query} />;

  const {mod, session, token} = await authorize('TENANT_ADMIN', slug);
  const suspended = await salonSuspended(token);
  const canWrite = session.permissions.includes(mod.writePermission);
  const cursor = typeof query.cursor === 'string' ? query.cursor.slice(0, 500) : '';
  const data = await readModule('TENANT_ADMIN', slug, {...(cursor ? {cursor} : {}), limit: '50'});
  const nextHref = data?.next_cursor ? `/partner/${slug}?cursor=${encodeURIComponent(data.next_cursor)}` : undefined;

  return (
    <PartnerFrame title={mod.label} lead={desc.lead} action={addAction(desc, canWrite)} suspended={suspended}>
      {data ? <TableScreen desc={desc} rows={data.rows} canWrite={canWrite} nextHref={nextHref} /> : unavailable}
    </PartnerFrame>
  );
}

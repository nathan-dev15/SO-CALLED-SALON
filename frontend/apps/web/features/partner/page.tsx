import {ManagementPage} from '../management/page';
import {authorize, readModule, salonSuspended} from '../management/repository';
import {PartnerFrame} from './frame';
import {TableScreen, addAction, type Descriptor} from './table-screen';
import {servicesScreen} from './views/services';
import {branchesScreen} from './views/branches';
import {stylistsScreen} from './views/stylists';
import {appointmentsScreen} from './views/appointments';
import {customersScreen} from './views/customers';
import {CalendarView} from './views/calendar';

type Query = Record<string, string | string[] | undefined>;

const SCREENS: Record<string, Descriptor> = {services: servicesScreen, branches: branchesScreen, stylists: stylistsScreen, appointments: appointmentsScreen, customers: customersScreen};
const unavailable = <p role="alert" className="ui-card">Service unavailable or invalid response. No live data displayed.</p>;

/** An owner screen. A slug with a redesigned view is drawn here; the rest still use the general management page. */
export async function PartnerPage({slug, query}: {slug: string; query: Query}) {
  const calendar = slug === 'calendar' || slug === 'stylist-calendar';
  const desc = SCREENS[slug];
  if (!desc && !calendar) return <ManagementPage role="TENANT_ADMIN" slug={slug} query={query} />;

  const {mod, session, token} = await authorize('TENANT_ADMIN', slug);
  const suspended = await salonSuspended(token);
  if (calendar) {
    const raw = typeof query.from === 'string' ? query.from : '';
    const from = /^\d{4}-\d{2}-\d{2}$/.test(raw) && Number.isFinite(Date.parse(raw)) ? raw : new Intl.DateTimeFormat('en-CA', {timeZone: 'Asia/Kolkata', year: 'numeric', month: '2-digit', day: '2-digit'}).format(new Date());
    const week = await readModule('TENANT_ADMIN', slug, {from, days: '7'});
    return (
      <PartnerFrame title={mod.label} lead="Appointments for the week, in Asia/Kolkata." suspended={suspended}>
        {week ? <CalendarView events={week.events} from={from} grouped={slug === 'stylist-calendar'} /> : unavailable}
      </PartnerFrame>
    );
  }
  const canWrite = session.permissions.includes(mod.writePermission);
  const screen = desc!;
  const cursor = typeof query.cursor === 'string' ? query.cursor.slice(0, 500) : '';
  const data = await readModule('TENANT_ADMIN', slug, {...(cursor ? {cursor} : {}), limit: '50'});
  const nextHref = data?.next_cursor ? `/partner/${slug}?cursor=${encodeURIComponent(data.next_cursor)}` : undefined;

  return (
    <PartnerFrame title={mod.label} lead={screen.lead} action={addAction(screen, canWrite)} suspended={suspended}>
      {data ? <TableScreen desc={screen} rows={data.rows} canWrite={canWrite} nextHref={nextHref} /> : unavailable}
    </PartnerFrame>
  );
}

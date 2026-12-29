import type {ReactNode} from 'react';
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
import {OverviewView} from './views/overview';
import {SubscriptionView} from './views/subscription';
import {readCategories, readListing, readShopProfile} from './shop-profile/repository';
import {ShopProfileView} from './shop-profile/shop-profile-view';
import {CategoriesView} from './views/categories';
import {workingHoursScreen} from './views/working-hours';
import {holidaysScreen} from './views/holidays';

type Query = Record<string, string | string[] | undefined>;

const SCREENS: Record<string, Descriptor> = {services: servicesScreen, branches: branchesScreen, stylists: stylistsScreen, appointments: appointmentsScreen, customers: customersScreen, 'working-hours': workingHoursScreen, holidays: holidaysScreen};
const unavailable = <p role="alert" className="ui-card">Service unavailable or invalid response. No live data displayed.</p>;
const LEADS: Record<string, string> = {dashboard: 'How your salon is doing.', subscriptions: 'Your current plan.', salon: 'Control what customers see in the marketplace.', categories: 'The service categories you can choose from.'};

/** An owner screen. A slug with a redesigned view is drawn here; the rest still use the general management page. */
export async function PartnerPage({slug, query}: {slug: string; query: Query}) {
  const calendar = slug === 'calendar' || slug === 'stylist-calendar';
  const profile = slug === 'salon';
  const custom = slug === 'dashboard' || slug === 'subscriptions' || slug === 'categories';
  const desc = SCREENS[slug];
  if (!desc && !calendar && !custom && !profile) return <ManagementPage role="TENANT_ADMIN" slug={slug} query={query} />;

  const {mod, session, token} = await authorize('TENANT_ADMIN', slug);
  if (profile) {
    const [suspended, shop, categories] = await Promise.all([salonSuspended(token), readShopProfile(token), readCategories(token)]);
    const listing = shop ? await readListing(shop.listing_id) : 'unknown';
    return (
      <PartnerFrame title={mod.label} lead={LEADS.salon!} suspended={suspended}>
        {shop === null ? unavailable : <ShopProfileView profile={shop} categories={categories} listing={listing} canWrite={session.permissions.includes(mod.writePermission)} />}
      </PartnerFrame>
    );
  }
  const suspended = await salonSuspended(token);
  if (custom) {
    const got = await readModule('TENANT_ADMIN', slug, {});
    let body: React.ReactNode;
    if (!got) body = unavailable;
    else if (slug === 'dashboard') body = <OverviewView metrics={got.metrics} />;
    else if (slug === 'subscriptions') body = <SubscriptionView metrics={got.metrics} />;
    else body = <CategoriesView rows={got.rows} />;
    return <PartnerFrame title={mod.label} lead={LEADS[slug]} suspended={suspended}>{body}</PartnerFrame>;
  }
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

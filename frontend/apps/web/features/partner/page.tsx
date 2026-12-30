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
import {monthWeeks, toSalonTime} from './calendar/dates';
import {AvailabilityScreen} from './availability/availability-screen';
import {readAvailability} from './availability/repository';
import {readBoard} from './calendar/repository';
import {SalonCalendar} from './calendar/salon-calendar';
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
  const calendar = slug === 'calendar';
  const profile = slug === 'salon';
  const availability = slug === 'availability';
  const custom = slug === 'dashboard' || slug === 'subscriptions' || slug === 'categories';
  const desc = SCREENS[slug];
  if (!desc && !calendar && !availability && !custom && !profile) return <ManagementPage role="TENANT_ADMIN" slug={slug} query={query} />;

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
    const today = toSalonTime(Date.now()).date;
    return (
      <PartnerFrame suspended={suspended}>
        <SalonCalendar initial={await readBoard(token, monthWeeks(today).from)} today={today} />
      </PartnerFrame>
    );
  }
  const canWrite = session.permissions.includes(mod.writePermission);
  if (availability) {
    const today = toSalonTime(Date.now()).date;
    return (
      <PartnerFrame suspended={suspended}>
        <AvailabilityScreen initial={await readAvailability(token, monthWeeks(today).from)} today={today} canWrite={canWrite} />
      </PartnerFrame>
    );
  }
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

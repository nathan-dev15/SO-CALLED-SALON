import type {ReactNode} from 'react';
import {ManagementPage} from '../management/page';
import {authorize, readModule, salonSuspended} from '../management/repository';
import {PartnerFrame} from './frame';
import {TableScreen, addAction, type Descriptor} from './table-screen';
import {parseList} from '@salon/ui/list/query';
import {SERVICES} from './services/model';
import {readChoices, readServices} from './services/repository';
import {ServiceActions, ServicesView} from './services/services-view';
import {AddBranch} from './branches/branch-actions';
import {BranchesView} from './branches/branches-view';
import {readFilters} from './branches/model';
import {readActiveBranches, readBranches} from './branches/repository';
import {AddStylist} from './stylists/stylist-form';
import {StylistFilter} from './stylists/stylist-filter';
import {stylistsScreen} from './views/stylists';
import {branchOptions} from './stylists/options';
import {appointmentsScreen} from './views/appointments';
import {customersScreen} from './views/customers';
import {monthWeeks, toSalonTime} from './calendar/dates';
import {AvailabilityScreen} from './availability/availability-screen';
import {readAvailability} from './availability/repository';
import {readBoard} from './calendar/repository';
import {SalonCalendar} from './calendar/salon-calendar';
import {readOffers} from './offers/repository';
import {OffersPage} from './offers/offers-page';
import {OverviewView} from './views/overview';
import {SubscriptionView} from './views/subscription';
import {readCategories, readListing, readShopProfile} from './shop-profile/repository';
import {ShopProfileView} from './shop-profile/shop-profile-view';
import {CategoriesView} from './views/categories';
import {workingHoursScreen} from './views/working-hours';
import {holidaysScreen} from './views/holidays';

type Query = Record<string, string | string[] | undefined>;

const SCREENS: Record<string, Descriptor> = {appointments: appointmentsScreen, customers: customersScreen, 'working-hours': workingHoursScreen, holidays: holidaysScreen};
const unavailable = <p role="alert" className="ui-card">Service unavailable or invalid response. No live data displayed.</p>;
const LEADS: Record<string, string> = {dashboard: 'How your salon is doing.', subscriptions: 'Your current plan.', services: 'Add your prices and durations once. Choose the stylists who do each service to make it bookable.', salon: 'Control what customers see in the marketplace.', categories: 'The service categories you can choose from.'};

/** An owner screen. A slug with a redesigned view is drawn here; the rest still use the general management page. */
export async function PartnerPage({slug, query}: {slug: string; query: Query}) {
  const calendar = slug === 'calendar';
  const branches = slug === 'branches';
  const stylists = slug === 'stylists';
  const profile = slug === 'salon';
  const availability = slug === 'availability';
  const offers = slug === 'offers';
  const custom = slug === 'dashboard' || slug === 'subscriptions' || slug === 'categories';
  const desc = SCREENS[slug];
  const services = slug === 'services';
  if (!desc && !calendar && !availability && !offers && !custom && !profile && !services && !branches && !stylists) return <ManagementPage role="TENANT_ADMIN" slug={slug} query={query} />;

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
  if (services) {
    const canWrite = session.permissions.includes(mod.writePermission);
    const asked = parseList(SERVICES, query);
    const [suspended, result, choices] = await Promise.all([salonSuspended(token), readServices(token, asked), canWrite ? readChoices(token) : null]);
    // Without the choices, an owner who may edit would see a page that silently cannot.
    const ready = canWrite && !choices ? null : result;
    return (
      <PartnerFrame title={mod.label} lead={LEADS.services!} action={ready && choices && <ServiceActions choices={choices} />} suspended={suspended}>
        {ready ? <ServicesView query={asked} result={ready} choices={choices} /> : unavailable}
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
  if (offers) {
    const today = toSalonTime(Date.now()).date;
    const data = await readOffers(token);
    return (
      <PartnerFrame title={mod.label} lead="Discounts, packages and happy hours for your salon." suspended={suspended}>
        <OffersPage data={data} today={today} />
      </PartnerFrame>
    );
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
  const ownBranch = session.role === 'BRANCH';
  if (availability) {
    const today = toSalonTime(Date.now()).date;
    return (
      <PartnerFrame suspended={suspended}>
        <AvailabilityScreen initial={await readAvailability(token, monthWeeks(today).from)} today={today} canWrite={canWrite} />
      </PartnerFrame>
    );
  }
  if (branches) {
    const filters = readFilters(query);
    const found = await readBranches(token, filters);
    return (
      <PartnerFrame title={ownBranch ? 'My branch' : mod.label} lead={ownBranch ? 'Your branch details and stylists.' : "Your salon's locations."}
        action={canWrite ? <AddBranch /> : undefined} suspended={suspended}>
        {found ? <BranchesView data={found} filters={filters} canWrite={canWrite} owner={!ownBranch} /> : unavailable}
      </PartnerFrame>
    );
  }
  if (stylists) {
    const chosen = typeof query.branch_id === 'string' && /^[0-9a-f-]{36}$/i.test(query.branch_id) ? query.branch_id : '';
    const cursor = typeof query.cursor === 'string' ? query.cursor.slice(0, 500) : '';
    const [data, active] = await Promise.all([
      readModule('TENANT_ADMIN', slug, {...(cursor ? {cursor} : {}), ...(chosen ? {branch_id: chosen} : {}), limit: '50'}),
      session.permissions.includes('tenant_admin.branches.read') ? readActiveBranches(token) : [],
    ]);
    const options = branchOptions(active);
    const locked = ownBranch ? (options[0]?.label ?? '') : undefined;
    const screen = stylistsScreen(options, locked, chosen !== '');
    const next = data?.next_cursor ? `/partner/stylists?${new URLSearchParams({cursor: data.next_cursor, ...(chosen ? {branch_id: chosen} : {})})}` : undefined;
    return (
      <PartnerFrame title={mod.label} lead={screen.lead} action={canWrite ? <AddStylist branches={options} locked={locked} /> : undefined} suspended={suspended}>
        {!ownBranch && options.length > 0 && <StylistFilter key={chosen} branches={options} chosen={chosen} />}
        {data ? <TableScreen desc={screen} rows={data.rows} canWrite={canWrite} nextHref={next} /> : unavailable}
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

import {mutate} from './actions';
import {pathFor} from './nav';
import {authorize, readModule, readOverview} from './repository';
import {Screen} from './screens';
import {LinkPager} from '../list/link-pager';
import {ListPage} from '../list/page';
import {PAGE_SIZES} from '../list/query';
import {Dashboard} from '../dashboard/dashboard';
import {TenantsScreen} from '../salons/tenants-screen';
import {CategoriesScreen} from '../categories/screen';
import {UsersScreen} from '../users/screen';
import {StylistsScreen} from '../stylists/screen';
import {PlansScreen} from '../plans/screen';
import {FeesScreen} from '../fees/screen';
import {GstCodesScreen} from '../gst-codes/screen';
import {RewardsScreen} from '../rewards/screen';
import {MembershipsScreen} from '../memberships/screen';
import {OffersScreen} from '../offers/screen';
import {SalonOffersScreen} from '../salon-offers/screen';
import {CampaignsScreen} from '../campaigns/screen';
import {ReviewsScreen} from '../reviews/screen';
import {NotificationsScreen} from '../notifications/screen';
import {MenusScreen} from '../menus/screen';
import {TenantCategoriesScreen} from '../tenant-categories/screen';
import {ReportsScreen} from '../reports/screen';
import {SettingsScreen} from '../settings/screen';
import {Subscriptions, type Option} from '../subscriptions/subscriptions';

/** The screens that draw their own page, header included, and check the session themselves. */
const LISTS: Record<string, typeof TenantsScreen> = {tenants: TenantsScreen, categories: CategoriesScreen, users: UsersScreen, stylists: StylistsScreen, plans: PlansScreen, settings: SettingsScreen,
  fees: FeesScreen, 'gst-codes': GstCodesScreen, rewards: RewardsScreen, memberships: MembershipsScreen, offers: OffersScreen, 'salon-offers': SalonOffersScreen, campaigns: CampaignsScreen, reviews: ReviewsScreen,
  notifications: NotificationsScreen, menus: MenusScreen, 'tenant-categories': TenantCategoriesScreen, reports: ReportsScreen};

const LEADS: Record<string, string> = {
  dashboard: 'What needs your attention today.',
  appointments: 'Every booking across your salons.',
  audit: 'Who changed what, and when.',
  subscriptions: 'The plan each salon is on.',
};
const PREFIX = '/dashboard';
const APPOINTMENT_STATUS = new Set(['confirmed', 'completed', 'cancelled', 'no_show']);

const str = (value: string | string[] | undefined, max: number) => (typeof value === 'string' ? value.slice(0, max) : '');
const isoDate = (value: string | string[] | undefined) => (typeof value === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(value) ? value : '');
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
const unavailable = <p role="alert" className="ui-card ui-pill-bad">Service unavailable or invalid response. No live data displayed.</p>;

// One salon's rows, as the Manage tenants row links ask for.
const salonOf = (query: Record<string, string | string[] | undefined>) => (typeof query.salon === 'string' && UUID.test(query.salon) ? query.salon : '');

/** The audit log, newest first, in numbered pages. */
async function AuditLogView({role, query, basePath}: {role: string; query: Record<string, string | string[] | undefined>; basePath: string}) {
  const kept: Record<string, string> = {};
  const from = isoDate(query.from);
  const to = isoDate(query.to);
  const salon = salonOf(query);
  if (from) kept.from = from;
  if (to) kept.to = to;
  if (salon) kept.salon = salon;
  const size = Number(str(query.per, 3));
  const per = PAGE_SIZES.includes(size) ? size : PAGE_SIZES[0]!;
  const asked = Math.floor(Number(str(query.page, 7)));
  let page = asked > 0 ? asked : 1;
  // The API's cursor is the row offset.
  const read = () => readModule(role, 'audit', {...kept, limit: String(per), ...(page > 1 ? {cursor: Buffer.from(String((page - 1) * per)).toString('base64url')} : {})});
  let data = await read();
  // A page past the end (an old address) shows the last page instead of nothing.
  if (data?.total && data.rows.length === 0 && page > 1) {
    page = Math.ceil(data.total / per);
    data = await read();
  }
  if (!data) return unavailable;
  const total = data.total ?? data.rows.length;
  const pager = total > 0 ? <LinkPager basePath={basePath} query={kept} page={page} per={per} total={total} count={data.rows.length} /> : null;
  return <Screen slug="audit" data={data} basePath={basePath} query={kept} pager={pager} />;
}

/**
 * The Super Admin screens, dispatched by slug. The side menu and header come from `app/dashboard/layout.tsx`.
 * The plan writes and the settings/subscription saves keep their existing server actions.
 */
export async function ManagementPage({role, slug, query}: {role: string; slug: string; query: Record<string, string | string[] | undefined>}) {
  if (role === 'SUPER_ADMIN' && Object.hasOwn(LISTS, slug)) return LISTS[slug]!({query});

  const {mod, session} = await authorize(role, slug);
  const mayWrite = session.permissions.includes(mod.writePermission);
  const canWrite = mod.editable && mayWrite;
  const basePath = pathFor(slug);

  const content = await renderSlug({role, slug, query, canWrite, basePath});

  return <ListPage title={mod.label} lead={LEADS[slug] ?? ''}>{content}</ListPage>;
}

async function renderSlug({role, slug, query, canWrite, basePath}: {
  role: string;
  slug: string;
  query: Record<string, string | string[] | undefined>;
  canWrite: boolean;
  basePath: string;
}) {
  const search = str(query.search, 80);
  const from = isoDate(query.from);
  const to = isoDate(query.to);
  const cursor = str(query.cursor, 500);
  const page = (extra: Record<string, string> = {}): Record<string, string> => {
    const filters: Record<string, string> = {limit: '50', ...extra};
    if (cursor) filters.cursor = cursor;
    return filters;
  };
  const dateFilters = (): Record<string, string> => {
    const filters: Record<string, string> = {};
    if (from) filters.from = from;
    if (to) filters.to = to;
    return filters;
  };

  if (slug === 'dashboard') return <Dashboard overview={await readOverview(role)} />;

  if (slug === 'subscriptions') {
    // One row per salon with no Next-page control, so the read is bounded rather than left to the backend default.
    const data = await readModule(role, slug, {limit: '200'});
    if (!data) return unavailable;
    const plansData = await readModule(role, 'plans', {limit: '200'});
    const salons: Option[] = data.rows.map((row) => ({id: row.id, label: String(row.values.tenant_name ?? row.id)}));
    const plans: Option[] = (plansData?.rows ?? []).map((row) => ({id: row.id, label: String(row.values.name ?? row.id)}));
    return <Subscriptions rows={data.rows} salons={salons} plans={plans} canWrite={canWrite} action={mutate.bind(null, role, slug, undefined)} />;
  }

  if (slug === 'audit') return AuditLogView({role, query, basePath});

  // The generic DataTable screen: appointments.
  const status = slug === 'appointments' && typeof query.status === 'string' && APPOINTMENT_STATUS.has(query.status) ? query.status : '';
  // One salon's rows, as the Manage tenants row links ask for.
  const salon = slug === 'appointments' ? salonOf(query) : '';
  const oneSalon: Record<string, string> = salon ? {salon} : {};
  const filters = slug === 'appointments' ? page({...dateFilters(), ...oneSalon, ...(status ? {status} : {})}) : page();
  const data = await readModule(role, slug, filters);
  if (!data) return unavailable;
  const pagingQuery: Record<string, string> = {...dateFilters(), ...oneSalon};
  if (status) pagingQuery.status = status;
  return (
    <Screen slug={slug} data={data} basePath={basePath} query={pagingQuery} />
  );
}

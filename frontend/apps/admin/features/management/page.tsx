import Link from 'next/link';
import type {Field} from '@salon/ui';
import {mutate} from './actions';
import {pathFor} from './nav';
import {authorize, readModule, readOverview, readSettings} from './repository';
import {Screen, type ScreenData} from './screens';
import {Dashboard} from '../dashboard/dashboard';
import {TenantsScreen} from '../salons/tenants-screen';
import {Categories} from '../categories/categories';
import {SettingsForm, SettingsMissing} from '../settings/settings-form';
import {HomeSettings} from '../settings/home-settings';
import {saveHomeSettings} from '../settings/home-actions';
import {Subscriptions, type Option} from '../subscriptions/subscriptions';
import {Users} from '../users/users';

const PREFIX = '/dashboard';
const APPOINTMENT_STATUS = new Set(['confirmed', 'completed', 'cancelled', 'no_show']);

const str = (value: string | string[] | undefined, max: number) => (typeof value === 'string' ? value.slice(0, max) : '');
const isoDate = (value: string | string[] | undefined) => (typeof value === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(value) ? value : '');
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
const unavailable = <p role="alert" className="ui-card ui-pill-bad">Service unavailable or invalid response. No live data displayed.</p>;

function NextPage({basePath, query, data}: {basePath: string; query: Record<string, string>; data: ScreenData | null}) {
  if (!data?.next_cursor) return null;
  const params = new URLSearchParams({...query, cursor: data.next_cursor});
  return <Link className="tap underline" href={`${basePath}?${params.toString()}`}>Next page</Link>;
}

/**
 * The Super Admin screens, dispatched by slug. The side menu and header come from `app/dashboard/layout.tsx`.
 * The plan writes and the settings/subscription saves keep their existing server actions.
 */
export async function ManagementPage({role, slug, query}: {role: string; slug: string; query: Record<string, string | string[] | undefined>}) {
  // Manage tenants draws its own page, header included, and checks the session itself.
  if (slug === 'tenants' && role === 'SUPER_ADMIN') return TenantsScreen({query});

  const {mod, session} = await authorize(role, slug);
  const mayWrite = session.permissions.includes(mod.writePermission);
  const canWrite = mod.editable && mayWrite;
  const basePath = pathFor(slug);

  const content = await renderSlug({role, slug, query, canWrite, basePath, fields: mod.fields});

  return (
    <main className="min-w-0 p-6 max-md:p-4">
      <h1 className="mb-5 ui-display text-3xl font-bold">{mod.label}</h1>
      {content}
    </main>
  );
}

async function renderSlug({role, slug, query, canWrite, basePath, fields}: {
  role: string;
  slug: string;
  query: Record<string, string | string[] | undefined>;
  canWrite: boolean;
  basePath: string;
  fields: readonly Field[];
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

  if (slug === 'categories') {
    const data = await readModule(role, slug, page());
    if (!data) return unavailable;
    return (
      <div className="grid gap-5">
        <Categories rows={data.rows} canWrite={canWrite} />
        <NextPage basePath={basePath} query={{}} data={data} />
      </div>
    );
  }

  if (slug === 'settings') {
    const result = await readSettings(role);
    if (result.state === 'error') return unavailable;
    if (result.state === 'missing' || !result.row) return <SettingsMissing />;
    return (
      <div className="grid gap-10">
        <SettingsForm row={result.row} action={mutate.bind(null, role, slug, 'platform')} />
        <HomeSettings row={result.row} action={saveHomeSettings} />
      </div>
    );
  }

  if (slug === 'subscriptions') {
    // One row per salon with no Next-page control, so the read is bounded rather than left to the backend default.
    const data = await readModule(role, slug, {limit: '200'});
    if (!data) return unavailable;
    const plansData = await readModule(role, 'plans', {limit: '200'});
    const salons: Option[] = data.rows.map((row) => ({id: row.id, label: String(row.values.tenant_name ?? row.id)}));
    const plans: Option[] = (plansData?.rows ?? []).map((row) => ({id: row.id, label: String(row.values.name ?? row.id)}));
    return <Subscriptions rows={data.rows} salons={salons} plans={plans} canWrite={canWrite} action={mutate.bind(null, role, slug, undefined)} />;
  }

  if (slug === 'users') {
    const data = await readModule(role, slug, page(search ? {search} : {}));
    if (!data) return unavailable;
    // The drawer reads one account's sessions and files on demand (features/users/actions), so this screen no
    // longer fetches the platform-wide lists just to slice them by email.
    const role_ = typeof query.role === 'string' ? query.role : '';
    const rows = role_ ? data.rows.filter((row) => row.values.role === role_) : data.rows;
    const pageQuery: Record<string, string> = {...(search ? {search} : {}), ...(role_ ? {role: role_} : {})};
    return (
      <div className="grid gap-5">
        <Users rows={rows} search={search} role={role_} basePath={basePath} />
        <NextPage basePath={basePath} query={pageQuery} data={data} />
      </div>
    );
  }

  // Generic DataTable screens: audit, reports, plans, appointments, stylists.
  const status = slug === 'appointments' && typeof query.status === 'string' && APPOINTMENT_STATUS.has(query.status) ? query.status : '';
  // One salon's rows, as the Manage tenants row links ask for.
  const salon = (slug === 'audit' || slug === 'appointments') && typeof query.salon === 'string' && UUID.test(query.salon) ? query.salon : '';
  const oneSalon: Record<string, string> = salon ? {salon} : {};
  const filters =
    slug === 'audit' ? page({...dateFilters(), ...oneSalon})
    : slug === 'reports' ? dateFilters()
    : slug === 'plans' ? {include_inactive: 'true'}
    : slug === 'appointments' ? page({...dateFilters(), ...oneSalon, ...(status ? {status} : {})})
    : page();
  const data = await readModule(role, slug, filters);
  if (!data) return unavailable;
  const exportParams = new URLSearchParams(dateFilters());
  const exportHref = `${PREFIX}/reports/export${exportParams.toString() ? `?${exportParams.toString()}` : ''}`;
  const pagingQuery: Record<string, string> = {...dateFilters(), ...oneSalon};
  if (status) pagingQuery.status = status;
  return (
    <Screen role={role} slug={slug} data={data} canWrite={canWrite} basePath={basePath} query={pagingQuery} fields={fields} exportHref={exportHref} />
  );
}

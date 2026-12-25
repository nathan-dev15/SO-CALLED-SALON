import Link from 'next/link';
import type {Field} from '@salon/ui';
import {AdminShell, type NavGroup} from '../../components/admin-shell';
import {signOut} from '../../lib/actions';
import {mutate} from './actions';
import {moduleFor, navGroups} from './config';
import {authorize, readModule, readOverview, readSettings} from './repository';
import {Screen, type ScreenData} from './screens';
import {Salons} from '../salons/salons';
import {Dashboard} from '../dashboard/dashboard';
import {Categories} from '../categories/categories';
import {SettingsForm, SettingsMissing} from '../settings/settings-form';
import {Subscriptions, type Option} from '../subscriptions/subscriptions';
import {Users} from '../users/users';

const PREFIX = '/dashboard';
const KNOWN_STATUS = new Set(['pending', 'approved', 'suspended', 'rejected', 'closed']);
const APPOINTMENT_STATUS = new Set(['confirmed', 'completed', 'cancelled', 'no_show']);
const pathFor = (slug: string) => (slug === 'dashboard' ? PREFIX : `${PREFIX}/${slug}`);

const str = (value: string | string[] | undefined, max: number) => (typeof value === 'string' ? value.slice(0, max) : '');
const isoDate = (value: string | string[] | undefined) => (typeof value === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(value) ? value : '');
const unavailable = <p role="alert" className="ui-card ui-pill-bad">Service unavailable or invalid response. No live data displayed.</p>;

/** One-way next-page link that keeps the current filters (the backend cursors are opaque, so there is no Back). */
function NextPage({basePath, query, data}: {basePath: string; query: Record<string, string>; data: ScreenData | null}) {
  if (!data?.next_cursor) return null;
  const params = new URLSearchParams({...query, cursor: data.next_cursor});
  return <Link className="tap underline" href={`${basePath}?${params.toString()}`}>Next page</Link>;
}

/**
 * The Super Admin portal. Reads the session, builds the grouped sidebar from the screens this admin may see,
 * then dispatches the open slug to its screen inside the real `AdminShell`. The eight salon actions, the plan
 * writes and the settings/subscription saves all keep their existing server actions; only the chrome is new.
 */
export async function ManagementPage({role, slug, query}: {role: string; slug: string; query: Record<string, string | string[] | undefined>}) {
  const {mod, session} = await authorize(role, slug);
  const canWrite = mod.editable && session.permissions.includes(mod.writePermission);
  const basePath = pathFor(slug);

  const groups: NavGroup[] = navGroups
    .map((group) => ({
      label: group.label,
      items: group.slugs.flatMap((navSlug) => {
        const navMod = moduleFor(role, navSlug);
        return navMod && session.permissions.includes(navMod.permission) ? [{href: pathFor(navSlug), label: navMod.label, slug: navSlug}] : [];
      }),
    }))
    .filter((group) => group.items.length > 0);

  const content = await renderSlug({role, slug, query, canWrite, basePath, fields: mod.fields});

  return (
    <AdminShell title="Administration" name={session.display_name} role="Super admin" groups={groups} signOut={signOut}>
      <h1 className="mb-5 ui-display text-3xl font-bold">{mod.label}</h1>
      {content}
    </AdminShell>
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

  if (slug === 'tenants') {
    const data = await readModule(role, slug, page(search ? {search} : {}));
    if (!data) return unavailable;
    const status = typeof query.status === 'string' && KNOWN_STATUS.has(query.status) ? query.status : 'all';
    const rows = status === 'all' ? data.rows : data.rows.filter((row) => row.values.status === status);
    return (
      <div className="grid gap-5">
        <Salons rows={rows} canWrite={canWrite} search={search} status={status} />
        {status === 'all' && <NextPage basePath={basePath} query={{...(search ? {search} : {})}} data={data} />}
      </div>
    );
  }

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
    return <SettingsForm row={result.row} action={mutate.bind(null, role, slug, 'platform')} />;
  }

  if (slug === 'subscriptions') {
    const data = await readModule(role, slug, {});
    if (!data) return unavailable;
    const plansData = await readModule(role, 'plans', {});
    const salons: Option[] = data.rows.map((row) => ({id: row.id, label: String(row.values.tenant_name ?? row.id)}));
    const plans: Option[] = (plansData?.rows ?? []).map((row) => ({id: row.id, label: String(row.values.name ?? row.id)}));
    return <Subscriptions rows={data.rows} salons={salons} plans={plans} canWrite={canWrite} action={mutate.bind(null, role, slug, undefined)} />;
  }

  if (slug === 'users') {
    const data = await readModule(role, slug, page(search ? {search} : {}));
    if (!data) return unavailable;
    // Sessions and files are platform-wide lists; the Users drawer slices them per account on the client.
    const [sessionsData, filesData] = await Promise.all([readModule(role, 'sessions', page()), readModule(role, 'files', page())]);
    const role_ = typeof query.role === 'string' ? query.role : '';
    const rows = role_ ? data.rows.filter((row) => row.values.role === role_) : data.rows;
    return <Users rows={rows} sessions={sessionsData?.rows ?? []} files={filesData?.rows ?? []} search={search} role={role_} basePath={basePath} />;
  }

  // Generic DataTable screens: audit, reports, plans, appointments, stylists.
  const status = slug === 'appointments' && typeof query.status === 'string' && APPOINTMENT_STATUS.has(query.status) ? query.status : '';
  const filters =
    slug === 'audit' ? page(dateFilters())
    : slug === 'reports' ? dateFilters()
    : slug === 'plans' ? {include_inactive: 'true'}
    : slug === 'appointments' ? page({...dateFilters(), ...(status ? {status} : {})})
    : page();
  const data = await readModule(role, slug, filters);
  if (!data) return unavailable;
  const exportParams = new URLSearchParams(dateFilters());
  const exportHref = `${PREFIX}/reports/export${exportParams.toString() ? `?${exportParams.toString()}` : ''}`;
  const pagingQuery: Record<string, string> = {...dateFilters()};
  if (status) pagingQuery.status = status;
  return (
    <Screen role={role} slug={slug} data={data} canWrite={canWrite} basePath={basePath} query={pagingQuery} fields={fields} exportHref={exportHref} />
  );
}

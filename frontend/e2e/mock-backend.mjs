// In-memory stand-in for the backend, for end-to-end tests only. The apps call it server to server.
// It is deliberately lax about the requested role and the one-time code, so that refusals seen in the
// browser come from the frontend and not from this file.
import {randomUUID} from 'node:crypto';
import {createServer} from 'node:http';

const port = Number(process.env.MOCK_PORT ?? 8100);
const roles = {
  'customer@example.test': 'CUSTOMER',
  'owner@example.test': 'TENANT_ADMIN',
  'stylist@example.test': 'STYLIST',
  'admin@example.test': 'SUPER_ADMIN',
  'stuck@example.test': 'CUSTOMER', // its logout always fails
  // The `full.` accounts see long, filled lists, for the layout tests. The others keep their empty ones.
  'full.customer@example.test': 'CUSTOMER',
  'full.owner@example.test': 'TENANT_ADMIN',
  'full.stylist@example.test': 'STYLIST',
  'full.admin@example.test': 'SUPER_ADMIN',
};
const screens = {
  TENANT_ADMIN: ['dashboard', 'salon', 'branches', 'categories', 'services', 'stylists', 'staff', 'working-hours', 'holidays', 'stylist-day-off', 'customers', 'subscriptions', 'appointments', 'calendar', 'stylist-calendar'],
  STYLIST: ['dashboard', 'appointments', 'calendar', 'availability', 'day-off', 'profile'],
  SUPER_ADMIN: ['dashboard', 'tenants', 'users', 'plans', 'subscriptions', 'categories', 'audit', 'reports', 'settings', 'fees', 'rewards', 'memberships', 'offers', 'salon_offers', 'campaigns', 'reviews'],
  CUSTOMER: [],
};
const salons = [
  {
    id: 'e2e-studio', name: 'Lime Test Studio', city: 'Chennai', area: 'Adyar', description: 'Salon used by the end-to-end tests.', rating: 4.5,
    services: [{id: 'svc-cut', name: 'Haircut', category: 'Hair', price: 500, minutes: 30}],
    stylists: [{id: 'sty-1', name: 'Test Stylist', specialty: 'Hair styling', bio: 'Test profile.'}],
  },
  {id: 'e2e-spa', name: 'Ivory Test Spa', city: 'Thanjavur', area: 'Central', description: 'Second test salon. Bookings: reservations.and.enquiries@ivory-test-spa.example.test', rating: null, services: [{id: 'svc-spa', name: 'Massage', category: 'Spa', price: 1200, minutes: 60}, {id: 'svc-long', name: 'Traditional full body aromatherapy relaxation massage with warm herbal oil and steam', category: 'Spa', price: 12500, minutes: 150}], stylists: []},
];

/** Salons seen by the Super Admin. Tests add their own, under unique names. */
const tenants = [];

/** PATCH /api/v1/admin/tenants/{id}/status: the same moves the backend allows. The list shows `approved` for an active salon. */
const moves = new Set(['pending>active', 'pending>rejected', 'active>suspended', 'suspended>active']);
function statusRoute(path, body) {
  const tenant = tenants.find((item) => path === `/api/v1/admin/tenants/${item.id}/status`);
  if (!tenant) return [404, {}];
  const before = tenant.values.status === 'approved' ? 'active' : tenant.values.status;
  if (!moves.has(`${before}>${body?.status}`)) return [422, {error: {code: 'validation_error'}}];
  tenant.values.status = body.status === 'active' ? 'approved' : body.status;
  return [200, {status: body.status}];
}

function tenantRoutes(method, path, body) {
  if (method === 'PATCH' && path.endsWith('/status')) return statusRoute(path, body);
  if (method === 'GET') return [200, {rows: tenants}];
  if (method === 'POST' && path.endsWith('/invite')) {
    const tenant = tenants.find((item) => path === `/api/v1/admin/tenants/${item.id}/invite`);
    if (!tenant) return [404, {}];
    return tenant.values.owner_status === 'active' ? [409, {}] : [202, {}];
  }
  if (method === 'POST') {
    if (tenants.some((item) => item.values.owner_email === body.values.owner_email)) return [409, {}];
    const tenant = {id: randomUUID(), values: {...body.values, status: 'pending', owner_status: 'invited'}};
    tenants.push(tenant);
    return [201, {id: tenant.id}];
  }
  const tenant = tenants.find((item) => item.id === body?.id);
  if (!tenant) return [404, {}];
  const email = body.values.owner_email;
  if (email && email !== tenant.values.owner_email) {
    if (tenant.values.owner_status === 'active') return [409, {}];
    if (roles[email] === 'SUPER_ADMIN') return [422, {}];
    if (tenants.some((item) => item !== tenant && item.values.owner_email === email)) return [409, {}];
  }
  Object.assign(tenant.values, body.values);
  return [200, {rows: [tenant]}];
}

/** Long values, among them unbroken ones, as real salons and people can have. */
const longName = 'Sri Lakshmi Narayana Traditional Beauty and Wellness Studio for the Whole Family';
const longEmail = 'venkatanarasimharajuvaripeta.subramaniam@ivory-test-spa.example.test';
const longAddress = '221-B, Second Floor, Opposite the Old Bus Terminus, Gandhipuram Cross Street, Coimbatore 641012';
const listOf = (...values) => values.map((value, index) => ({id: `row-${index + 1}`, values: value}));
const ownerStylistPath = '/api/v1/partner/stylists';
const ownerStylistRows = [
  {id: '19cbbb32-8f1a-4c9c-83fe-ded1c88f0011', values: {name: longName, email: longEmail, status: 'invited'}},
  {id: '19cbbb32-8f1a-4c9c-83fe-ded1c88f0012', values: {name: 'Test Stylist', email: 'stylist@example.test', status: 'active'}},
];
const place = {name: longName, address: longAddress, phone: '+91 98765 43210'};
const hours = listOf({day: 'Monday', start: '09:00', end: '18:30'}, {day: 'Wednesday', start: '10:00', end: '20:00'});
const fullRows = {
  '/api/v1/partner/salon': [{id: '3f2b8c1e-9d4a-4f6b-8a2c-1e5d7f9b0c3a', values: {
    ...place, city: 'Coimbatore', area: 'Gandhipuram', state: 'Tamil Nadu', postal_code: '641012', description: '', chairs: 6,
    category_id: '11111111-1111-4111-8111-111111111111', category: 'Beauty parlour', logo_upload_id: '', banner_upload_id: '', listing_id: 'e2e-studio',
  }}],
  '/api/v1/partner/salon/categories': [
    {id: '11111111-1111-4111-8111-111111111111', values: {name: 'Beauty parlour'}},
    {id: '22222222-2222-4222-8222-222222222222', values: {name: 'Spa'}},
  ],
  '/api/v1/partner/branches': listOf(place, {name: 'Adyar', address: '', phone: ''}),
  '/api/v1/partner/categories': listOf({name: 'Grooming', description: 'Beard, shave and grooming services for every day and for special occasions.'}),
  '/api/v1/partner/services': listOf({name: longName, price: 12500, duration_minutes: 150, category: 'Spa', customer_group: 'women', active: true, stylists: 'Test Stylist', stylist_ids: ''}, {name: 'Haircut', price: 500, duration_minutes: 30, category: 'Hair', customer_group: 'everyone', active: false, stylists: '', stylist_ids: ''}),
  '/api/v1/partner/working-hours': hours,
  '/api/v1/partner/holidays': listOf({name: longName, date: '2027-01-14'}),
  '/api/v1/stylist/availability': hours,
  '/api/v1/stylist/profile': listOf({name: longName, phone: '+91 98765 43210'}),
  '/api/v1/admin/tenants': listOf(
    {name: longName, city: 'Coimbatore', area: 'Gandhipuram', owner_name: 'Venkatanarasimharajuvaripeta Subramaniam', owner_email: longEmail, status: 'pending', owner_status: 'invited'},
    {name: 'Lime Test Studio', city: 'Chennai', area: 'Adyar', owner_name: 'Test Owner', owner_email: 'owner@example.test', status: 'approved', owner_status: 'active'},
  ),
  '/api/v1/admin/users': listOf({name: longName, email: longEmail, role: 'TENANT_ADMIN', status: 'active', last_sign_in: '2026-12-14T10:30:00+05:30'}),
  '/api/v1/admin/plans': listOf({name: longName, price: 999, billing_interval: 'monthly'}),
  '/api/v1/admin/subscriptions': listOf({salon: longName, plan: 'Starter', status: 'active', renews_on: '2027-01-14', amount: 999}),
  '/api/v1/admin/categories': listOf({name: 'Grooming', description: 'Beard, shave and grooming services for every day and for special occasions.'}),
  '/api/v1/admin/audit': listOf({time: '2026-12-14T10:30:00+05:30', actor: longEmail, action: 'tenant.approval.withdrawn', target: '0f8fad5b-d9cb-469f-a165-70867728950e', request_id: '7c9e6679-7425-40de-944b-e07fc1f90ae7'}),
  '/api/v1/admin/reports': listOf({report: longName, period: '2026-12', value: 125000}),
  '/api/v1/admin/settings': listOf({setting: 'public_listing_cache_seconds', value: 60}),
};
const fullMetrics = [{label: 'Salons waiting for approval', value: 12}, {label: 'Active subscriptions', value: 340}, {label: 'Revenue this month', value: '₹12,50,000'}];
const appointments = [{id: '0f8fad5b-d9cb-469f-a165-70867728950e', salon_id: 'e2e-studio', salon_name: longName, start: '2027-01-14T10:00:00+05:30', end: '2027-01-14T10:30:00+05:30', status: 'confirmed', total: 500, can_cancel: true, can_reschedule: true, stylist_id: 'sty-1', stylist_name: 'Test Stylist', services: ['Haircut']}];

const sessions = new Map();
const full = new Set();
const stuck = new Set();
const stylistChanges = new Map();
/** Every request received, so a test can prove that a refused action never reached the backend. */
const received = [];
/** The link tokens the mock accepts: see test-data.ts. */
const GOOD_TOKENS = new Set(['T'.repeat(43), 'R'.repeat(43)]);

function session(role) {
  const prefix = role.toLowerCase();
  return {
    role,
    display_name: `Test ${role}`,
    permissions: screens[role].flatMap((screen) => [`${prefix}.${screen}.read`, `${prefix}.${screen}.write`]),
    ...(role === 'SUPER_ADMIN' ? {mfa_verified: true} : {}),
  };
}

function ownerStylistResponse(method, path, body, token) {
  const rows = stylistChanges.get(token) ?? (full.has(token) ? ownerStylistRows : []);
  if (method === 'GET' && path === ownerStylistPath) return [200, {rows}];
  if (method === 'PATCH' && path === ownerStylistPath && body?.values?.status === 'disabled') {
    const stylist = rows.find(row => row.id === body.id);
    if (!stylist) return [404, {}];
    const disabled = {...stylist, values: {...stylist.values, status: 'disabled'}};
    stylistChanges.set(token, rows.map(row => row === stylist ? disabled : row));
    return [200, {rows: [disabled]}];
  }
  const [id, operation] = path.slice(ownerStylistPath.length + 1).split('/');
  if (method === 'POST' && operation === 'invite') {
    const stylist = rows.find(row => row.id === id);
    if (!stylist) return [404, {}];
    return stylist.values.status === 'invited' ? [202, {accepted: true}] : [409, {}];
  }
}

/** Days off (docs/sprints/sprint-04/DAY_OFF_API.md). A note of "Has bookings" makes the add fail as if bookings existed. */
const dayOffs = new Map();
const dayOffId = (n) => `00000000-0000-4000-8000-${String(n).padStart(12, '0')}`;
function dayOffResponse(method, path, body, token, role) {
  const own = role === 'STYLIST' && (path === '/api/v1/stylist/day-off' || path.startsWith('/api/v1/stylist/day-off/'));
  const owner = role === 'TENANT_ADMIN' && /^\/api\/v1\/partner\/stylists\/[^/]+\/day-off(\/|$)/.test(path);
  if (!own && !owner) return undefined;
  const [, , , , , second, , fourth] = path.split('/');
  const key = `${token}|${own ? 'self' : second}`;
  const rowId = own ? second : fourth;
  const today = new Date(Date.now() + 5.5 * 3600_000).toISOString().slice(0, 10);
  if (!dayOffs.has(key)) {
    const future = new Date(Date.parse(`${today}T00:00:00Z`) + 30 * 86400_000).toISOString().slice(0, 10);
    dayOffs.set(key, full.has(token) ? [{id: dayOffId(1), date: future, note: longName}] : []);
  }
  const rows = dayOffs.get(key);
  if (method === 'GET') return [200, {rows}];
  if (method === 'POST') {
    if (typeof body?.date !== 'string' || body.date < today) return [422, {error: {code: 'validation_error'}}];
    if (body.note === 'Has bookings') return [409, {error: {code: 'day_off_has_bookings', upcoming_bookings: 2}}];
    if (rows.some((row) => row.date === body.date)) return [409, {error: {code: 'day_off_exists'}}];
    const row = {id: dayOffId(rows.length + 100), date: body.date, note: body.note ?? ''};
    dayOffs.set(key, [...rows, row]);
    return [201, row];
  }
  if (method === 'DELETE') {
    if (!rows.some((row) => row.id === rowId)) return [404, {error: {code: 'not_found'}}];
    dayOffs.set(key, rows.filter((row) => row.id !== rowId));
    return [204, {}];
  }
  return [405, {}];
}

/** Sprint 6 admin screens (settings, subscriptions, reports) and the owner's subscription. */
const platformSettings = {booking_hold_minutes: 10, max_sessions: 5};
const assigned = [];
function sprint6Routes(method, path, body, role) {
  if (role === 'TENANT_ADMIN' && path === '/api/v1/partner/subscriptions' && method === 'GET') {
    return [200, {rows: [{id: 'sub-1', values: {plan_name: 'Starter', billing_interval: 'monthly', price: '999.00', subscription_status: 'active'}}]}];
  }
  if (role !== 'SUPER_ADMIN') return undefined;
  if (path === '/api/v1/admin/settings') {
    if (method === 'PATCH') {
      if (body?.id !== 'platform') return [422, {}];
      Object.assign(platformSettings, body.values);
    }
    return [200, {rows: [{id: 'platform', values: {...platformSettings}}]}];
  }
  if (path === '/api/v1/admin/subscriptions' && method === 'POST') {
    assigned.push({id: randomUUID(), values: {tenant_name: 'Assigned salon', plan_name: 'Starter', subscription_status: 'active', plan_id: body.values.plan_id}});
    return [200, {rows: assigned.slice(-1)}];
  }
  if (path === '/api/v1/admin/subscriptions' && method === 'GET') return [200, {rows: assigned}];
  if (path === '/api/v1/admin/reports' && method === 'GET') {
    return [200, {rows: [{id: '2026-12-19', values: {period: '2026-12-19', revenue: '1200.50', bookings: 4, new_salons: 1}}, {id: '2026-12-20', values: {period: '2026-12-20', revenue: '300.25', bookings: 2, new_salons: 0}}]}];
  }
  return undefined;
}

function handle(method, path, body, token) {
  if (path === '/__health') return [200, {ok: true}];
  if (path === '/__requests') return [200, received];
  received.push({method, path, body});

  if (path === '/public/salons') return [200, salons];
  if (path.startsWith('/public/salons/')) {
    const salon = salons.find((item) => path === `/public/salons/${item.id}`);
    return salon ? [200, salon] : [404, {error: {code: 'not_found'}}];
  }
  // Lets a test see how a form behaves when saving it fails.
  if (body?.name === 'Fail Test') return [503, {}];
  if (path === '/api/v1/auth/login') {
    const role = roles[body?.email];
    if (!role || body.password !== 'e2e-password-only') return [401, {}];
    const issued = randomUUID();
    sessions.set(issued, role);
    if (body.email === 'stuck@example.test') stuck.add(issued);
    if (body.email.startsWith('full.')) full.add(issued);
    return [200, {access_token: issued, expires_in: 3600}];
  }

  if (path === '/api/v1/auth/password/forgot') return [202, {accepted: true}];
  if (path === '/api/v1/auth/email/verify') {
    // LINK_TOKEN and PAGE_CHECK_TOKEN in test-data.ts are the only good ones.
    return GOOD_TOKENS.has(body?.token) ? [204, {}] : [422, {error: {code: 'invalid_link'}}];
  }
  if (path === '/api/v1/auth/email/resend') return body?.email === 'limited@example.test' ? [429, {error: {code: 'rate_limited'}}] : [202, {accepted: true}];
  if (path === '/api/v1/auth/password/reset' || path === '/api/v1/auth/invitations/accept') {
    // LINK_TOKEN and PAGE_CHECK_TOKEN in test-data.ts are the only good ones.
    return GOOD_TOKENS.has(body?.token) ? [204, {}] : [422, {error: {code: 'invalid_link'}}];
  }

  const role = sessions.get(token);
  if (!role) return [401, {}];
  if (path === '/api/v1/session') return [200, session(role)];
  if (path === '/api/v1/auth/logout') {
    if (stuck.has(token)) return [500, {}];
    sessions.delete(token);
    return [200, {}];
  }

  if (path.startsWith('/api/v1/booking/') || path.startsWith('/api/v1/customer/')) {
    if (role !== 'CUSTOMER') return [403, {}];
    if (path.endsWith('/available-dates')) {
      const day = (ahead) => new Date(Date.now() + (ahead * 24 * 60 + 330) * 60_000).toISOString().slice(0, 10);
      const monday = 7 - ((new Date(`${day(0)}T00:00:00Z`).getUTCDay() + 6) % 7);
      return [200, {dates: [day(1), day(2)], open_until: day(monday + 6), next_opening: day(monday)}];
    }
    if (path.endsWith('/availability')) return [200, [{id: 'slot-1', start: `${body.date}T10:00:00+05:30`, end: `${body.date}T10:30:00+05:30`}]];
    if (path.endsWith('/holds')) return [200, {id: 'hold-1', expires_at: new Date(Date.now() + 120_000).toISOString(), total: 500, currency: 'INR', stylist_name: 'Test Stylist', services: ['Haircut']}];
    if (path.endsWith('/release')) return [200, {released: true}];
    // The 2-hour cancellation cutoff has passed.
    if (path.endsWith('/cancel')) return [422, {error: {code: 'cancel_window_closed', message: 'Too late.'}}];
    if (path.endsWith('/appointments')) return [200, full.has(token) ? appointments : []];
    if (path.endsWith('/profile')) return [200, {name: 'Test Customer', email: 'customer@example.test', phone: ''}];
    return [404, {}];
  }

  const dayOff = dayOffResponse(method, path, body, token, role);
  if (dayOff) return dayOff;

  if (role === 'TENANT_ADMIN' && (path === ownerStylistPath || path.startsWith(`${ownerStylistPath}/`))) {
    const response = ownerStylistResponse(method, path, body, token);
    if (response) return response;
  }

  const area = {TENANT_ADMIN: '/api/v1/partner/', STYLIST: '/api/v1/stylist/', SUPER_ADMIN: '/api/v1/admin/'}[role];
  if (full.has(token) && method === 'GET' && area && path.startsWith(area)) {
    return [200, path.endsWith('/dashboard') ? {metrics: fullMetrics} : {rows: fullRows[path] ?? []}];
  }

  const sprint6 = sprint6Routes(method, path, body, role);
  if (sprint6) return sprint6;

  if (role === 'SUPER_ADMIN' && path.startsWith('/api/v1/admin/tenants')) return tenantRoutes(method, path, body);

  if (area && path.startsWith(area)) {
    if (method !== 'GET') return [200, {}];
    return [200, {rows: path.endsWith('/plans') ? [{id: 'plan-1', values: {name: 'Starter', price: 999, billing_interval: 'monthly'}}] : []}];
  }
  return [403, {}];
}

createServer((request, response) => {
  let text = '';
  request.on('data', (chunk) => (text += chunk));
  request.on('end', () => {
    const {pathname} = new URL(request.url, 'http://mock');
    let body;
    try {
      body = text ? JSON.parse(text) : undefined;
    } catch {
      body = undefined;
    }
    const token = request.headers.authorization?.replace(/^Bearer /, '');
    const [status, payload] = handle(request.method, pathname, body, token);
    response.writeHead(status, {'Content-Type': 'application/json'});
    response.end(status === 204 ? undefined : JSON.stringify(payload));
  });
}).listen(port, () => console.log(`Mock backend on http://localhost:${port}`));

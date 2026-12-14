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
};
const screens = {
  TENANT_ADMIN: ['dashboard', 'salon', 'branches', 'categories', 'services', 'stylists', 'staff', 'working-hours', 'holidays', 'customers', 'subscriptions', 'appointments', 'calendar', 'stylist-calendar'],
  STYLIST: ['dashboard', 'appointments', 'calendar', 'availability', 'profile'],
  SUPER_ADMIN: ['dashboard', 'tenants', 'users', 'plans', 'subscriptions', 'categories', 'audit', 'reports', 'settings'],
  CUSTOMER: [],
};
const salons = [
  {
    id: 'e2e-studio', name: 'Lime Test Studio', city: 'Chennai', area: 'Adyar', description: 'Salon used by the end-to-end tests.', rating: 4.5,
    services: [{id: 'svc-cut', name: 'Haircut', category: 'Hair', price: 500, minutes: 30}],
    stylists: [{id: 'sty-1', name: 'Test Stylist', specialty: 'Hair styling', bio: 'Test profile.'}],
  },
  {id: 'e2e-spa', name: 'Ivory Test Spa', city: 'Thanjavur', area: 'Central', description: 'Second test salon.', rating: null, services: [{id: 'svc-spa', name: 'Massage', category: 'Spa', price: 1200, minutes: 60}], stylists: []},
];

/** Salons seen by the Super Admin. Tests add their own, under unique names. */
const tenants = [];

function tenantRoutes(method, path, body) {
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
  Object.assign(tenant.values, body.values);
  return [200, {}];
}

const sessions = new Map();
const stuck = new Set();
/** Every request received, so a test can prove that a refused action never reached the backend. */
const received = [];

function session(role) {
  const prefix = role.toLowerCase();
  return {
    role,
    display_name: `Test ${role}`,
    permissions: screens[role].flatMap((screen) => [`${prefix}.${screen}.read`, `${prefix}.${screen}.write`]),
    ...(role === 'SUPER_ADMIN' ? {mfa_verified: true} : {}),
  };
}

function handle(method, path, body, token) {
  if (path === '/__health') return [200, {ok: true}];
  if (path === '/__requests') return [200, received];
  received.push({method, path, body});

  if (path === '/public/salons') return [200, salons];
  // Lets a test see how a form behaves when saving it fails.
  if (body?.name === 'Fail Test') return [503, {}];
  if (path === '/api/v1/auth/login') {
    const role = roles[body?.email];
    if (!role || body.password !== 'e2e-password-only') return [401, {}];
    const issued = randomUUID();
    sessions.set(issued, role);
    if (body.email === 'stuck@example.test') stuck.add(issued);
    return [200, {access_token: issued, expires_in: 3600}];
  }

  if (path === '/api/v1/auth/password/forgot') return [202, {accepted: true}];
  if (path === '/api/v1/auth/password/reset' || path === '/api/v1/auth/invitations/accept') {
    // LINK_TOKEN in test-data.ts is the only good one.
    return body?.token === 'T'.repeat(43) ? [204, {}] : [422, {error: {code: 'invalid_link'}}];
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
    if (path.endsWith('/availability')) return [200, [{id: 'slot-1', start: `${body.date}T10:00:00+05:30`, end: `${body.date}T10:30:00+05:30`}]];
    if (path.endsWith('/holds')) return [200, {id: 'hold-1', expires_at: new Date(Date.now() + 120_000).toISOString(), total: 500, currency: 'INR'}];
    if (path.endsWith('/release')) return [200, {released: true}];
    if (path.endsWith('/appointments')) return [200, []];
    if (path.endsWith('/profile')) return [200, {name: 'Test Customer', email: 'customer@example.test', phone: ''}];
    return [404, {}];
  }

  if (role === 'SUPER_ADMIN' && path.startsWith('/api/v1/admin/tenants')) return tenantRoutes(method, path, body);

  const area = {TENANT_ADMIN: '/api/v1/partner/', STYLIST: '/api/v1/stylist/', SUPER_ADMIN: '/api/v1/admin/'}[role];
  if (area && path.startsWith(area)) {
    if (method !== 'GET') return [200, {}];
    return [200, {rows: path.endsWith('/plans') ? [{id: 'plan-1', values: {name: 'Starter', price: 999, billing_interval: 'month'}}] : []}];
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
    response.end(JSON.stringify(payload));
  });
}).listen(port, () => console.log(`Mock backend on http://localhost:${port}`));

#!/usr/bin/env node
// T10 (sprint-04): seeds one real, bookable salon (tenant, branch, stylist, service, working
// hours) directly into a real Postgres database via `psql`, for the real-backend E2E run in
// ./t10-real-e2e.spec.ts. This does not touch booking.*, holds or appointments -- only the
// salon-side rows a customer needs to see and book against. Safe to run against a disposable
// database only: it writes real rows, not a mock.
//
// Required environment: PGHOST, PGPORT, PGUSER, PGPASSWORD, PGDATABASE (a real Postgres the
// combined T10 backend has migrated to head). Writes ./seed-output.json with the generated ids.
import {randomUUID} from 'node:crypto';
import {execFileSync} from 'node:child_process';
import {writeFileSync} from 'node:fs';
import {fileURLToPath} from 'node:url';
import {dirname, join} from 'node:path';

const here = dirname(fileURLToPath(import.meta.url));

function psql(sql) {
  const env = {...process.env, PGPASSWORD: process.env.PGPASSWORD};
  return execFileSync(
    'psql',
    ['-h', process.env.PGHOST, '-p', process.env.PGPORT, '-U', process.env.PGUSER,
     '-d', process.env.PGDATABASE, '-v', 'ON_ERROR_STOP=1', '-At', '-c', sql],
    {env, encoding: 'utf8'},
  ).trim();
}

const ids = {
  plan: randomUUID(),
  category: randomUUID(),
  tenant: randomUUID(),
  owner: randomUUID(),
  ownerMembership: randomUUID(),
  stylistUser: randomUUID(),
  stylistMembership: randomUUID(),
  stylist: randomUUID(),
  branch: randomUUID(),
  service: randomUUID(),
};

psql(`INSERT INTO platform.plans (id, name, price, billing_interval)
      VALUES ('${ids.plan}', 'T10 Basic', 100, 'monthly')`);
// Name must be one of features/marketplace/model.ts's fixed `categories` enum (Hair/Skin/
// Nails/Spa/Grooming) -- the web app's marketplace schema rejects any other value, dropping
// the whole salon record ("services.0.category invalid_value") and breaking /book/[id]. The
// name is unique (case-insensitive) across runs against the same disposable database, so
// reuse an existing "Hair" category's id instead of inserting a fresh one each time.
const existingCategory = psql(`SELECT id FROM platform.categories WHERE lower(name) = 'hair' LIMIT 1`);
if (existingCategory) {
  ids.category = existingCategory;
} else {
  psql(`INSERT INTO platform.categories (id, name) VALUES ('${ids.category}', 'Hair')`);
}
psql(`INSERT INTO salon.tenants (id, name, approved_at, subscription_status, plan_id)
      VALUES ('${ids.tenant}', 'T10 Salon ${ids.tenant.slice(0, 8)}', now(), 'active', '${ids.plan}')`);
psql(`INSERT INTO identity.users (id, email, name, phone, status)
      VALUES ('${ids.owner}', '${ids.owner}@example.test', 'T10 Owner', '9000000001', 'active')`);
psql(`INSERT INTO salon.memberships (id, tenant_id, user_id, role, status, accepted_at)
      VALUES ('${ids.ownerMembership}', '${ids.tenant}', '${ids.owner}', 'owner', 'active', now())`);
psql(`INSERT INTO identity.users (id, email, name, phone, status)
      VALUES ('${ids.stylistUser}', '${ids.stylistUser}@example.test', 'T10 Stylist', '9000000002', 'active')`);
psql(`INSERT INTO salon.memberships (id, tenant_id, user_id, role, status, accepted_at)
      VALUES ('${ids.stylistMembership}', '${ids.tenant}', '${ids.stylistUser}', 'stylist', 'active', now())`);
psql(`INSERT INTO salon.stylists (id, tenant_id, membership_id, display_name, active)
      VALUES ('${ids.stylist}', '${ids.tenant}', '${ids.stylistMembership}', 'T10 Stylist', true)`);
psql(`INSERT INTO salon.branches (id, tenant_id, name, city, is_primary)
      VALUES ('${ids.branch}', '${ids.tenant}', 'Main', 'Chennai', true)`);
psql(`INSERT INTO salon.stylist_branches (tenant_id, stylist_id, branch_id)
      VALUES ('${ids.tenant}', '${ids.stylist}', '${ids.branch}')`);
psql(`INSERT INTO salon.services (id, tenant_id, category_id, name, price, duration_minutes)
      VALUES ('${ids.service}', '${ids.tenant}', '${ids.category}', 'Haircut', 300, 30)`);
psql(`INSERT INTO salon.working_hours (tenant_id, weekday, start_minute, end_minute)
      VALUES ('${ids.tenant}', 1, 540, 1080)`); // Monday 09:00-18:00 IST
psql(`INSERT INTO salon.stylist_hours (tenant_id, stylist_id, weekday, start_minute, end_minute)
      VALUES ('${ids.tenant}', '${ids.stylist}', 1, 600, 900)`); // Monday 10:00-15:00 IST

writeFileSync(join(here, 'seed-output.json'), JSON.stringify(ids, null, 2));
console.log(JSON.stringify(ids));

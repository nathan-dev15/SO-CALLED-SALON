import {notFound} from 'next/navigation';
import {termLabel} from '@salon/ui';
import {authorize, readModule} from '../management/repository';
import {activeCategories} from '../tenant-categories/options';
import {CreateTenant} from './create-tenant';

/** "Starter · ₹499.00 for 1 month" */
const planLabel = ({name, price, billing_interval}: Record<string, unknown>) =>
  price === undefined ? String(name) : `${name} · ₹${price} for ${termLabel(String(billing_interval))}`;

export async function CreateTenantPage() {
  const {mod, session} = await authorize('SUPER_ADMIN', 'tenants');
  if (!session.permissions.includes(mod.writePermission)) notFound();
  // Without the plans the salon can still be created; a plan can be given later.
  const plans = session.permissions.includes('super_admin.plans.read') ? await readModule('SUPER_ADMIN', 'plans') : null;
  const categories = await activeCategories();
  return (
    <main className="min-w-0 p-6 max-md:p-4">
      <CreateTenant categories={categories} plans={plans && plans.rows.map((row) => ({id: row.id, label: planLabel(row.values)}))} />
    </main>
  );
}

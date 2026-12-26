import {notFound} from 'next/navigation';
import {AdminShell} from '../../components/admin-shell';
import {signOut} from '../../lib/actions';
import {navFor} from '../management/nav';
import {authorize, readModule} from '../management/repository';
import {CreateTenant} from './create-tenant';

/** "Starter · ₹499.00 monthly" */
const planLabel = ({name, price, billing_interval}: Record<string, unknown>) =>
  price === undefined ? String(name) : `${name} · ₹${price} ${billing_interval}`;

export async function CreateTenantPage() {
  const {mod, session} = await authorize('SUPER_ADMIN', 'tenants');
  if (!session.permissions.includes(mod.writePermission)) notFound();
  // Without the plans the salon can still be created; a plan can be given later.
  const plans = session.permissions.includes('super_admin.plans.read') ? await readModule('SUPER_ADMIN', 'plans') : null;
  return (
    <AdminShell title="Administration" name={session.display_name} role="Super admin" groups={navFor('SUPER_ADMIN', session.permissions)} signOut={signOut}>
      <CreateTenant plans={plans && plans.rows.map((row) => ({id: row.id, label: planLabel(row.values)}))} />
    </AdminShell>
  );
}

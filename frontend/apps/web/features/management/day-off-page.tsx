import {DashboardShell} from '@salon/ui';
import {signOut} from '../../lib/actions';
import {SuspendedBanner} from '../account/suspended-banner';
import {authorize, stylistSalonSuspended} from './repository';
import {listDayOff} from './day-off';
import {DayOffManager} from './day-off-manager';
import {navItems, shellTitle} from './nav';
import {todayIST} from './day-off-model';

const unavailable = <p role="alert">Service unavailable or invalid response. No live data displayed.</p>;

/** The stylist's own days off. The owner's view of a stylist's days lives in features/partner/day-off.tsx. */
export async function DayOffPage({role, query}: {role: 'STYLIST'; query: Record<string, string | string[] | undefined>}) {
  void query;
  const {mod, session} = await authorize(role, 'day-off');
  const today = todayIST();
  const days = await listDayOff({kind: 'self'});
  const body = days ? <DayOffManager days={days} today={today} /> : unavailable;

  return (
    <DashboardShell title={shellTitle(role)} name={session.display_name} items={navItems(role, session.permissions)} signOut={signOut}>
      {stylistSalonSuspended(session) && <SuspendedBanner audience="stylist" />}
      <h1 className="mb-5 text-3xl font-bold">{mod.label}</h1>
      {body}
    </DashboardShell>
  );
}

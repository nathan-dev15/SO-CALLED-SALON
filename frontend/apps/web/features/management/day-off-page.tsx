import Link from 'next/link';
import {DashboardShell} from '@salon/ui';
import {signOut} from '../../lib/actions';
import {SuspendedBanner} from '../account/suspended-banner';
import {authorize, readModule, salonSuspended, stylistSalonSuspended} from './repository';
import {listDayOff} from './day-off';
import {DayOffManager} from './day-off-manager';
import {navItems, screenPath, shellTitle} from './nav';
import {todayIST} from './day-off-model';

const unavailable = <p role="alert">Service unavailable or invalid response. No live data displayed.</p>;

/** `/stylist/day-off` (the stylist's own days) and `/partner/stylist-day-off` (one stylist's days, chosen by the owner). */
export async function DayOffPage({role, query}: {role: 'STYLIST' | 'TENANT_ADMIN'; query: Record<string, string | string[] | undefined>}) {
  const owner = role === 'TENANT_ADMIN';
  const slug = owner ? 'stylist-day-off' : 'day-off';
  const {mod, session, token} = await authorize(role, slug);
  // As on the other owner screens: read from the subscription, and any failure shows no banner.
  const suspended = owner && (await salonSuspended(token));
  const today = todayIST();

  let body;
  let heading = '';
  if (!owner) {
    const days = await listDayOff({kind: 'self'});
    body = days ? <DayOffManager days={days} today={today} /> : unavailable;
  } else {
    const list = await readModule(role, 'stylists', {limit: '50'});
    const stylists = (list?.rows ?? []).filter((row) => row.values.status !== 'disabled');
    const wanted = typeof query.stylist === 'string' ? query.stylist : '';
    const chosen = stylists.find((row) => row.id === wanted) ?? stylists[0];
    heading = chosen ? String(chosen.values.name) : '';
    if (!list) body = unavailable;
    else if (!chosen) body = <p>No stylists to show. Invite a stylist first.</p>;
    else {
      const days = await listDayOff({kind: 'stylist', stylistId: chosen.id});
      body = (
        <>
          <nav aria-label="Choose a stylist" className="mb-5 flex flex-wrap gap-2">
            {stylists.map((row) => (
              <Link
                key={row.id}
                href={`${screenPath(role, slug)}?stylist=${encodeURIComponent(row.id)}`}
                aria-current={row.id === chosen.id ? 'page' : undefined}
                className={`tap flex min-h-11 max-w-full items-center break-words rounded border px-3 py-2 ${row.id === chosen.id ? 'bg-[#20231f] font-bold text-white' : 'bg-white'}`}
              >
                {String(row.values.name)}
              </Link>
            ))}
          </nav>
          <h2 className="mb-3 break-words text-xl font-bold">{heading}</h2>
          {days ? <DayOffManager key={chosen.id} stylistId={chosen.id} days={days} today={today} /> : unavailable}
        </>
      );
    }
  }

  const content = (
    <>
      {suspended && <SuspendedBanner />}
      {stylistSalonSuspended(session) && <SuspendedBanner audience="stylist" />}
      <h1 className="mb-5 text-3xl font-bold">{mod.label}</h1>
      {body}
    </>
  );
  // The owner's menu comes from app/partner/(console)/layout.tsx.
  return owner ? (
    <main className="p-5 md:p-8">{content}</main>
  ) : (
    <DashboardShell title={shellTitle(role)} name={session.display_name} items={navItems(role, session.permissions)} signOut={signOut}>
      {content}
    </DashboardShell>
  );
}

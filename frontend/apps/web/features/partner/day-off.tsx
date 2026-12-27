import Link from 'next/link';
import {EmptyState} from '@salon/ui';
import {authorize, readModule, salonSuspended} from '../management/repository';
import {listDayOff} from '../management/day-off';
import {DayOffManager} from '../management/day-off-manager';
import {todayIST} from '../management/day-off-model';
import {PartnerFrame} from './frame';

const unavailable = <p role="alert" className="ui-card">Service unavailable or invalid response. No live data displayed.</p>;

/** The owner's view of one stylist's days off: a stylist picker, then that stylist's days. */
export async function PartnerDayOff({query}: {query: Record<string, string | string[] | undefined>}) {
  const {mod, token} = await authorize('TENANT_ADMIN', 'stylist-day-off');
  const suspended = await salonSuspended(token);
  const today = todayIST();
  const list = await readModule('TENANT_ADMIN', 'stylists', {limit: '50'});

  let body;
  if (!list) body = unavailable;
  else {
    const stylists = list.rows.filter((row) => row.values.status !== 'disabled');
    const wanted = typeof query.stylist === 'string' ? query.stylist : '';
    const chosen = stylists.find((row) => row.id === wanted) ?? stylists[0];
    if (!chosen) body = <EmptyState title="No stylists yet" body="Invite a stylist before scheduling days off." />;
    else {
      const days = await listDayOff({kind: 'stylist', stylistId: chosen.id});
      body = (
        <div className="grid gap-5">
          <nav aria-label="Choose a stylist" className="flex flex-wrap gap-2">
            {stylists.map((row) => {
              const current = row.id === chosen.id;
              return (
                <Link key={row.id} href={`/partner/stylist-day-off?stylist=${encodeURIComponent(row.id)}`} aria-current={current ? 'page' : undefined}
                  className={`ui-btn ${current ? 'ui-btn-primary' : 'ui-btn-outline'}`}>
                  {String(row.values.name)}
                </Link>
              );
            })}
          </nav>
          <h2 className="ui-display break-words text-xl font-bold">{String(chosen.values.name)}</h2>
          {days ? <DayOffManager key={chosen.id} stylistId={chosen.id} days={days} today={today} /> : unavailable}
        </div>
      );
    }
  }
  return <PartnerFrame title={mod.label} lead="Days each stylist is unavailable." suspended={suspended}>{body}</PartnerFrame>;
}

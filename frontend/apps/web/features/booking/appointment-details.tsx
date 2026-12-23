import {formatPrice} from '../../lib/format';
import type {Appointment} from './model';

/** Who the appointment is with and which services are booked (M4). Shown on the list, the review and the confirmation. */
export function AppointmentDetails({stylistName, services}: {stylistName?: string | null; services?: string[] | null}) {
  if (!stylistName && !services?.length) return null;
  return (
    <dl className="mt-2 space-y-1 text-sm" data-testid="appointment-details">
      {stylistName && (
        <div className="flex gap-2">
          <dt className="font-semibold">Stylist</dt>
          <dd>{stylistName}</dd>
        </div>
      )}
      {!!services?.length && (
        <div className="flex gap-2">
          <dt className="font-semibold">Services</dt>
          <dd>{services.join(', ')}</dd>
        </div>
      )}
    </dl>
  );
}

const time = (iso: string) => new Date(iso).toLocaleString('en-IN', {timeZone: 'Asia/Kolkata', dateStyle: 'medium', timeStyle: 'short'});

/** Labels the wizard as a reschedule and says what stays and what may change (D-018 rules 2 and 3). */
export function ReschedulePanel({current}: {current: Appointment}) {
  return (
    <section aria-labelledby="rescheduling-title" className="rounded-xl border-2 border-[#1f2937] bg-[#f6fbd9] p-5" data-testid="reschedule-panel">
      <h2 id="rescheduling-title" className="text-lg font-bold">Rescheduling</h2>
      <p>
        Current booking: {time(current.start)} IST · {formatPrice(current.total)}
      </p>
      <AppointmentDetails stylistName={current.stylist_name} services={current.services} />
      <p className="mt-2 text-sm">
        Your current services and stylist are selected. You may change either. Unchanged services keep their original price. Changed services use today&apos;s prices. The new total is shown before you confirm.
      </p>
    </section>
  );
}

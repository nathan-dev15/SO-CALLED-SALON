import {formatTime} from '../calendar/dates';
import theme from '../calendar/theme.module.css';
import type {ClosedReason, Slot} from './model';
import {shortDate} from './schedule';
import type {AvailabilityState} from './useAvailability';
import styles from './slot-preview.module.css';

const NOON = 12 * 60;
const REASONS: Record<NonNullable<Slot['reason']>, string> = {past: 'Past', too_soon: 'Too soon', booked: 'Reserved', break: 'Break', blocked: 'Blocked'};

function closedText(reason: NonNullable<ClosedReason>, name: string, service: string, holiday?: string) {
  if (reason === 'past') return 'This date has passed.';
  if (reason === 'too_far') return 'This date is too far ahead for customers to book.';
  if (reason === 'holiday') return holiday ? `The salon is closed for ${holiday}.` : 'The salon is closed.';
  if (reason === 'leave') return `${name} is on leave.`;
  if (reason === 'not_accepting') return `${name} is not taking scheduled appointments.`;
  if (reason === 'service_not_offered') return `${name} does not offer ${service}.`;
  return `${name} does not work on this day.`;
}

export function SlotPreview({state, className}: {state: AvailabilityState; className?: string}) {
  const {data, date, stylist, serviceId, preview, broken, unsaved, closedByDraft, setServiceId} = state;
  const slots = !closedByDraft && preview?.ok ? preview.slots : [];
  const service = data.services.find((s) => s.id === serviceId)?.name ?? 'this service';
  const open = slots.filter((s) => !s.reason).length;
  const groups = [
    {name: 'Morning', slots: slots.filter((s) => s.start < NOON)},
    {name: 'Afternoon and evening', slots: slots.filter((s) => s.start >= NOON)},
  ].filter((g) => g.slots.length > 0);
  const message = data.services.length === 0 ? 'Add a service to see the times.'
    : broken ? 'Fix the working hours to see the times.'
    : closedByDraft ? closedText('closed', stylist.name, service)
    : !preview ? 'Loading times…'
    : !preview.ok ? preview.message
    : preview.closedReason ? closedText(preview.closedReason, stylist.name, service, data.closures.find((c) => c.date === date)?.name)
    : slots.length === 0 ? 'No times to book on this date.'
    : '';

  return (
    <section aria-label="What customers see" className={className}>
      <h2 className="text-xl font-[750] tracking-[-0.025em]">What customers see</h2>
      <p className={theme.muted}>{shortDate(date)}{unsaved && ' · includes unsaved changes'}</p>
      {(state.rulesDirty || state.intervalDirty) && <p className={`text-[13px] ${theme.muted}`}>Booking rule changes show here after you save them.</p>}
      {data.services.length > 0 && (
        <>
          <label htmlFor="preview-service" className="mt-3.5 mb-1.5 block text-[13px] font-[650]">Service</label>
          <select id="preview-service" className={styles.select} value={serviceId} onChange={(e) => setServiceId(e.target.value)}>
            {data.services.map((s) => <option key={s.id} value={s.id}>{s.name} · {s.minutes} min</option>)}
          </select>
        </>
      )}
      {!closedByDraft && preview?.ok && <p className="mt-3 text-[15px]"><strong className={styles.count}>{open}</strong> {open === 1 ? 'start time' : 'start times'} open</p>}
      {message && <p role="status" className={styles.message}>{message}</p>}
      {groups.map((group) => (
        <div key={group.name}>
          <h3 className="mt-3 mb-2 text-[13px] font-bold">{group.name}</h3>
          <ul className={styles.slots}>
            {group.slots.map((slot) => (
              <li key={slot.start} data-open={!slot.reason}>{formatTime(slot.start)}{slot.reason && <small>{REASONS[slot.reason]}</small>}</li>
            ))}
          </ul>
        </div>
      ))}
    </section>
  );
}

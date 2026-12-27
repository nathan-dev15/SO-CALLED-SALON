import {Calendar} from '../../management/calendar';

type Event = {id: string; title: string; start: string; end: string; stylist_id: string; stylist_name: string; status: string};

/** The owner's weekly agenda: a date picker, then the week, styled to match the portal. */
export function CalendarView({events, from, grouped}: {events: Event[]; from: string; grouped: boolean}) {
  return (
    <>
      <form className="ui-card flex flex-wrap items-end gap-3">
        <label className="grid gap-1 text-sm font-medium">
          Week starting
          <input type="date" name="from" defaultValue={from} required className="min-h-11 rounded-xl border border-[color:var(--line)] px-3 py-2" />
        </label>
        <button className="ui-btn ui-btn-primary">View week</button>
      </form>
      <Calendar events={events} from={from} grouped={grouped} dayClass="ui-card min-h-32 p-2" eventClass="my-2 rounded-xl bg-[color:var(--lime)] p-2 text-xs text-[color:var(--ink)]" />
    </>
  );
}

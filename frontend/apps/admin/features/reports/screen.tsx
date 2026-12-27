import Link from 'next/link';
import {money, type RecordRow} from '@salon/ui';
import {readPolicy} from '../fees/read';
import {LinkPager} from '../list/link-pager';
import {ListPage} from '../list/page';
import {PAGE_SIZES, type RawSearchParams} from '../list/query';
import {authorize, readModule} from '../management/repository';
import {Screen} from '../management/screens';
import stats from '../management/screens.module.css';
import {METRICS, SPANS, amount, indiaToday, monthStart, series, type Metric, type Span} from './series';
import {TrendChart} from './trend-chart';
import styles from './reports.module.css';

const BASE = '/dashboard/reports';
const KINDS = {line: 'Line', bar: 'Bar'} as const;

const isoDate = (value: string | string[] | undefined) => (typeof value === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(value) ? value : '');
const pick = <T extends string>(value: string | string[] | undefined, allowed: Record<T, string>, fallback: T): T =>
  typeof value === 'string' && Object.hasOwn(allowed, value) ? (value as T) : fallback;

/** A row of links: the choice is in the address, so it needs no script and survives a reload. */
function Choice<T extends string>({name, label, options, chosen, carry}: {name: string; label: string; options: Record<T, string>; chosen: T; carry: Record<string, string>}) {
  return (
    <nav className={styles.tabs} aria-label={label}>
      {(Object.keys(options) as T[]).map((key) => (
        <Link key={key} href={`${BASE}?${new URLSearchParams({...carry, [name]: key}).toString()}`} aria-current={chosen === key ? 'true' : undefined} scroll={false}>{options[key]}</Link>
      ))}
    </nav>
  );
}

async function waiver(permissions: string[]): Promise<string> {
  if (!permissions.includes('super_admin.fees.read')) return '—';
  const {data} = await readPolicy();
  return data ? (data.launch_waiver ? 'On' : 'Off') : 'Unavailable';
}

export async function ReportsScreen({query}: {query: RawSearchParams}) {
  const {mod, session} = await authorize('SUPER_ADMIN', 'reports');
  const from = isoDate(query.from);
  const to = isoDate(query.to);
  const dates: Record<string, string> = {...(from ? {from} : {}), ...(to ? {to} : {})};
  const span = pick<Span>(query.span, SPANS, 'day');
  const metric = pick<Metric>(query.metric, METRICS, 'bookings');
  const kind = pick<keyof typeof KINDS>(query.view, KINDS, 'line');
  const today = indiaToday();

  // The table follows the date filter. The chart always shows the latest days, weeks or months.
  const [data, history] = await Promise.all([
    readModule('SUPER_ADMIN', 'reports', dates),
    readModule('SUPER_ADMIN', 'reports', {from: monthStart(today, 5), to: today}),
  ]);
  if (!data) {
    return <ListPage title={mod.label} lead="Bookings, revenue and new salons."><p role="alert" className="ui-card ui-pill-bad">Service unavailable or invalid response. No live data displayed.</p></ListPage>;
  }

  const total = (key: string) => data.rows.reduce((sum: number, row: RecordRow) => sum + amount(row, key), 0);
  const period = from || to ? 'selected dates' : 'last 30 days';
  const format = metric === 'revenue' ? money : String;
  const carry = {...dates, span, metric, view: kind};
  const exportParams = new URLSearchParams(dates).toString();

  // Only the table is paged: the totals, the chart and the export cover every row.
  const size = Number(query.per);
  const per = PAGE_SIZES.includes(size) ? size : PAGE_SIZES[0]!;
  const count = data.rows.length;
  const asked = Math.floor(Number(query.page));
  const page = Math.min(asked > 0 ? asked : 1, Math.max(1, Math.ceil(count / per)));
  const shown = data.rows.slice((page - 1) * per, page * per);

  return (
    <ListPage title={mod.label} lead="Bookings, revenue and new salons.">
      <Screen slug="reports" data={{rows: shown}} basePath={BASE} query={dates}
        pager={count > 0 ? <LinkPager basePath={BASE} query={carry} page={page} per={per} total={count} count={shown.length} /> : null} exportHref={`${BASE}/export${exportParams ? `?${exportParams}` : ''}`}>
        <div className={stats.stats}>
          {[
            ['Bookings', String(total('bookings')), period],
            ['Booking revenue', money(total('revenue')), `Completed visits, ${period}`],
            ['New salons', String(total('new_salons')), period],
            ['Platform fees collected', money(0), 'Nothing is charged yet'],
          ].map(([label, value, note]) => (
            <div key={label} className={stats.stat}><span>{label}</span><strong>{value}</strong><small>{note}</small></div>
          ))}
        </div>
        <div className={styles.layout}>
          <section className={styles.card} aria-labelledby="trend-title">
            <div className={styles.head}>
              <h2 id="trend-title">{METRICS[metric]} by {span}</h2>
              <div className={styles.controls}>
                <Choice name="view" label="Chart type" options={KINDS} chosen={kind} carry={carry} />
                <Choice name="span" label="Period" options={SPANS} chosen={span} carry={carry} />
              </div>
            </div>
            <Choice name="metric" label="Measure" options={METRICS} chosen={metric} carry={carry} />
            {history
              ? <TrendChart points={series(history.rows, span, metric, today)} kind={kind} label={`${METRICS[metric]} by ${span}`} format={format} />
              : <p role="alert">The chart could not be loaded. Reload the page.</p>}
          </section>
          <section className={styles.card} aria-labelledby="money-title">
            <h2 id="money-title">Financial distinction</h2>
            <dl className={styles.facts}>
              <div><dt>Booking revenue</dt><dd>{money(total('revenue'))}</dd></div>
              <div><dt>Platform fees collected</dt><dd>{money(0)}</dd></div>
              <div><dt>Launch fee waiver</dt><dd>{await waiver(session.permissions)}</dd></div>
            </dl>
            <p className="ui-muted">Booking revenue belongs to the salons. It is not money the platform received.</p>
          </section>
        </div>
      </Screen>
    </ListPage>
  );
}

import {Chip} from '../availability/controls';
import {OfferCard} from './offer-card';
import type {OfferState, Sort} from './types';
import type {OffersState} from './useOffers';
import shared from './offers-page.module.css';
import styles from './offer-list.module.css';

const FILTERS: (OfferState | 'All')[] = ['All', 'Live', 'Scheduled', 'Paused', 'Ended', 'Blocked'];
const SORTS: {id: Sort; name: string}[] = [
  {id: 'live', name: 'Live first'},
  {id: 'ends', name: 'Ending soonest'},
  {id: 'saving', name: 'Biggest saving'},
  {id: 'name', name: 'Name A to Z'},
];

export function OfferList({state}: {state: OffersState}) {
  const {shown, isEmpty} = state;
  return (
    <div className={shared.page}>
      <div className={styles.head}>
        <div>
          <h1 className={styles.headTitle}>Service offers</h1>
          <p className={styles.headLead}>Discounts, packages and Happy Hours for your salon.</p>
        </div>
        <button type="button" className={shared.btnLime} onClick={state.create}>
          + Create offer
        </button>
      </div>

      <div className={styles.tools}>
        <input
          type="search"
          aria-label="Search offers"
          placeholder="Search offers"
          className={`${shared.field} ${styles.search}`}
          value={state.search}
          onChange={(e) => state.setSearch(e.target.value)}
        />
        <select
          aria-label="Sort offers"
          className={`${shared.field} ${shared.wide}`}
          value={state.sort}
          onChange={(e) => state.setSort(e.target.value as Sort)}
        >
          {SORTS.map((s) => (
            <option key={s.id} value={s.id}>
              {s.name}
            </option>
          ))}
        </select>
      </div>

      <div role="group" aria-label="Status" className={styles.filters}>
        {FILTERS.filter((f) => f !== 'Blocked' || state.count(f) > 0).map((f) => (
          <Chip key={f} pressed={state.filter === f} onClick={() => state.setFilter(f)}>
            {f} {state.count(f)}
          </Chip>
        ))}
      </div>

      {shown.length > 0 && (
        <div className={styles.grid}>
          {shown.map((offer) => (
            <OfferCard key={offer.id} offer={offer} state={state} />
          ))}
        </div>
      )}

      {isEmpty && (
        <div className={styles.empty}>
          <h2 className={styles.emptyTitle}>No offers yet</h2>
          <p className={styles.emptyLead}>Create one in four short steps.</p>
          <button type="button" className={shared.btnLime} onClick={state.create}>
            Create the first offer
          </button>
        </div>
      )}

      {!isEmpty && shown.length === 0 && (
        <div className={styles.noMatch}>
          <p className={styles.noMatchText}>No offers match.</p>
          <button type="button" className={shared.btnPlain} onClick={state.showAll}>
            Show all offers
          </button>
        </div>
      )}

      {state.totalPages > 1 && (
        <nav aria-label="Offer pages" className={styles.pager}>
          <button type="button" className={styles.pageBtn} disabled={state.page <= 1} onClick={() => state.setPage(state.page - 1)} aria-label="Previous page">‹</button>
          {Array.from({length: state.totalPages}, (_, i) => i + 1).map((n) => (
            <button key={n} type="button" className={styles.pageBtn} aria-current={n === state.page ? 'page' : undefined} onClick={() => state.setPage(n)}>{n}</button>
          ))}
          <button type="button" className={styles.pageBtn} disabled={state.page >= state.totalPages} onClick={() => state.setPage(state.page + 1)} aria-label="Next page">›</button>
        </nav>
      )}

      <p className={styles.footnote}>
        Bookings already made keep the price they were booked at, even if you change or pause an offer.
      </p>
    </div>
  );
}

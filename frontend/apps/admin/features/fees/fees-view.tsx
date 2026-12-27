'use client';
import {ConfirmAction, money, StatusBadge} from '@salon/ui';
import {deleteSlab} from './actions';
import type {Slab} from './read';
import {SlabDialog} from './slab-dialog';
import {WaiverToggle} from './waiver-toggle';
import styles from './fees.module.css';

const rupees = (value: string) => money(Number(value));

/** `slabs` come lowest first: each one ends where the next starts. */
export function FeesView({slabs, waiver, canWrite}: {slabs: Slab[]; waiver: boolean; canWrite: boolean}) {
  return (
    <>
      <section className={styles.banner} data-on={waiver || undefined} aria-labelledby="launch-waiver">
        <div className={styles.bannerText}>
          <div className={styles.bannerHead}>
            <h2 id="launch-waiver">Launch waiver</h2>
            <StatusBadge label={waiver ? 'Active' : 'Off'} tone={waiver ? 'ok' : 'muted'} />
          </div>
          <p className={styles.statement}>{waiver ? '100% platform fee waived. No reward or membership consumption.' : 'The launch waiver is off. The slabs below are the configured fee policy.'}</p>
          <p className={styles.bannerHint}>Fee collection is disabled in the MVP. This page stores configuration only; nothing is charged.</p>
        </div>
        {canWrite && <WaiverToggle on={waiver} />}
      </section>

      <div className={styles.sectionHead}>
        <h2>Fee slabs</h2>
        <p>Each slab runs up to where the next one starts.</p>
      </div>
      <ul className={styles.cards}>
        {slabs.map((slab, index) => {
          const number = index + 1;
          const {from_amount: from, fee} = slab.values;
          const next = slabs[index + 1];
          const range = next ? `${rupees(from)} to below ${rupees(next.values.from_amount)}` : `${rupees(from)} and above`;
          return (
            <li key={slab.id} className={styles.slab}>
              <div className={styles.slabHead}>
                <h3>Slab {number}</h3>
                <p className={styles.range}>{range}</p>
              </div>
              <p className={styles.fee}>{rupees(fee)}</p>
              <p className={styles.caption}>platform fee</p>
              {canWrite && (
                <div className={styles.actions}>
                  <SlabDialog slab={slab} number={number} className={styles.edit} />
                  {Number(from) !== 0 && (
                    <ConfirmAction
                      label={`Delete slab ${number}`}
                      question={`Delete the slab for ${range}? The slab below it will cover these amounts.`}
                      confirmLabel="Delete"
                      busyLabel="Deleting…"
                      formLabel={`Confirm deleting slab ${number}`}
                      action={deleteSlab.bind(null, slab.id)}
                    />
                  )}
                </div>
              )}
            </li>
          );
        })}
      </ul>
    </>
  );
}

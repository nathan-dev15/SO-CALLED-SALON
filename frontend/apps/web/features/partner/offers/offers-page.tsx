'use client';

import {OfferList} from './offer-list';
import type {OffersData} from './types';
import {useOffers} from './useOffers';
import type {OffersState, OfferEditorState} from './useOffers';
import styles from './offers-page.module.css';

function OfferEditor(_props: {state: OffersState; editor: OfferEditorState}) {
  return null;
}

export function OffersPage({data, today}: {data: OffersData; today: string}) {
  const state = useOffers(data, today);
  const {editor, notice} = state;
  return (
    <>
      {editor ? <OfferEditor state={state} editor={editor} /> : <OfferList state={state} />}
      <div role="status" className={styles.toastArea}>
        {notice && (
          <div className={styles.toast}>
            <span>{notice.text}</span>
            {notice.undo && (
              <button type="button" className={styles.undo} onClick={state.undo}>
                Undo
              </button>
            )}
            <button
              type="button"
              className={styles.dismiss}
              aria-label="Dismiss"
              onClick={state.dismiss}
            >
              ✕
            </button>
          </div>
        )}
      </div>
    </>
  );
}

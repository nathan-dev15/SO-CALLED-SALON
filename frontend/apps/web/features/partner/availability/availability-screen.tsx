'use client';
import {useEffect, useRef, useState} from 'react';
import Link from 'next/link';
import {formatDate, type DateKey} from '../calendar/dates';
import {Icon} from '../calendar/icon';
import theme from '../calendar/theme.module.css';
import {ProblemNote, Segmented, Switch} from './controls';
import {DateStrip} from './date-strip';
import {HoursPanel, SaveScope} from './hours-panel';
import {LeavePanel} from './leave-panel';
import {RulesPanel} from './rules-panel';
import {SalonSettings} from './salon-settings';
import type {LoadResult} from './model';
import {SlotPreview} from './slot-preview';
import {StylistBar} from './stylist-bar';
import {useAvailability, type Tab} from './useAvailability';
import styles from './availability-screen.module.css';

const TABS: {id: Tab; name: string}[] = [{id: 'hours', name: 'Working hours'}, {id: 'leave', name: 'Leave and blocks'}, {id: 'rules', name: 'Booking rules'}];
const PHONE_TABS: {id: Tab; name: string}[] = [{id: 'hours', name: 'Hours'}, {id: 'leave', name: 'Leave'}, {id: 'rules', name: 'Rules'}, {id: 'preview', name: 'Preview'}];

export function AvailabilityScreen({initial, today, canWrite}: {initial: LoadResult; today: DateKey; canWrite: boolean}) {
  const state = useAvailability(initial, today, canWrite);
  const {tab, date, stylist, saving, notice, failure, hasData, data} = state;
  const [sheetOpen, setSheetOpen] = useState(false);
  const sheet = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    if (sheetOpen && sheet.current && !sheet.current.open) sheet.current.showModal();
  }, [sheetOpen]);
  const closeSheet = () => {
    sheet.current?.close();
    setSheetOpen(false);
  };
  // "Preview" is a phone tab only. Wide screens always show the preview beside the editor.
  const editorTab = tab === 'preview' ? 'hours' : tab;

  return (
    <div className={`${styles.page} ${theme.theme}`} data-tab={tab}>
      <div className="flex flex-wrap items-center justify-between gap-x-5 gap-y-3">
        <div>
          <h1 className={styles.title}>Availability</h1>
          <p className={`mt-1.5 ${theme.muted} ${styles.wide}`}>Working hours, breaks, leave and booking rules for each stylist.</p>
        </div>
        {hasData && (
          <label htmlFor="stylists-edit" className={`min-h-11 cursor-pointer items-center gap-3 font-[650] ${styles.wideFlex}`}>
            Stylists can edit their own
            <Switch id="stylists-edit" checked={data.stylistsCanEdit} disabled={!state.canWrite || !state.ready || state.salonSaving !== null || state.unsure} onChange={state.toggleStylistsCanEdit} />
          </label>
        )}
        {data.stylists.length > 0 && (
          <Segmented label="Calendar view" className={styles.phone} value={state.view === 'Month' ? 'Month' : 'Week'} options={[{id: 'Week', name: 'Week'}, {id: 'Month', name: 'Month'}]} onChange={state.setView} />
        )}
      </div>

      {failure && (
        <div role="alert" className={styles.failure}>
          <p>
            {failure.message}
            {failure.signIn && <> <a href="/partner/login" target="_blank" rel="noopener">Sign in again (opens in a new tab)</a>, then try again.</>}
          </p>
          <button type="button" onClick={state.retry}>Try again</button>
        </div>
      )}
      {state.unsure && (
        <div role="alert" className={styles.failure}>
          <p>We could not check whether it was saved. Reload before saving again. What you typed is still here.</p>
          <button type="button" onClick={() => void state.recheck()}>Reload</button>
        </div>
      )}
      {state.problem?.scope === 'settings' && <ProblemNote {...state.problem} />}
      {!state.ready && !failure && <p role="status" className={styles.notice}>Loading availability…</p>}
      {hasData && data.stylists.length === 0 && (
        <p className={styles.notice}>No stylists yet. <Link href="/partner/stylists">Add a stylist</Link></p>
      )}

      {hasData && data.stylists.length > 0 && (
        <>
          <StylistBar state={state} />

          {state.pending && (
            <div role="alert" className={styles.pending}>
              <strong>You have unsaved changes.</strong>
              <span className="flex gap-2">
                <button type="button" disabled={saving !== null} onClick={state.leavePage}>Discard changes</button>
                <button type="button" className={styles.keep} onClick={state.stay}>Keep editing</button>
              </span>
            </div>
          )}

          <DateStrip state={state} />

          <Segmented label="Settings" className={styles.phone} options={PHONE_TABS} value={tab} onChange={state.setTab} />

          <div className={styles.columns}>
            <section aria-label="Edit availability" aria-busy={saving !== null} className={styles.editor}>
              <div className={styles.editorHead}>
                <div>
                  <h2>{date === state.today ? 'Today' : formatDate(date, {weekday: 'long'})}, {formatDate(date, {day: 'numeric', month: 'short'})}</h2>
                  <p className={theme.muted}>{stylist.name} · {state.hasOwnHours ? 'Own hours for this date' : 'Weekly schedule'}</p>
                </div>
                <Segmented label="Settings" className={styles.wideFlex} options={TABS} value={editorTab} onChange={state.setTab} />
              </div>
              {editorTab === 'hours' && <HoursPanel state={state} />}
              {editorTab === 'leave' && <LeavePanel state={state} />}
              {editorTab === 'rules' && (
                <>
                  <RulesPanel state={state} />
                  <SalonSettings state={state} />
                </>
              )}
            </section>
            <SlotPreview state={state} className={styles.preview} />
          </div>

          {canWrite && tab !== 'preview' && (
            <div className={styles.actionBar}>
              {tab === 'hours' && (
                <>
                  {(state.dirty || state.intervalDirty) && <button type="button" className={styles.secondary} disabled={saving !== null} onClick={state.discard}>Discard</button>}
                  <button type="button" className={styles.primary} disabled={!state.canSave || saving !== null} onClick={() => setSheetOpen(true)}>{saving === 'hours' ? 'Saving…' : 'Save changes'}</button>
                </>
              )}
              {tab === 'leave' && <button type="button" className={styles.primary} disabled={Boolean(state.blockInvalid) || !state.ready || state.locked} onClick={state.submitBlock}>{saving === 'leave' ? 'Blocking…' : 'Block this time'}</button>}
              {tab === 'rules' && <button type="button" className={styles.primary} disabled={!state.canSaveRules || saving !== null} onClick={state.submitRules}>{saving === 'rules' ? 'Saving…' : 'Save booking rules'}</button>}
            </div>
          )}
        </>
      )}

      {sheetOpen && (
        <dialog
          ref={sheet}
          aria-labelledby="save-sheet-title"
          className={styles.sheet}
          onCancel={(e) => { if (saving) e.preventDefault(); }}
          onClose={() => setSheetOpen(false)}
          onClick={(e) => { if (e.target === e.currentTarget && !saving) closeSheet(); }}
        >
          <form
            noValidate
            className="p-4 pb-[calc(18px+env(safe-area-inset-bottom))]"
            onSubmit={(event) => {
              event.preventDefault();
              void state.save().then((done) => { if (done) closeSheet(); });
            }}
          >
            <h2 id="save-sheet-title" className="mt-1 mb-3.5 text-[22px] font-[750] tracking-[-0.03em]">Save availability</h2>
            <fieldset className="min-w-0" disabled={saving !== null}>
              <SaveScope state={state} />
              {state.invalid && <div className="mt-3"><ProblemNote message={state.invalid} /></div>}
              {state.problem?.scope === 'hours' && <div className="mt-3"><ProblemNote {...state.problem} /></div>}
              <div className="mt-4 flex gap-2">
                <button type="button" className={styles.secondary} onClick={closeSheet}>Cancel</button>
                <button type="submit" className={styles.primary} disabled={!state.canSave}>{saving === 'hours' ? 'Saving…' : 'Save'}</button>
              </div>
            </fieldset>
          </form>
        </dialog>
      )}

      <div role="status" className={styles.toastArea}>
        {notice && (
          <div className={styles.toast}>
            <span>{notice.text}</span>
            {notice.undo && <button type="button" className={styles.undo} disabled={state.locked} onClick={state.undo}>Undo</button>}
            <button type="button" className="grid size-11 place-items-center" aria-label="Dismiss" onClick={state.dismiss}><Icon name="close" size={16} weight={2.2} /></button>
          </div>
        )}
      </div>
    </div>
  );
}

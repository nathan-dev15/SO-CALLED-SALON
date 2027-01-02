import {useEffect, useRef, type ReactNode} from 'react';
import {plural} from '../calendar/dates';
import {CustomerPreview} from './customer-preview';
import {DiscountStep} from './discount-step';
import {NameStep} from './name-step';
import {headline, money, shortDay, STEPS} from './rules';
import {ServicesStep} from './services-step';
import type {Step} from './types';
import type {OfferEditorState, OffersState} from './useOffers';
import {WhenStep} from './when-step';
import shared from './offers-page.module.css';
import styles from './offer-editor.module.css';

export function OfferEditor({state, editor}: {state: OffersState; editor: OfferEditorState}) {
  const {draft, step, price, isNew, isDone} = editor;
  const heading = useRef<HTMLHeadingElement>(null);

  useEffect(() => {
    window.scrollTo(0, 0);
    heading.current?.focus({preventScroll: true});
  }, [step]);

  const steps: Record<Step, {name: string; note: string; question: string; help: string; body: ReactNode}> = {
    1: {
      name: 'Services',
      note: price.services.length > 1 ? plural(price.services.length, 'service') : price.names || 'What is on offer',
      question: 'What is on offer?',
      help: 'Pick one service, or several to make a package.',
      body: <ServicesStep services={state.data.services} editor={editor} />,
    },
    2: {
      name: 'Discount',
      note: editor.discountReady ? headline(draft) : 'How much they save',
      question: 'How much do customers save?',
      help: `The regular price is ${money(price.regular)}.`,
      body: <DiscountStep editor={editor} />,
    },
    3: {
      name: 'When and who',
      note: editor.canTest ? `${shortDay(draft.start)} – ${shortDay(draft.end)}` : 'Dates, hours, stylist',
      question: 'When can customers use it?',
      help: 'The whole visit must fit inside the dates and hours you choose.',
      body: <WhenStep team={state.data.stylists} today={state.today} editor={editor} />,
    },
    4: {
      name: 'Name and publish',
      note: draft.name.trim() || 'Final check',
      question: 'Name it and check',
      help: 'This is the last look before customers see it.',
      body: <NameStep stylist={state.stylistName(draft.stylistId)} editor={editor} />,
    },
  };
  const current = steps[step];
  const following = STEPS[step];
  const saveLabel = !isNew ? 'Save and turn on' : draft.start > state.today ? 'Schedule offer' : 'Publish offer';

  return (
    <div className={`${shared.page} ${styles.editor}`}>
      <div className={styles.header}>
        <h1 className={styles.title}>{isNew ? 'Create offer' : 'Edit offer'}</h1>
        <button type="button" className={styles.close} aria-label="Close" onClick={editor.cancel}>
          <span>Close</span>
          <span className={styles.closeIcon}>✕</span>
        </button>
      </div>
      <div aria-hidden="true" className={styles.progress}>
        {STEPS.map((n) => (
          <span key={n} className={`${styles.progressDot} ${n <= step ? styles.progressDotOn : ''}`} />
        ))}
      </div>

      {editor.asking && (
        <div role="alert" className={styles.asking}>
          <strong>Leave without saving this offer?</strong>
          <span className={styles.askingActions}>
            <button type="button" onClick={editor.discard}>Discard</button>
            <button type="button" className={styles.keep} onClick={editor.stay}>Keep editing</button>
          </span>
        </div>
      )}

      <nav aria-label="Steps" className={styles.steps}>
        {STEPS.map((n) => (
          <button
            key={n}
            type="button"
            aria-current={n === step ? 'step' : undefined}
            className={isDone(n) ? styles.done : undefined}
            disabled={!editor.canOpen(n)}
            onClick={() => editor.goTo(n)}
          >
            <span className={styles.number}>{isDone(n) ? '✓' : n}</span>
            <span className={styles.stepContent}>
              <strong className={styles.stepName}>{steps[n].name}</strong>
              <span className={styles.stepNote}>{steps[n].note}</span>
            </span>
          </button>
        ))}
      </nav>

      <div className={styles.columns}>
        <section aria-label={current.question} className={styles.form}>
          <p className={styles.stepText}>Step {step} of 4</p>
          <h2 ref={heading} tabIndex={-1} className={styles.question}>
            {current.question}
          </h2>
          <p className={styles.help}>{current.help}</p>
          {current.body}
          {editor.problem && (
            <p role="alert" className={styles.problem}>
              {editor.problem}
            </p>
          )}
        </section>
        <CustomerPreview
          team={state.data.stylists}
          editor={editor}
          className={step === 4 ? undefined : styles.hidePreview}
        />
        <div className={styles.actions}>
          {step < 4 && (
            <p className={styles.strip}>
              <span className={styles.stripLabel}>Customer pays</span>
              <span>
                {editor.discountReady && (
                  <s className={styles.stripStrike}>{money(price.regular)}</s>
                )}
                <strong className={styles.stripAmount}>
                  {money(editor.discountReady ? price.pay : price.regular)}
                </strong>
              </span>
            </p>
          )}
          <div className={styles.buttons}>
            <button
              type="button"
              className={shared.btnPlain}
              data-last={step === 4 ? 'true' : undefined}
              onClick={editor.back}
            >
              {step === 1 ? 'Cancel' : 'Back'}
            </button>
            {following ? (
              <button type="button" className={shared.btnDark} onClick={editor.next}>
                Next: {steps[following].name.toLowerCase()}
              </button>
            ) : (
              <>
                <button type="button" className={shared.btnPlain} onClick={() => editor.save(false)}>
                  Save paused
                </button>
                <button type="button" className={shared.btnLime} onClick={() => editor.save(true)}>
                  {saveLabel}
                </button>
              </>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}

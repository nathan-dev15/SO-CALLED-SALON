/** Status pills, ported from the prototype's `.pill`. The label is always written out: colour alone never says
    what the state is, for a reader who cannot see it or whose screen renders the tone as grey. */
export type Tone = 'ok' | 'warn' | 'bad' | 'muted' | 'info';
const tones: Record<Tone, string> = {ok: '', warn: 'ui-pill-warn', bad: 'ui-pill-bad', muted: 'ui-pill-muted', info: 'ui-pill-info'};
export function StatusBadge({label, tone = 'muted', dot = false}: {label: string; tone?: Tone; dot?: boolean}) {
  return <span className={`ui-pill ${tones[tone]}`.trimEnd()}>{dot && <span aria-hidden="true" className="ui-pill-dot" />}{label}</span>;
}

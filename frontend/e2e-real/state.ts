import {existsSync, mkdirSync, readFileSync, writeFileSync} from 'node:fs';
import {join} from 'node:path';
import {OUT} from './lib';

/** What one project's run created, kept in a file so a later run can start from a later flow. No secrets: only names. */
export type State = {
  run: string;
  salon1?: string; salon2?: string; salon3?: string;
  owner1?: string; owner2?: string; owner3?: string;
  stylist?: string; stylistName?: string;
  customer?: string; customer2?: string;
  plan?: string;
  service?: string;
  bookingRef?: string;
  [key: string]: string | undefined;
};

export function loadState(project: string): State {
  const file = join(OUT, `state-${project}.json`);
  if (process.env.QA_FRESH !== '1' && existsSync(file)) return JSON.parse(readFileSync(file, 'utf8'));
  return {run: Date.now().toString(36).slice(-6)};
}

export function saveState(project: string, state: State) {
  mkdirSync(OUT, {recursive: true});
  writeFileSync(join(OUT, `state-${project}.json`), JSON.stringify(state, null, 1));
}

// Seeds one real, bookable salon into the real database before the T10 real-backend run.
// See seed-real-salon.mjs for exactly what it inserts and why.
import {execFileSync} from 'node:child_process';
import {join} from 'node:path';

export default function globalSetup() {
  execFileSync('node', [join(__dirname, 'seed-real-salon.mjs')], {
    stdio: 'inherit',
    env: process.env,
  });
}

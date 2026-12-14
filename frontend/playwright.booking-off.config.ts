import {defineConfig} from '@playwright/test';
import base from './playwright.config';

// The same servers with customer booking off, as shipped until Phase 4. Run after the main config, not with it.
export default defineConfig({
  ...base,
  testIgnore: [],
  testMatch: '**/*.booking-off.spec.ts',
  webServer: [base.webServer].flat().map((server) => ({...server!, env: {...server!.env, BOOKING_ENABLED: 'false'}})),
});

// Fake values for the end-to-end run only. None of these is a real credential.
export const WEB_URL = process.env.E2E_WEB_URL ?? 'http://localhost:3000';
export const ADMIN_URL = process.env.E2E_ADMIN_URL ?? 'http://localhost:3001';
export const MOCK_URL = process.env.E2E_MOCK_URL ?? 'http://localhost:8100';
export const PASSWORD = 'e2e-password-only';
export const OTP = '123456';
export const ADMIN_ENTRY = '0123456789abcdef'.repeat(4);
/** A link token the mock backend accepts, and one it reports as expired. */
export const LINK_TOKEN = 'T'.repeat(43);
export const EXPIRED_LINK_TOKEN = 'E'.repeat(43);
/** A second good token, for the screen-fit checks. They run in parallel with the flow specs, and the mock backend keeps
 *  one list of requests, so sharing LINK_TOKEN made a flow spec that counts its own calls see the other spec's. */
export const PAGE_CHECK_TOKEN = 'R'.repeat(43);
export const accounts = {
  customer: 'customer@example.test',
  owner: 'owner@example.test',
  stylist: 'stylist@example.test',
  admin: 'admin@example.test',
  /** A customer whose sign-out the mock backend refuses. */
  stuck: 'stuck@example.test',
  /** Accounts whose lists are long and filled, for the layout tests. */
  fullCustomer: 'full.customer@example.test',
  fullOwner: 'full.owner@example.test',
  fullStylist: 'full.stylist@example.test',
  fullAdmin: 'full.admin@example.test',
} as const;

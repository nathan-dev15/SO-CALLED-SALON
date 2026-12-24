/**
 * Test setup. Sneha owns `src/test/` from M-F1; this is the seed so M-B1 has a runnable
 * example, and so the API client has a base URL in tests without reading a real `.env`.
 */

process.env.EXPO_PUBLIC_API_URL = 'http://api.test';

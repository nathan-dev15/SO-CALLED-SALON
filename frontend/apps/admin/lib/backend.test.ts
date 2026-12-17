import {beforeEach, describe, expect, it, vi} from 'vitest';
import {stubBackend} from '../../../test/stub-backend';
import {backend} from './backend';

const incoming = vi.hoisted(() => ({headers: new Headers(), reads: vi.fn()}));
vi.mock('next/headers', () => ({
  headers: async () => {
    incoming.reads();
    return incoming.headers;
  },
}));

let fetchMock: ReturnType<typeof stubBackend>;

beforeEach(() => {
  fetchMock = stubBackend({SESSION_ENDPOINT: {body: {}}});
  vi.stubEnv('BFF_KEY', '');
  vi.stubEnv('CLIENT_IP_HEADER', '');
  incoming.headers = new Headers();
});

const sent = async (init?: RequestInit) => {
  await backend('SESSION_ENDPOINT', init);
  return (fetchMock.mock.lastCall as unknown as [URL, RequestInit])[1].headers as Headers;
};

describe('caller identity sent to the backend', () => {
  it('sends the server key and keeps the headers of the caller', async () => {
    vi.stubEnv('BFF_KEY', 'test-key');
    const headers = await sent({headers: {Authorization: 'Bearer test-token'}});
    expect(headers.get('X-BFF-Key')).toBe('test-key');
    expect(headers.get('Authorization')).toBe('Bearer test-token');
  });

  it('sends no key header when none is configured', async () => {
    expect((await sent()).has('X-BFF-Key')).toBe(false);
  });

  it('gives every call its own request id and ignores one sent by the browser', async () => {
    incoming.headers = new Headers({'x-request-id': 'from-browser'});
    const first = (await sent()).get('X-Request-ID');
    const second = (await sent()).get('X-Request-ID');
    expect(first).toMatch(/^[0-9a-f-]{36}$/);
    expect(second).not.toBe(first);
  });

  it('trusts no incoming header until a source is configured', async () => {
    incoming.headers = new Headers({'x-forwarded-for': '203.0.113.9', 'x-real-ip': '203.0.113.9', 'x-client-ip': '203.0.113.9'});
    expect((await sent()).has('X-Client-IP')).toBe(false);
    expect(incoming.reads).not.toHaveBeenCalled();
  });

  it.each([
    ['a single address', '203.0.113.7', '203.0.113.7'],
    ['an IPv6 address', '2001:db8::1', '2001:db8::1'],
    ['the entry the proxy appended, not the one the browser sent', '198.51.100.1, 203.0.113.7', '203.0.113.7'],
  ])('forwards %s from the configured header', async (_label, value, expected) => {
    vi.stubEnv('CLIENT_IP_HEADER', 'x-forwarded-for');
    incoming.headers = new Headers({'x-forwarded-for': value});
    expect((await sent()).get('X-Client-IP')).toBe(expected);
  });

  it.each([
    ['is missing', {}],
    ['is empty', {'x-real-ip': ''}],
    ['is not an address', {'x-real-ip': 'unknown'}],
    ['ends in something else', {'x-real-ip': '203.0.113.7, unknown'}],
  ])('sends no client IP when the configured header %s', async (_label, value) => {
    vi.stubEnv('CLIENT_IP_HEADER', 'x-real-ip');
    incoming.headers = new Headers(value as Record<string, string>);
    expect((await sent()).has('X-Client-IP')).toBe(false);
  });
});

describe('record addresses', () => {
  it('appends the suffix to the configured path', async () => {
    await backend('SESSION_ENDPOINT', {}, {}, '/abc/invite');
    expect((fetchMock.mock.lastCall as unknown as [URL])[0].href).toBe('http://backend.test/SESSION_ENDPOINT/abc/invite');
  });
});

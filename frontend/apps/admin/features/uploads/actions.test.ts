import {afterEach, beforeEach, describe, expect, it, vi} from 'vitest';
import {stubBackend} from '../../../../test/stub-backend';
import {completeUpload, presignUpload} from './actions';

const jar = vi.hoisted(() => ({get: vi.fn()}));
vi.mock('next/headers', () => ({cookies: async () => jar, headers: async () => new Headers()}));

const ID = 'abc-123_X';
const presignBody = {upload_id: ID, url: 'https://storage.test/post', fields: {key: 'tmp/x'}, key: 'tmp/x'};
const writer = {role: 'SUPER_ADMIN', mfa_verified: true, permissions: ['super_admin.settings.write']};

beforeEach(() => {
  jar.get.mockReturnValue({value: 'token'});
});
afterEach(() => {
  vi.unstubAllEnvs();
  vi.unstubAllGlobals();
  jar.get.mockReset();
});

describe('presignUpload', () => {
  it('returns the presigned POST for a Super Admin who may write settings', async () => {
    stubBackend({SESSION_ENDPOINT: {body: writer}, UPLOADS_PRESIGN_PATH: {body: presignBody}});
    const result = await presignUpload({filename: 'promo.png', content_type: 'image/png', size: 10});
    expect(result).toMatchObject({ok: true, data: {upload_id: ID, url: 'https://storage.test/post'}});
  });

  it('rejects bad input before any backend call', async () => {
    const fetchMock = stubBackend({SESSION_ENDPOINT: {body: writer}});
    const result = await presignUpload({filename: '', content_type: 'image/png', size: 10});
    expect(result).toEqual({ok: false, error: 'Choose a valid image.'});
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it('refuses a Super Admin who lacks the settings-write permission, after only the session check', async () => {
    const fetchMock = stubBackend({SESSION_ENDPOINT: {body: {role: 'SUPER_ADMIN', mfa_verified: true, permissions: ['super_admin.settings.read']}}, UPLOADS_PRESIGN_PATH: {body: presignBody}});
    expect((await presignUpload({filename: 'a.png', content_type: 'image/png', size: 10})).ok).toBe(false);
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it('refuses a session without MFA', async () => {
    const fetchMock = stubBackend({SESSION_ENDPOINT: {body: {role: 'SUPER_ADMIN', mfa_verified: false, permissions: ['super_admin.settings.write']}}, UPLOADS_PRESIGN_PATH: {body: presignBody}});
    expect((await presignUpload({filename: 'a.png', content_type: 'image/png', size: 10})).ok).toBe(false);
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it('refuses when not signed in, without any backend call', async () => {
    jar.get.mockReturnValue(undefined);
    const fetchMock = stubBackend({SESSION_ENDPOINT: {body: writer}});
    expect((await presignUpload({filename: 'a.png', content_type: 'image/png', size: 10})).ok).toBe(false);
    expect(fetchMock).not.toHaveBeenCalled();
  });
});

describe('completeUpload', () => {
  it('rejects an id with illegal characters before any backend call', async () => {
    const fetchMock = stubBackend({SESSION_ENDPOINT: {body: writer}});
    expect(await completeUpload('../secret')).toEqual({ok: false, error: 'Invalid request.'});
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it('completes an upload addressed by id as a path suffix', async () => {
    const summary = {id: ID, original_name: 'promo.png', content_type: 'image/png', size: 5, created_at: '2026-12-25T00:00:00+00:00'};
    vi.stubEnv('API_BASE_URL', 'http://backend.test');
    vi.stubEnv('SESSION_ENDPOINT', '/SESSION_ENDPOINT');
    vi.stubEnv('UPLOADS_PATH', '/api/v1/uploads');
    const fetchMock = vi.fn(async (input: string | URL | Request) => {
      const url = new URL(input instanceof Request ? input.url : input);
      if (url.pathname === '/SESSION_ENDPOINT') return Response.json(writer);
      if (url.pathname === `/api/v1/uploads/${ID}/complete`) return Response.json(summary);
      return new Response(null, {status: 404});
    });
    vi.stubGlobal('fetch', fetchMock);
    expect(await completeUpload(ID)).toEqual({ok: true, data: summary});
  });
});

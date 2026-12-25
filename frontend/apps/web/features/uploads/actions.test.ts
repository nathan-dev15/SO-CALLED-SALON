import {afterEach, describe, expect, it, vi} from 'vitest';
import {stubBackend} from '../../../../test/stub-backend';
import {completeUpload, listUploads, presignUpload} from './actions';

const jar = vi.hoisted(() => ({get: vi.fn()}));
vi.mock('next/headers', () => ({cookies: async () => jar}));

const UUID = '3f2b8c1e-9d4a-4f6b-8a2c-1e5d7f9b0c3a';
const presignBody = {upload_id: UUID, url: 'https://s3.test/post', fields: {key: 'tmp/x'}, key: 'tmp/x'};

afterEach(() => {
  vi.unstubAllEnvs();
  vi.unstubAllGlobals();
  jar.get.mockReset();
});

describe('presignUpload', () => {
  it('returns the presigned POST for a signed-in uploader', async () => {
    jar.get.mockReturnValue({value: 'token'});
    stubBackend({SESSION_ENDPOINT: {body: {role: 'TENANT_ADMIN'}}, UPLOADS_PRESIGN_PATH: {body: presignBody}});
    const result = await presignUpload({filename: 'a.png', content_type: 'image/png', size: 10});
    expect(result).toMatchObject({ok: true, data: {url: 'https://s3.test/post'}});
  });

  it('rejects bad input before any backend call', async () => {
    jar.get.mockReturnValue({value: 'token'});
    const fetchMock = stubBackend({SESSION_ENDPOINT: {body: {role: 'CUSTOMER'}}});
    const result = await presignUpload({filename: '', content_type: 'image/png', size: 10});
    expect(result.ok).toBe(false);
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it('refuses a role that may not upload, without calling uploads', async () => {
    jar.get.mockReturnValue({value: 'token'});
    const fetchMock = stubBackend({SESSION_ENDPOINT: {body: {role: 'SUPER_ADMIN'}}, UPLOADS_PRESIGN_PATH: {body: presignBody}});
    const result = await presignUpload({filename: 'a.png', content_type: 'image/png', size: 10});
    expect(result).toMatchObject({ok: false});
    expect(fetchMock).toHaveBeenCalledTimes(1); // the session check only
  });

  it('refuses when not signed in', async () => {
    jar.get.mockReturnValue(undefined);
    const fetchMock = stubBackend({SESSION_ENDPOINT: {body: {role: 'CUSTOMER'}}});
    const result = await presignUpload({filename: 'a.png', content_type: 'image/png', size: 10});
    expect(result.ok).toBe(false);
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it('passes a backend refusal through by its code', async () => {
    jar.get.mockReturnValue({value: 'token'});
    stubBackend({
      SESSION_ENDPOINT: {body: {role: 'CUSTOMER'}},
      UPLOADS_PRESIGN_PATH: {status: 422, body: {error: {code: 'file_too_large', message: 'internal'}}},
    });
    const result = await presignUpload({filename: 'a.png', content_type: 'image/png', size: 10});
    expect(result).toMatchObject({ok: false, status: 422, code: 'file_too_large'});
  });
});

describe('listUploads', () => {
  it('returns the caller files', async () => {
    jar.get.mockReturnValue({value: 'token'});
    stubBackend({SESSION_ENDPOINT: {body: {role: 'STYLIST'}}, UPLOADS_PATH: {body: {items: []}}});
    expect(await listUploads()).toEqual({ok: true, data: {items: []}});
  });
});

describe('completeUpload', () => {
  it('rejects a non-uuid id without any backend call', async () => {
    jar.get.mockReturnValue({value: 'token'});
    const fetchMock = stubBackend({SESSION_ENDPOINT: {body: {role: 'CUSTOMER'}}});
    const result = await completeUpload('not-a-uuid');
    expect(result).toEqual({ok: false, error: 'Invalid request.'});
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it('completes an upload addressed by id (suffix path)', async () => {
    jar.get.mockReturnValue({value: 'token'});
    const summary = {id: UUID, original_name: 'a.png', content_type: 'image/png', size: 5, created_at: '2026-12-25T00:00:00+00:00'};
    vi.stubEnv('API_BASE_URL', 'http://backend.test');
    vi.stubEnv('SESSION_ENDPOINT', '/SESSION_ENDPOINT');
    vi.stubEnv('UPLOADS_PATH', '/api/v1/uploads');
    const fetchMock = vi.fn(async (input: string | URL | Request) => {
      const url = new URL(input instanceof Request ? input.url : input);
      if (url.pathname === '/SESSION_ENDPOINT') return Response.json({role: 'CUSTOMER'});
      if (url.pathname === `/api/v1/uploads/${UUID}/complete`) return Response.json(summary);
      return new Response(null, {status: 404});
    });
    vi.stubGlobal('fetch', fetchMock);
    const result = await completeUpload(UUID);
    expect(result).toEqual({ok: true, data: summary});
  });
});

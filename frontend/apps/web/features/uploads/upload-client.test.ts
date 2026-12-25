import {describe, expect, it, vi} from 'vitest';
import {MAX_UPLOAD_BYTES, checkFile, performUpload} from './upload-client';
import type {PresignResponse, Result, UploadSummary} from './model';

const asFile = (name: string, type: string, size: number) =>
  ({name, type, size}) as unknown as File;

describe('checkFile', () => {
  it.each([
    ['photo.jpg', 'image/jpeg', 'image/jpeg'],
    ['photo.JPG', 'image/jpeg', 'image/jpeg'],
    ['photo.png', 'image/png', 'image/png'],
    ['doc.pdf', 'application/pdf', 'application/pdf'],
    ['photo.png', '', 'image/png'], // browser sent no type
  ])('accepts %s', (name, type, expected) => {
    const result = checkFile(asFile(name, type, 100));
    expect(result).toEqual({ok: true, data: {content_type: expected}});
  });

  it('rejects an unsupported extension', () => {
    expect(checkFile(asFile('evil.gif', 'image/gif', 100)).ok).toBe(false);
  });

  it('rejects a type that disagrees with the name', () => {
    expect(checkFile(asFile('photo.png', 'image/jpeg', 100)).ok).toBe(false);
  });

  it('rejects an empty file', () => {
    expect(checkFile(asFile('photo.png', 'image/png', 0)).ok).toBe(false);
  });

  it('rejects a file over 5 MiB', () => {
    expect(checkFile(asFile('photo.png', 'image/png', MAX_UPLOAD_BYTES + 1)).ok).toBe(false);
  });
});

describe('performUpload', () => {
  const summary: UploadSummary = {
    id: 'u1', original_name: 'a.png', content_type: 'image/png', size: 5, created_at: '2026-12-25T00:00:00+00:00',
  };
  const presigned: Result<PresignResponse> = {
    ok: true,
    data: {upload_id: 'u1', url: 'https://s3.test/post', fields: {key: 'tmp/u1', policy: 'p'}, key: 'tmp/u1'},
  };
  const file = () => new File([new Uint8Array([1, 2, 3])], 'a.png', {type: 'image/png'});

  it('validates, presigns, POSTs to S3 and completes', async () => {
    const presign = vi.fn(async () => presigned);
    const complete = vi.fn(async () => ({ok: true as const, data: summary}));
    const fetchImpl = vi.fn<typeof fetch>(async () => new Response(null, {status: 204}));

    const result = await performUpload(file(), {presign, complete, fetchImpl});

    expect(result).toEqual({ok: true, data: summary});
    expect(presign).toHaveBeenCalledWith({filename: 'a.png', content_type: 'image/png', size: 3});
    const [url, init] = fetchImpl.mock.calls[0]!;
    expect(url).toBe('https://s3.test/post');
    const body = init!.body as FormData;
    expect(body.get('key')).toBe('tmp/u1');
    expect(body.get('file')).toBeInstanceOf(File);
    expect(complete).toHaveBeenCalledWith('u1');
  });

  it('stops at a rejected file without presigning', async () => {
    const presign = vi.fn();
    const complete = vi.fn();
    const result = await performUpload(asFile('x.gif', 'image/gif', 10), {
      presign: presign as never, complete: complete as never,
    });
    expect(result.ok).toBe(false);
    expect(presign).not.toHaveBeenCalled();
  });

  it('returns the presign error and never uploads', async () => {
    const presign = vi.fn(async () => ({ok: false as const, error: 'nope'}));
    const fetchImpl = vi.fn();
    const result = await performUpload(file(), {presign, complete: vi.fn() as never, fetchImpl: fetchImpl as never});
    expect(result).toEqual({ok: false, error: 'nope'});
    expect(fetchImpl).not.toHaveBeenCalled();
  });

  it('reports a failed S3 upload and does not complete', async () => {
    const complete = vi.fn();
    const fetchImpl = vi.fn(async () => new Response(null, {status: 403}));
    const result = await performUpload(file(), {presign: vi.fn(async () => presigned), complete: complete as never, fetchImpl});
    expect(result.ok).toBe(false);
    expect(complete).not.toHaveBeenCalled();
  });
});

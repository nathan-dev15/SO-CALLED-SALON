'use server';
import {z} from 'zod';
import {request} from './repository';
import {downloadResponse, presignResponse, uploadList, uploadSummary} from './model';

const uuid = z.uuid();
const presignInput = z.object({
  filename: z.string().min(1).max(255),
  content_type: z.string().min(1).max(255),
  size: z.number().int().positive(),
});

const invalid = {ok: false as const, error: 'Invalid request.'};

export async function presignUpload(input: unknown) {
  const p = presignInput.safeParse(input);
  if (!p.success) return {ok: false as const, error: 'Choose a valid file.'};
  return request('UPLOADS_PRESIGN_PATH', presignResponse, {body: p.data});
}

export async function completeUpload(input: unknown) {
  const p = uuid.safeParse(input);
  if (!p.success) return invalid;
  return request('UPLOADS_PATH', uploadSummary, {method: 'POST', suffix: `/${p.data}/complete`});
}

export async function listUploads() {
  return request('UPLOADS_PATH', uploadList, {method: 'GET'});
}

export async function uploadViewUrl(input: unknown) {
  const p = uuid.safeParse(input);
  if (!p.success) return invalid;
  return request('UPLOADS_PATH', downloadResponse, {method: 'GET', suffix: `/${p.data}`});
}

export async function uploadDownloadUrl(input: unknown) {
  const p = uuid.safeParse(input);
  if (!p.success) return invalid;
  return request('UPLOADS_PATH', downloadResponse, {method: 'GET', suffix: `/${p.data}/download`});
}

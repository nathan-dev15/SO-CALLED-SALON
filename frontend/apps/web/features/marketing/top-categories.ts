import 'server-only';
import {cache} from 'react';
import {z} from 'zod';
import {backend} from '../../lib/backend';

/** `GET /public/tenant-categories`: up to five business types the Super Admin gave a picture. */
const schema = z.object({
  items: z.array(z.object({id: z.uuid(), name: z.string().min(1), image_url: z.url({protocol: /^https?$/})})),
});

export type TopCategory = z.infer<typeof schema>['items'][number];

/** The home page always renders: any failure leaves the section out. */
export const getTopCategories = cache(async (): Promise<TopCategory[]> => {
  try {
    const response = await backend('API_TENANT_CATEGORIES_PATH');
    if (!response.ok) return [];
    return schema.parse(await response.json()).items.slice(0, 5);
  } catch {
    return [];
  }
});

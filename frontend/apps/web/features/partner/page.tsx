import {ManagementPage} from '../management/page';

type Query = Record<string, string | string[] | undefined>;

/** An owner screen. A screen without a view of its own is still drawn by the general management page. */
export async function PartnerPage({slug, query}: {slug: string; query: Query}) {
  return <ManagementPage role="TENANT_ADMIN" slug={slug} query={query} />;
}

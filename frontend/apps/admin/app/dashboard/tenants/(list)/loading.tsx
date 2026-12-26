import {TENANTS_HEADING} from '../../../../features/salons/tenants-screen';
import {ListSkeleton} from '../../../../features/list/skeleton';

export default function Loading() {
  return <ListSkeleton {...TENANTS_HEADING} />;
}

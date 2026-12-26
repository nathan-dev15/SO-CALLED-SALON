import {STYLISTS_HEADING} from '../../../features/stylists/screen';
import {ListSkeleton} from '../../../features/list/skeleton';

export default function Loading() {
  return <ListSkeleton {...STYLISTS_HEADING} />;
}

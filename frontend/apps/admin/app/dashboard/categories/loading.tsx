import {CATEGORIES_HEADING} from '../../../features/categories/screen';
import {ListSkeleton} from '../../../features/list/skeleton';

export default function Loading() {
  return <ListSkeleton {...CATEGORIES_HEADING} />;
}

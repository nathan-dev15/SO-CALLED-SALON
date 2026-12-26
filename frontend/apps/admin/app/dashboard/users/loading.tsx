import {USERS_HEADING} from '../../../features/users/screen';
import {ListSkeleton} from '../../../features/list/skeleton';

export default function Loading() {
  return <ListSkeleton {...USERS_HEADING} />;
}

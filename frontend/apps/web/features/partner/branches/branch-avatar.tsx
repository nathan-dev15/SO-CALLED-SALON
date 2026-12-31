import {initials} from './model';
import styles from './branches.module.css';

/** The logo from our own origin (img-src 'self'), or the branch's initials in the existing avatar style. */
export function BranchAvatar({id, name, logo}: {id: string; name: string; logo: string}) {
  return (
    <span className={`ui-avatar ${styles.avatar}`} aria-hidden="true">
      {logo ? <img src={`/partner/branch-image/${id}?v=${encodeURIComponent(logo)}`} alt="" /> : initials(name)}
    </span>
  );
}

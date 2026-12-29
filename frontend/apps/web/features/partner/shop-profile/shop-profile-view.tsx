import {DeleteAccountPanel} from '../../account/delete-account-panel';
import {ListingPreview} from './listing-preview';
import type {Category, Listing, ShopProfile} from './model';
import {ShopProfileForm} from './shop-profile-form';
import styles from './shop-profile.module.css';

function ReadOnlyDetails({profile}: {profile: ShopProfile}) {
  const details: [label: string, value: string][] = [
    ['Logo', profile.logo_upload_id ? 'Added' : ''],
    ['Banner', profile.banner_upload_id ? 'Added' : ''],
    ['Shop name', profile.name],
    ['Category', profile.category],
    ['Address', profile.address],
    ['Area', profile.area],
    ['City', profile.city],
    ['State', profile.state],
    ['PIN code', profile.postal_code],
    ['Phone', profile.phone],
    ['Available chairs', profile.chairs ? String(profile.chairs) : 'Not stated'],
    ['Description', profile.description],
  ];
  return (
    <section aria-labelledby="business-details-heading" className={`ui-card ${styles.details}`}>
      <h2 id="business-details-heading" className={styles.cardTitle}>Business details</h2>
      <dl className={styles.values}>
        {details.map(([label, value]) => (
          <div key={label}>
            <dt className={styles.quiet}>{label}</dt>
            <dd className={styles.value}>{value || '—'}</dd>
          </div>
        ))}
      </dl>
    </section>
  );
}

type Props = {profile: ShopProfile | undefined; categories: Category[] | null; listing: Listing; canWrite: boolean};

/** The Shop profile screen: the details beside what customers see, and the close-account panel below. */
export function ShopProfileView({profile, categories, listing, canWrite}: Props) {
  return (
    <>
      {profile
        ? (
          <div className={styles.columns}>
            {canWrite ? <ShopProfileForm profile={profile} categories={categories} /> : <ReadOnlyDetails profile={profile} />}
            <ListingPreview profile={profile} listing={listing} />
          </div>
        )
        : <p className="ui-card">No shop profile yet.</p>}
      <DeleteAccountPanel kind="TENANT_ADMIN" />
    </>
  );
}

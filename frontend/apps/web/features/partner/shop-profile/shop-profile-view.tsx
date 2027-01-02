import {DeleteAccountPanel} from '../../account/delete-account-panel';
import {ListingPreview} from './listing-preview';
import type {Category, Listing, ShopProfile} from './model';
import {ShopProfileForm} from './shop-profile-form';
import styles from './shop-profile.module.css';

function DetailSection({heading, items}: {heading: string; items: [string, string][]}) {
  return (
    <section className={`ui-card ${styles.section}`}>
      <h2 className={styles.cardTitle}>{heading}</h2>
      <dl className={styles.values}>
        {items.map(([label, value]) => (
          <div key={label}>
            <dt className={styles.quiet}>{label}</dt>
            <dd className={styles.value}>{value || '—'}</dd>
          </div>
        ))}
      </dl>
    </section>
  );
}

function ReadOnlyDetails({profile}: {profile: ShopProfile}) {
  return (
    <div role="region" aria-label="Business details" className={styles.details}>
      <DetailSection heading="Photos" items={[['Logo', profile.logo_upload_id ? 'Added' : ''], ['Banner', profile.banner_upload_id ? 'Added' : '']]} />
      <DetailSection heading="Basics" items={[['Shop name', profile.name], ['Category', profile.category], ['Description', profile.description]]} />
      <DetailSection heading="Location and contact" items={[['Address', profile.address], ['Area', profile.area], ['City', profile.city], ['State', profile.state], ['PIN code', profile.postal_code], ['Phone', profile.phone]]} />
      <DetailSection heading="Capacity" items={[['Available chairs', profile.chairs ? String(profile.chairs) : 'Not stated']]} />
    </div>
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

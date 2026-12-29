'use client';
import {useState, type ReactNode} from 'react';
import {formatLocation} from '../../marketplace/model';
import type {ImageKind, Listing, ShopProfile} from './model';
import {SalonIllustration} from './salon-illustration';
import styles from './shop-profile.module.css';

/** The address of a saved image. The id only makes a new image a new address; the route does not read it. */
export const savedImage = (kind: ImageKind, uploadId: string) => `/partner/salon-image/${kind}?v=${encodeURIComponent(uploadId)}`;

/** A saved image, or `fallback` when there is none or it cannot be loaded. */
function SavedImage({kind, uploadId, className, fallback}: {kind: ImageKind; uploadId: string; className?: string; fallback: ReactNode}) {
  const [failed, setFailed] = useState('');
  if (!uploadId || failed === uploadId) return fallback;
  return <img src={savedImage(kind, uploadId)} alt={`Shop ${kind}`} className={className} onError={() => setFailed(uploadId)} />;
}

const notes: Record<Exclude<Listing, 'listed'>, string> = {
  not_listed: 'Your shop is not on the marketplace yet. It appears once it is approved and has a city, at least one service and at least one stylist.',
  unknown: 'We could not check whether your shop is on the marketplace. Reload the page to try again.',
};

/** How customers see the shop. It shows saved data, never what is being typed. */
export function ListingPreview({profile, listing}: {profile: ShopProfile; listing: Listing}) {
  const about = [profile.category, formatLocation(profile)].filter(Boolean).join(' · ');
  return (
    <section aria-labelledby="listing-preview-heading" className={`ui-card ${styles.preview}`}>
      <SavedImage kind="banner" uploadId={profile.banner_upload_id} className={styles.banner} fallback={<SalonIllustration className={styles.banner} />} />
      <h2 id="listing-preview-heading" className={styles.cardTitle}>Marketplace preview</h2>
      <div className={styles.shop}>
        <SavedImage kind="logo" uploadId={profile.logo_upload_id} className={styles.shopLogo} fallback={null} />
        <div className={styles.shopText}>
          <p className={styles.shopName}>{profile.name}</p>
          {about && <p className={styles.quiet}>{about}</p>}
        </div>
      </div>
      {listing === 'listed'
        ? (
          <a href={`/salons/${encodeURIComponent(profile.listing_id)}`} target="_blank" rel="noopener" className={`ui-btn ui-btn-outline ${styles.wide}`}>
            Preview listing<span className="ui-sr-only"> (opens in a new tab)</span>
          </a>
        )
        : <p className={styles.note}>{notes[listing]}</p>}
    </section>
  );
}

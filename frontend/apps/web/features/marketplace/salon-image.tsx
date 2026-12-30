'use client';
import {useState} from 'react';
import type {ImageKind} from './model';

/**
 * A salon's logo or banner, served by app/salon-image. Decorative: the salon name is always text beside it.
 * `className` gives the frame its size, so nothing moves while the image loads or after it fails.
 */
export function SalonImage({salonId, kind, lazy, className}: {salonId: string; kind: ImageKind; lazy?: boolean; className: string}) {
  const [failed, setFailed] = useState(false);
  return (
    <span className={`block overflow-hidden ${className}`}>
      {!failed && (
        // eslint-disable-next-line @next/next/no-img-element
        <img
          // `loading` must come before `src`, or some browsers start the download at once.
          loading={lazy ? 'lazy' : undefined}
          src={`/salon-image/${encodeURIComponent(salonId)}/${kind}`}
          alt=""
          // White behind a logo with a transparent background.
          className={`size-full object-cover ${kind === 'logo' ? 'bg-white' : ''}`}
          onError={() => setFailed(true)}
          // An image that failed before the page became interactive sends no error event that we can hear.
          ref={(image) => {
            if (image?.complete && image.naturalWidth === 0) setFailed(true);
          }}
        />
      )}
    </span>
  );
}

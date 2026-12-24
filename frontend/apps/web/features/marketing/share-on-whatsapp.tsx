'use client';

import {useEffect, useState} from 'react';

/** WhatsApp's own link format for sharing text: https://wa.me/?text=<percent-encoded text>. WhatsApp then asks who should get it. */
const whatsappLink = (text: string) => `https://wa.me/?text=${encodeURIComponent(text)}`;

/**
 * "Share on WhatsApp" for a page of this site. The message holds the page's address. With SITE_URL set (`site`) the address
 * is known on the server; without it the address of the page itself is read in the browser, so the link always works.
 * Nothing is loaded from WhatsApp: the link only opens WhatsApp when it is clicked.
 */
export function ShareOnWhatsApp({name, place, path, site}: {name: string; place?: string; path: string; site?: string}) {
  const message = `${name}${place ? `, ${place}` : ''} on SO-CALLED SALON`;
  const [href, setHref] = useState(whatsappLink(site ? `${message}: ${site}${path}` : message));
  useEffect(() => {
    if (!site) setHref(whatsappLink(`${message}: ${window.location.origin}${path}`));
  }, [site, message, path]);

  return (
    <a
      href={href}
      target="_blank"
      rel="noopener noreferrer"
      className="tap inline-flex w-fit items-center gap-2 rounded-full border-2 border-current px-5 py-2 font-semibold"
    >
      <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
        <path d="M4 20l1.3-4.2A8 8 0 1 1 8.4 18.8L4 20z" />
        <path d="M9 9.5c.3 2.6 2.4 4.7 5 5l1.2-1.3-2-1-.8.7c-.8-.3-1.7-1.2-2-2l.7-.8-1-2L9 9.5z" />
      </svg>
      Share on WhatsApp{' '}
      <span className="sr-only">(opens in a new tab)</span>
    </a>
  );
}

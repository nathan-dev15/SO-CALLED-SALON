'use client';
import {useEffect, useRef, useState} from 'react';

/**
 * Reads the one-time token from the address fragment and removes it from the address bar.
 * `undefined` until the fragment has been read, `null` when it holds no usable token.
 */
export function useLinkToken(shape: RegExp = /^[A-Za-z0-9_-]{43}$/) {
  const found = useRef<string | null | undefined>(undefined);
  const [token, setToken] = useState<string | null | undefined>(undefined);
  useEffect(() => {
    if (found.current === undefined) {
      const value = new URLSearchParams(window.location.hash.slice(1)).get('token');
      found.current = value && shape.test(value) ? value : null;
    }
    // Deferred: the Next.js router starts tracking history calls in an effect that runs after this one.
    // Replacing the address earlier would let the router write the fragment back.
    const timer = setTimeout(() => {
      if (window.location.hash) window.history.replaceState(null, '', window.location.pathname + window.location.search);
      setToken(found.current);
    });
    return () => clearTimeout(timer);
  }, []);
  return token;
}

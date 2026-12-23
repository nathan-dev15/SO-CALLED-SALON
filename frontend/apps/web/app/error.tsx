'use client';
import {ErrorNotice} from './error-notice';

// Catches what a page or a nested layout throws. `retry` asks Next.js to fetch and render the segment again.
export default function ErrorPage({error, retry}: {error: unknown; retry: () => void}) {
  return <ErrorNotice error={error} retry={retry} />;
}

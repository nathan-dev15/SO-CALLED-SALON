'use client';
import './globals.css';
import {ErrorNotice} from './error-notice';

// Replaces the root layout when that layout itself fails, so it brings its own <html> and <body>, its own
// stylesheet and (metadata is not available here) its own <title>.
export default function GlobalError({error, retry}: {error: unknown; retry: () => void}) {
  return (
    <html lang="en">
      <body>
        <title>Something went wrong | SO-CALLED SALON</title>
        <ErrorNotice error={error} retry={retry} />
      </body>
    </html>
  );
}

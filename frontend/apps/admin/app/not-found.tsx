import type {Metadata} from 'next';

// The admin root and unknown paths answer 404 on purpose. This page is plain so that the built-in
// Next.js 404 page, which writes an inline style, is never used and style-src can stay strict.
export const metadata: Metadata = {title: 'Not found', robots: {index: false, follow: false}};

export default function NotFound() {
  return (
    <main>
      <h1>Not found</h1>
    </main>
  );
}

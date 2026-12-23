'use client';

/**
 * What a visitor sees when a page fails with an error nobody handled; without it Next.js shows its own unbranded
 * page. Plain links, not the marketplace header: that reads server-only settings and cannot run in a client
 * component, and a full page load is the surest way out of a broken page. The error message is never shown, only
 * the digest, which Next.js creates so that the server log can be matched.
 */
export function ErrorNotice({error, retry}: {error: unknown; retry: () => void}) {
  const digest = typeof error === 'object' && error !== null && 'digest' in error && typeof error.digest === 'string' ? error.digest : undefined;
  return (
    <main className="mx-auto max-w-4xl px-6 py-5">
      <a href="/" className="tap text-xl font-black">SO-CALLED <span className="text-[#63752b]">SALON</span></a>
      <div role="alert" className="my-8 rounded-2xl bg-amber-100 p-8">
        <h1 className="mb-3 text-3xl font-bold">Something went wrong</h1>
        <p className="mb-6">We could not show this page. Please try again, or go back to the home page.</p>
        <div className="flex flex-wrap gap-3">
          <button type="button" onClick={() => retry()} className="rounded-full bg-[#20231f] px-6 py-3 text-white">Try again</button>
          <a href="/" className="tap inline-block rounded-full border border-[#20231f] px-6 py-3">Home</a>
        </div>
        {digest && <p className="mt-4 text-sm">Reference: {digest}</p>}
      </div>
    </main>
  );
}

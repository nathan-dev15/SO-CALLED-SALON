# Uploaded files are publicly readable — decision record

**Date:** 2026-12-25
**Decided by:** Product Owner (Shanmuga)
**Raised by:** Team Lead, who recommended against it and proposed two safer designs

## The decision

Finished uploads under `SCPRO/*` are **anonymously readable**. Their URLs are
permanent, carry no token and never expire. Anyone who learns a URL can read
that file, forever, without signing in.

## What was offered instead, and declined

1. **Revocable share links** (recommended) — the bucket stays private; the owner
   mints a per-file token with an expiry and a revoke switch.
2. **A separate `public/` prefix** for salon branding only, leaving customer
   uploads private.
3. Both of the above.

The Product Owner chose permanent public read for all finished uploads, with the
consequences below stated in advance.

## What this means, plainly

- **No revocation.** Once a URL is out, the only way to withdraw it is to delete
  the object. There is no "unshare".
- **Search engines can index these files** if a URL ever appears on a public page,
  in a sitemap, or in a `Referer` header.
- **Anything a customer uploads becomes world-readable** once it is accepted —
  reference photos, forms, and anything else they choose to send. The product
  must not ask customers for identity documents, bank details, medical notes or
  any other sensitive document while this stands.
- URLs are **unguessable but not secret**: the key is
  `SCPRO/{user_id}/images/{upload_id}.{ext}`, two random UUIDs. Guessing one is
  not realistic; being forwarded one is.

## What is still protected

- **Images are stored without hidden details.** An accepted JPEG or PNG is written again from
  its pixels: GPS position, camera details, comments and trailing bytes are dropped, and the
  longest side is at most 2400 pixels. A PDF is stored exactly as sent. Images accepted before
  2026-12-30 were stored as sent and keep whatever they carried.
- `tmp/*` is **private**. Unchecked bytes are never anonymously readable, and
  `Storage.public_url` refuses any key outside `SCPRO/`.
- **Listing is still owner-only.** `GET /api/v1/uploads` returns the caller's own
  files and nothing else; row-level security enforces this in the database. No
  endpoint lets anyone enumerate another account's files.
- **Only ready files resolve.** `GET /api/v1/public/uploads/{id}` answers 404 for
  a pending or rejected upload.
- **Uploading still needs a session** and still passes full content validation.
- Block Public Access keeps `BlockPublicAcls` and `IgnorePublicAcls` **on**: access
  is granted by one reviewed bucket policy, never by per-object ACLs.

## Before this ships beyond dev

- [ ] Say so in the privacy policy and in the upload screen, so a customer knows
      the file they are attaching will be publicly reachable.
- [ ] Put a `robots.txt` at the bucket root disallowing everything, to keep
      crawlers off the objects (see AWS_SETUP.md).
- [ ] Revisit if the product ever needs to accept a sensitive document; that
      requires the share-link design instead.

## Reversing it

Delete the bucket policy statement and turn `BlockPublicPolicy` and
`RestrictPublicBuckets` back on. Every public URL stops working immediately; the
signed owner-only endpoints (`/uploads/{id}` and `/uploads/{id}/download`) keep
working untouched, because they were never dependent on public read.

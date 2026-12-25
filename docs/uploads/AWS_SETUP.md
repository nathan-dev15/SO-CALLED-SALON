# Uploads — AWS setup (phase 1)

What a person with AWS access must create for the image/PDF upload feature. The
application never holds long-lived keys in code, Git, the frontend or chat;
boto3 reads credentials from the environment or (in production) the instance
role. This document is instructions for you to apply in the AWS console/CLI — it
does **not** create anything itself, and nothing here was run for you.

> ⚠️ If an AWS access key was ever pasted into a chat, an email or a ticket,
> treat it as compromised: deactivate it in IAM and issue a new one. A pasted
> secret cannot be "unseen".

Region used below: **ap-south-1** (Mumbai). Replace `YOUR_BUCKET` throughout with
the bucket for the environment you are setting up — the dev bucket is
`scpro-s3-dev`; production gets a separate bucket and its own IAM role, so the
templates below stay generic on purpose.

---

## 1. The bucket

Create one S3 bucket per environment (`scpro-s3-dev` for dev).

Key layout the app uses:

```
tmp/{user_id}/{uuid}                 # temporary, before the content check — PRIVATE
SCPRO/{user_id}/images/{uuid}.{ext}  # final, checked bytes — PUBLICLY READABLE
```

> **Finished files are world-readable.** This is a Product Owner decision of
> 2026-12-25; read `PUBLIC_FILES.md` in this folder for what it means and how to
> undo it. `tmp/` stays private either way.

**Block Public Access** — leave the two ACL settings on, turn the two policy
settings off so the policy below can take effect:

| Setting | Value |
|---|---|
| BlockPublicAcls | **ON** — access comes from one reviewed policy, never per-object ACLs |
| IgnorePublicAcls | **ON** |
| BlockPublicPolicy | **OFF** |
| RestrictPublicBuckets | **OFF** |

**Bucket policy** — anonymous read of finished files only. It grants nothing on
`tmp/*`, so unchecked bytes are never exposed:

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Sid": "PublicReadFinishedUploads",
      "Effect": "Allow",
      "Principal": "*",
      "Action": "s3:GetObject",
      "Resource": "arn:aws:s3:::YOUR_BUCKET/SCPRO/*"
    }
  ]
}
```

**Keep crawlers out.** Public objects can be indexed if a URL ever leaks into a
page or a `Referer` header. Upload a `robots.txt` to the bucket root with
`Content-Type: text/plain`, so the bucket's own hostname disallows everything:

```
User-agent: *
Disallow: /
```

## 2. Lifecycle rule — expire abandoned temporary objects

Add a lifecycle rule so anything left in `tmp/` is deleted after 1 day (an
upload that was presigned but never completed). Console: S3 → bucket →
Management → Lifecycle rules → Create rule.

- Name: `expire-tmp`
- Prefix filter: `tmp/`
- Action: **Expire current versions of objects**, **1 day** after creation.

Equivalent JSON (`aws s3api put-bucket-lifecycle-configuration`):

```json
{
  "Rules": [
    {
      "ID": "expire-tmp",
      "Status": "Enabled",
      "Filter": { "Prefix": "tmp/" },
      "Expiration": { "Days": 1 }
    }
  ]
}
```

## 3. Bucket CORS — allow the browser's direct upload

The browser POSTs the file straight to S3 with the presigned POST, so the
bucket must allow it from the site's origins. Console: S3 → bucket →
Permissions → Cross-origin resource sharing (CORS).

```json
[
  {
    "AllowedMethods": ["POST", "GET"],
    "AllowedOrigins": ["https://app.YOUR_DOMAIN", "https://admin.YOUR_DOMAIN"],
    "AllowedHeaders": ["*"],
    "ExposeHeaders": ["ETag"],
    "MaxAgeSeconds": 3000
  }
]
```

Add `http://localhost:3000` (or the dev port) to `AllowedOrigins` for local
development only. Downloads (`GET`) use the presigned URL; `GET` is included so
the browser can display an image inline.

## 4. IAM — least privilege for the API's identity

The API's role/user needs only: put/get/delete objects under the two prefixes,
and nothing else (no bucket-wide list, no delete of the bucket, no policy
changes). Attach this policy to the role the API runs as (an instance role in
production; a dedicated IAM user with an access key only where a role is not
possible).

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Sid": "UploadsObjectAccess",
      "Effect": "Allow",
      "Action": ["s3:PutObject", "s3:GetObject", "s3:DeleteObject"],
      "Resource": [
        "arn:aws:s3:::YOUR_BUCKET/tmp/*",
        "arn:aws:s3:::YOUR_BUCKET/SCPRO/*/images/*"
      ]
    }
  ]
}
```

That is the whole surface: the app writes to `tmp/*`, reads it back, writes the
checked bytes to `SCPRO/*/images/*`, and deletes the temporary object. It never
lists the bucket and cannot touch any other prefix.

## 5. Application settings (environment only)

Set these on the API server (never commit them):

| Variable | Example | Meaning |
|---|---|---|
| `UPLOADS_S3_BUCKET` | `scpro-s3-dev` (dev) | Enables uploads when set; unset = feature off |
| `UPLOADS_S3_REGION` | `ap-south-1` | Bucket region (Mumbai) |
| `UPLOADS_S3_ENDPOINT_URL` | *(unset)* | Only for a local S3 stand-in (e.g. MinIO); leave unset for real AWS |

Credentials: provide via the instance role (production) or the standard AWS
environment variables / shared config for a dedicated IAM user. They are **not**
application settings.

## 6. Testing against a real bucket

1. Rotate/create the IAM key if needed; export AWS credentials in your shell
   (or use an instance role).
2. `export UPLOADS_S3_BUCKET=scpro-s3-dev UPLOADS_S3_REGION=ap-south-1`
   (dev bucket; production gets its own bucket and its own IAM role)
3. Start the API; sign in as a customer or partner.
4. `POST /api/v1/uploads/presign` with `{filename, content_type, size}` → you
   get `{upload_id, url, fields, key}`.
5. From the browser (or curl) POST the file to `url` with the returned `fields`
   plus the file — it lands at `tmp/{user}/{uuid}`.
6. `POST /api/v1/uploads/{upload_id}/complete` → the server reads, validates,
   writes the final object and returns the ready summary (or a 422 with a clear
   code if the bytes are not a valid JPEG/PNG/PDF ≤5 MiB).
7. `GET /api/v1/uploads` lists your ready files; `GET /api/v1/uploads/{id}` and
   `/download` return 1-hour presigned URLs.

Expected failures to confirm: a >5 MiB file (422 `file_too_large`), a PDF
renamed to `.jpg` (422 `content_type_mismatch`), another user's id (404).

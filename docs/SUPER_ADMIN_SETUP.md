# Creating the first Super Admin

The Super Admin approves salons, manages plans and reads reports. The account is created from the
server's command line: there is no sign-up page or API for it. The command is
[`backend/app/cli.py`](../backend/app/cli.py), tested in `tests/integration/test_super_admin.py`.

## Before you start

`backend/.env` needs `OPERATOR_DATABASE_URL` and `MFA_ENCRYPTION_KEY` (the other keys in
`.env.example` are needed to run the API). Generate any missing key with
`python -c "import secrets; print(secrets.token_urlsafe(32))"`.

**Keep `MFA_ENCRYPTION_KEY` safe and unchanged.** It encrypts the authenticator secret. If it is lost
or replaced, every Super Admin must be reset with `reset-super-admin`. Use the same value everywhere
the API runs.

## Create the account

```bash
cd backend
python -m app.cli create-super-admin --email you@yourdomain.com --name "Your Name"
```

1. Type a password when asked, then repeat it. The password rules are the same as for any account.
2. The command prints an `otpauth://` link **once**. Add it to an authenticator app (scan it as a QR
   code, or paste the link into the app). It is not shown again.
3. Sign in at the admin app (port 3001) with the email, the password and the six-digit code.

The email must be new: a Super Admin account has no other role. Use a dedicated address.

## Lost password or phone

```bash
python -m app.cli reset-super-admin --email you@yourdomain.com
```

This sets a new password and a new authenticator secret, and ends every session of that account.

## Safety

The command prints no password and writes none to disk. Run it on a machine you trust, and do not
paste its output into chat, tickets or logs: the link contains the authenticator secret.

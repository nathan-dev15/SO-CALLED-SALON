# Sprint 3 integration QA

**FE3-05 and the focused invitation checks passed on 2026-12-15.** Tested `integration/S3-trial` at `4958dd087c39efb29c5779e7dbe83c0d81b49d8f`. Independent sprint QA on `development` awaits integration approval and handover.

## Executed checks

| Check | Result |
| --- | --- |
| Fresh Compose startup | `docker compose up --build -d --wait` passed with QA-specific image tags, loopback ports, and a fresh database volume. The migrator exited 0 and the database, API, web and admin services were healthy. The database reported Alembic revision `0006`. |
| Live test discovery | `corepack pnpm exec playwright test -c playwright.sprint-03-live.config.ts --list` collected one Chromium test. |
| FE3-05 live Chromium journey | `corepack pnpm exec playwright test -c playwright.sprint-03-live.config.ts` passed its one test in 3 minutes. The local worker wrote one invitation email. The browser verified Super Admin sign-in, owner invitation acceptance, branch contact edits, service and stylist setup, and a pending salon absent from discovery. After approval, the listing appeared with its address, callable phone, service, and stylist. |
| Invitation concurrency | Three existing pytest cases passed in 24.20 seconds on a separate disposable PostGIS server. They covered two simultaneous acceptances, stylist deactivation during acceptance, and an owner accepting during email correction. The existing Starlette deprecation warning appeared. |

The focused backend cases came from `backend/tests/db/test_invitations.py::test_two_parallel_accepts_give_one_success`, `backend/tests/integration/test_invitations.py::test_stylist_deactivation_and_invitation_acceptance_can_run_together`, and `backend/tests/integration/test_invitations.py::test_an_owner_who_accepts_during_email_correction_keeps_their_membership`.

The live check used synthetic accounts and the local file sender. The standard browser suite, wider backend suite, and provider email delivery fall outside this integration run.

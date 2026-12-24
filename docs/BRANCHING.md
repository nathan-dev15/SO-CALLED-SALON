# Branches

| Branch | Environment | Who changes it |
|---|---|---|
| `main` | Production | Shanmuga approves a merge from `uat` |
| `uat` | Pre-production | Shanmuga approves a merge from `development` |
| `development` | Team integration and QA | Arjun merges a finished sprint branch, after Shanmuga confirms |
| `sprint/NN...` | One per sprint, created from `development` | Arjun merges approved tasks |
| `feat/<task-id>-short-name` | One per task, created from the sprint branch | The assigned developer |

Flow: task branch → sprint branch → `development` → `uat` → `main`.

1. At sprint start, create `sprint/NN` from `development`. Sprint 1 uses `sprint/01-integration`.
2. Developers work on task branches. Arjun merges a task only after review and passing unit tests.
3. When every task is approved, merge the sprint branch into `development`. QA runs there once.
4. When QA passes, Shanmuga approves the move to `uat`; after checking it there, the move to `main`.
5. A QA fix goes through a task branch into `development`. Never commit directly to `uat` or `main`.
6. An urgent production fix starts from `main`, and is merged back into `main`, `uat` and `development`.

These rules are not enforced by Git or GitHub yet (see also the push rule below). Environments for `uat` and production do not exist yet.

## Pushing and merging

Remote `origin`: `https://github.com/nathan-dev15/SO-CALLED-SALON`.

| Action | Needs Shanmuga's confirmation |
|---|---|
| Work, commit and push on sprint and task branches during an approved sprint | No |
| Merge task branches into their sprint branch after review | No |
| Merge or rebase into `development`, `uat` or `main` | **Yes, every time.** The yes covers pushing that merge |

Never force-push `development`, `uat` or `main`. The first push of all three on 2026-12-13 was a one-time instruction.

## Mobile app branches

Decided by Arjun on 2026-12-24; the Product Owner delegated the engineering choice. One
repository, and **no long-lived mobile branch, ever.**

| Branch | Purpose | Who changes it |
|---|---|---|
| `feat/mobile-*`, `fix/mobile-*` | One per mobile task, created from `development` | The assigned mobile developer |
| `release/mobile-<version>` | **Short-lived**, one per store submission, created from `development` | Deepak, for release fixes only |
| `mobile-v<version>` (tag) | Marks the exact commit submitted to a store | Arjun, at submission |

The mobile app shares `development`, `uat` and `main` with the web product. `uat` and `main`
keep their existing meaning: the **web** product's pre-production and production. What is live
in a store is recorded by a tag, not by a branch.

**Why there is no `mobile/development`.** This repository already shows what a long-lived
parallel line does here: `sprint/04-booking` forked before the migrations were renumbered and
can no longer be merged at all. A second permanent line would drift the same way, and every
backend change the app needs would have to be merged or cherry-picked twice. A short-lived
release branch cannot drift, because it is deleted within days.

**Release flow.** Cut `release/mobile-1.0.0` from `development` when the release candidate is
ready. Only release fixes go on it. Tag `mobile-v1.0.0` at submission, merge the branch back
into `development`, delete it. The merge back needs the Product Owner's approval like any
other merge into `development`.

**CI.** Path filters, so the mobile tests run only when the mobile folder changed and web
merges never wait for them.

### Two rules that outlive the branch

1. **A released build lives on phones for months.** A web deploy replaces itself; a store
   build does not. Once a version is live, `/api/v1` must keep working for it until those
   users update: add fields, never change the meaning of an existing one, and never remove
   one, without checking which released builds still read it.
2. **The package and bundle identifier can never be changed.** Apple's own documentation says
   the bundle ID cannot be changed after a build is uploaded to App Store Connect — the only
   remedy is a new app record, which means a new listing and the loss of every rating and
   install. The same holds for a Google Play package name in practice, though I could not
   confirm that on Google's own help pages. Treat the identifier as permanent from the first
   upload.

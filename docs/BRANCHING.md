# Branches

| Branch | Environment | Who changes it |
|---|---|---|
| `main` | Production | Shanmuga approves a merge from `uat` |
| `uat` | Pre-production | Shanmuga approves a merge from `development` |
| `development` | Team integration and QA | Arjun merges a finished sprint branch |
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

## Pushing to GitHub

Remote `origin`: `https://github.com/nathan-dev15/SO-CALLED-SALON`.

- Claude and other agents push only `development` and sprint or task branches.
- Agents never push `uat` or `main`. Those change on GitHub, by Shanmuga, for example through a pull request.
- The first push of `main`, `uat` and `development` on 2026-12-13 was a one-time instruction from Shanmuga.



# Sprint 1 plan

**Status: approved and in progress.**

**Objective:** a frontend that builds and is tested, with the defects that need no backend fixed, and the backend contract and data rules written down.

## Sequence

1. **Foundation** (must be verified before any Sprint 1 code task): F-01 to F-04. F-05 runs alongside and blocks only backend work.
2. **Backend documents** (S1-01, S1-02, S1-03; Vikram, Karthik, Surya): design the replacement backend (D-009). S1-03 follows S1-01 and S1-02.
3. **Frontend**, after F-04: S1-04 to S1-10. Priya, Meera, Ananya. S1-07 comes before S1-05.

At most three teammates run at once. Arjun assigns the next unblocked task as soon as one is approved.

**Size:** foundation 6 points, Sprint 1 26 points (S = 1, M = 3, L = 5). These are relative complexity, not dates.

## Not in this sprint

Backend implementation, migrations, payments, notifications, calendar redesign, branch support and rate limiting (needs the backend or a gateway decision).

## Done when

Sprint branch merged into `development` ([branches](../../BRANCHING.md)); foundation verified; every unblocked task approved by Arjun; type check, build, unit and end-to-end tests pass on the integration branch; [QA_HANDOVER.md](QA_HANDOVER.md) completed; Divya and Rahul then run QA once for the whole sprint and write the sprint QA and bug reports in this folder.

## Risks

[Risk register](../../RISK_REGISTER.md): R1, R6, R7, R12 and R15 affect this sprint.

## Progress on 2026-12-13, 22:07

| Task | Developer | State |
|---|---|---|
| F-01 to F-05, S1-01, S1-02, S1-03, S1-07 | Arjun, Priya, Vikram, Karthik, Surya | Approved |
| S1-06, S1-10 | Ananya | Committed, not reviewed |
| S1-08, S1-09 | Ananya | In progress |
| S1-05 | Meera | In progress, not committed |
| S1-04 | Priya | Not started, waiting for a free slot |

9 of 15 items approved. Remaining order: review Ananya and Meera, S1-04, merge into `sprint/01-integration`, confirm with Shanmuga before merging into `development`, then QA once.


**Update:** all tasks approved. Next: merge into `development` (needs confirmation), then QA once.

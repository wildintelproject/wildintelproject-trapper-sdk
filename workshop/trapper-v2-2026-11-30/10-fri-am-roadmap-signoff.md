# Fri 4 Dec, 11:30–13:30 — Wrap-up, roadmap & sign-off

**Goal:** approve the Final Proposal and agree the execution roadmap.
**Output:** approved TRAPPER v2 Final Proposal + implementation roadmap.

> The milestones are made of problems of the master document,
> [`TRAPPER_API_IMPROVEMENTS.md`](../../TRAPPER_API_IMPROVEMENTS.md), by number, with the priority the triage (Thu PM)
> gave them. When one is done in Trapper, it moves to the *Done* list of the master document.

## Agenda

| Time | Block |
|---|---|
| 11:30 | Milestones and timeline |
| 12:20 | Ownership & governance |
| 13:00 | Formal sign-off & next steps |

## What was agreed to solve in the new API (from the triage of Thursday)

<!-- agreed -->
*(Filled in from the triage of Thu PM: the rows whose session said "yes", by final priority.)*
<!-- /agreed -->

## 1. Milestone sketch (to adjust)

| Milestone | Content | Exit criteria | Target |
|---|---|---|---|
| M0 — Stabilise `/api/v2/` | The **Critical** rows of the triage: transition and versioning (#80), naming before release (#87), task endpoint (#9), package cache (#67), error texts (#81), stale count (#78), `pk` tiebreaker (#71), privacy (#36, #70), import checks (#56, #57, #75, #76, #85), package collections (#73) | SDK e2e suite green on the new API with datasets 1 & 2 | |
| M1 — Conventions | The conventions of Mon PM: error envelope (#5, #21, #89), parameters (#26, #38, #39, #82, #83), empty ≠ error (#31, #48), types and relations (#14, #20, #23, #24, #30, #62, #65), public schema (#84) | Checklist of Mon PM all ✔ in the OpenAPI | |
| M2 — AI API | AI providers, pipelines and runs (#86), provenance and confidence (#61, #62, #64) | Lifecycle steps 6–7 via API | |
| M3 — Write API | Classification write/approve/bulk (#53); imports (#8, #12); core CRUD (#1, #2, #6, #7, #17, #22, #27, #34, #42) | Lifecycle steps 1–9 via API, no web scraping | |
| M4 — Client migration (DRF already removed in the branch) | Migration note, shims or cut-over date, SDK/trapper-tools/R on `/api/v2/` | Known clients on `/api/v2/` only | |
| UX track | Prioritised UX items of Wed AM | | |

Sprint breakdown (2-week sprints):

| Sprint | Dates | Items | Owner |
|---|---|---|---|
| S1 | | | |

## 2. Ownership & governance

| Deliverable | Technical lead | Reviewer | Notes |
|---|---|---|---|
| API v2 (Ninja) | | | |
| TrapperAI integration | | | |
| UX v2 | | | |
| Python SDK (`wildintel-trapper-sdk`) alignment | | | follows `/api/v2/`, e2e as acceptance tests |
| Camtrap DP compliance | | | |

Governance proposals:

- The OpenAPI schema is versioned in the repo; any change to it is reviewed by the client maintainers (SDK).
- A shared sandbox (`refactor-api-ninja` + test datasets) and the SDK e2e suite run in CI as contract tests.
- `TRAPPER_API_IMPROVEMENTS.md` entries become tracker issues on Trapper's GitLab, labelled by milestone.
- Check-in cadence: ☐ weekly ☐ bi-weekly; channel: ________.

## 3. Sign-off

| Name | Role | Approves (Y/N) | Conditions |
|---|---|---|---|
| | | | |

**Next steps (owner, date):**

1.
2.
3.

## What the SDK side commits to after sign-off (our own follow-up)

- Finish SDK ninja phase 2 (issue #134: tables, exports, package, uploads, project deployments on `/api/v2/`).
- Make `sort_by=pk` and the new error model the default on ninja; drop the workarounds Trapper fixes.
- Update `TRAPPER_API_IMPROVEMENTS.md` with the week's checks (the ❔ column) and the agreed decisions.
- Offer the e2e suite + datasets as contract tests for Trapper's CI.

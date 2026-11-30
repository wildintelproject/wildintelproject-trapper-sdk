# Fri 4 Dec, 09:30–11:30 — Cross-review & final validation

**Goal:** joint line-by-line review of the proposal; technical feasibility and coherence.
**Output:** finalised, team-reviewed TRAPPER v2 Proposal ready for sign-off.

> Every decision of the proposal points to a problem of the master document,
> [`TRAPPER_API_IMPROVEMENTS.md`](../../TRAPPER_API_IMPROVEMENTS.md), by its number, and every **Critical** row of the
> triage table (Thu PM) has a decision, an owner and a milestone. A change agreed here is written back to the session
> document where the decision was taken.

## What was agreed to solve in the new API (from the triage of Thursday)

<!-- agreed -->
*(Filled in from the triage of Thu PM: the rows whose session said "yes", by final priority.)*
<!-- /agreed -->

## Agenda

| Time | Block |
|---|---|
| 09:30 | Line-by-line walk (sections 2–6 of the proposal) |
| 10:30 | Feasibility & scope check |
| 11:00 | Final text refinements |

## 1. Review rules

- One reviewer per section who did **not** write it.
- Each comment is tagged: **[blocker]** (cannot sign as is), **[change]**, **[nit]**, **[question]**.
- A decision recorded in the proposal must point to its evidence (issue #, sandbox check, session note).

## 2. Coherence checklist

API conventions

- [ ] The error envelope, pagination and ordering rules of §2 are applied in every endpoint of §4–§6.
- [ ] No proposed endpoint uses a verb in the path or a `GET` with side effects (#13).
- [ ] Every proposed write says which role may do it (matrix of Monday).
- [ ] Every async operation returns a task id with the same task-status endpoint (#9).
- [ ] Field names follow Camtrap DP where one exists; confidence is a 0–1 number everywhere (#62).

Data model

- [ ] One box shape (#56, #75) used by import, AI results, export and UI.
- [ ] The species of an import are checked against the classificator (#85).
- [ ] Provenance of AI rows (model, version, config) is in the model **and** the export.
- [ ] Final vs prediction rule is the same in the TrapperAI spec (§5) and the classification API (§6).

Compatibility

- [ ] The deprecation plan for the DRF routes gives clients a date and a period with both APIs.
- [ ] Every DRF route used by known clients (SDK: 68 old routes) has a `/api/v2/` counterpart or a documented removal.
- [ ] Breaking data changes (species text, confidence) are listed in a migration note.

Scope

- [ ] Every Critical item has an owner and fits in the release milestone.
- [ ] No Future item is silently required by a Critical one.
- [ ] The UX improvements marked "needs API change" are in the API backlog.

## 3. Edge cases to settle in the text

| Edge case | Decision |
|---|---|
| Empty project / empty filter on a table or export | |
| Classification import with unknown species / unknown resource / bad box | |
| Re-running AI on already classified resources | |
| Two users disagree on a resource (no final yet) | |
| Package requested for a project with no admin (#68) | |
| A user who loses a role: what happens to their classifications and tokens | |
| Resources in more than one collection / project (#73) | |
| Timezones of deployments and of `date_recorded` | |

## Output

Comment log:

| # | Section | Tag | Comment | Resolution |
|---|---|---|---|---|
| | | | | |

Proposal status at 11:30: ☐ ready for sign-off ☐ ready with listed changes ☐ not ready

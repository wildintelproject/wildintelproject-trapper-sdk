# TRAPPER v2 & OpenAPI v2 — working session documents

Working documents for the 5-day session of **30 November – 4 December 2026**. One file per session. Each document
starts from the **problems already found in Trapper v1 (1.7.4) and v2 (2.0.0a2)** while building
`wildintel-trapper-sdk`, and asks, for each one, **whether the new API (Django Ninja, `refactor-api-ninja`, 2.0.0a4,
`/api/v2/`) fixes it, improves it, leaves it as it was or makes it worse**.

**Start here: [00-live-check-2026-11-29.md](00-live-check-2026-11-29.md)** — the state of `/api/v2/` on the latest
image (built 27 Nov), checked live on 29 Nov: what changed (DRF already removed), and the status of every issue.
Schema: [openapi-v2.html](openapi-v2.html) (open in a browser) and [openapi-v2.json](openapi-v2.json).

| Day | Session | Document |
|---|---|---|
| Mon 30 Nov, 10:00 | Refactor architecture overview (API Ninja) | [01-mon-am-architecture.md](01-mon-am-architecture.md) |
| Mon 30 Nov, 14:30 | OpenAPI v2 schemas & data contracts | [02-mon-pm-schemas-contracts.md](02-mon-pm-schemas-contracts.md) |
| Tue 1 Dec, 09:30 | Audit I: core data & sandbox | [03-tue-am-core-audit.md](03-tue-am-core-audit.md) |
| Tue 1 Dec, 14:30 | TrapperAI & classification model | [04-tue-pm-trapperai.md](04-tue-pm-trapperai.md) |
| Wed 2 Dec, 10:00 | Global vision & UX v2 *(not API)* | [05-wed-am-ux.md](05-wed-am-ux.md) |
| Wed 2 Dec, 14:30 | Audit II: classification & export | [06-wed-pm-classification-export.md](06-wed-pm-classification-export.md) |
| Thu 3 Dec, 09:30 | Real-world use cases & automation | [07-thu-am-use-cases.md](07-thu-am-use-cases.md) |
| Thu 3 Dec, 14:30 | Consolidation & proposal drafting | [08-thu-pm-consolidation.md](08-thu-pm-consolidation.md) |
| Fri 4 Dec, 09:30 | Cross-review & final validation | [09-fri-am-cross-review.md](09-fri-am-cross-review.md) |
| Fri 4 Dec, 11:30 | Wrap-up, roadmap & sign-off | [10-fri-am-roadmap-signoff.md](10-fri-am-roadmap-signoff.md) |

## Sources

- `TRAPPER_API_IMPROVEMENTS.md` (repo root): **78 numbered issues** (#1–#78; #72 unused) with problem, proposal and
  what the SDK does. The numbers in these documents (*#26*) are those issues, not GitHub issues.
- `TRAPPER_API_ENDPOINTS.md`: every route of v1, v2 and ninja, and which SDK component calls it.
- SDK GitHub issues: #26 (tracking), #99 (analysis of the new API, advantages/drawbacks), #134 (SDK ninja phase 2).
- e2e runs of the SDK against the three versions with two datasets (dataset 1 "Doñana", dataset 2 "Cabañeros 2025",
  640 images, 600 user + 66 AI classifications).
- `wildintel-ai-worker` (TrapperAI worker: models, thresholds).

## Status legend used in every document

| Mark | Meaning on the new API (`/api/v2/`, 2.0.0a4) |
|---|---|
| ✅ Solved | checked live: the problem is gone |
| 🟡 Partly | improved, but something is left (or only documented) |
| ❌ Open | checked live: still there (often now *documented* by Trapper, not fixed) |
| ⬇️ Worse | regression against v2 2.0.0a2 |
| ❔ To check | not checked on ninja yet — **a task for the sandbox slots** |

**The goal of the week is to improve the new API (v2-ninja).** The problems were found on v1, v2 and the new API; each
session takes its problems grouped by what the new API already did with them (already solved, solved partly, still to
solve) and decides whether the new API has to solve the rest. Thursday collects those decisions in one triage, and
Friday turns the "yes" into the roadmap.

**The master document is `TRAPPER_API_IMPROVEMENTS.md`** (repo root): every problem found, numbered (#1-#89),
written in full for v1, v2 and the new API, each with a real example (request and answer) and a proposal. The session
documents only list the numbers that belong to each session and what to ask or check; the problem itself is described
there. A new problem found in a session goes to that file first, with the next number.

Figures (88 issues, numbered #1-#89 without #72; new API = the 27 Nov image): ✅ 10 solved · 🟡 20 partly ·
❌ 50 open · ⬇️ 1 worse · ❔ 7 not checked. Proposed triage: 19 critical, 47 desirable, 12 future, 10 keep. On 25 Nov
(18 Nov image, 77 issues) the new API had 2 · 3 · 17 · 1 with 54 unchecked.

## Sandbox

```bash
uv run python cli.py trapper up ninja --name ninja-ds1 --port-offset 3000    # http://localhost:11280, dataset 1 (Doñana)
export T=http://localhost:11280
export H="Authorization: Token $(jq -r .tokens.sdktest ../../dev/trapper/.state/v2-ninja-ds1/seed.json)"
alias tget='curl -s -H "$H"'
tget $T/api/v2/openapi.json > openapi-v2.json       # the schema needs a token
```

- Accounts (password `wildintel-sdk-test`): `sdktest` (superuser, admin of the project), `rp_staff`, `ana` (expert),
  `luis` and `rp_user` (collaborators), `plainuser` (no role). Tokens in `seed.json`.
- The seed scripts (`uv run python cli.py trapper seed`) **do not work on this build** (they use DRF and the old routes);
  dataset 1 was seeded on 25 Nov and migrated. Dataset 2 cannot be seeded until the SDK gets ninja phase 2 (#134).
- The package cache of project 1 is left broken on purpose (#67, `get() returned more than one`): it shows the bug.
  Fix it in the admin (delete the extra *User data packages*) before Wednesday's checks.
- The SDK e2e suite cannot run on this build: the SDK detects it as v1 (see 00, §1.6).

## How to use the documents

- **The master document** (`TRAPPER_API_IMPROVEMENTS.md`) describes every problem. The session documents do not repeat
  the description: read the entry of each number before its session.
- **Each problem has one home session** (Mon AM to Wed PM) where it gets a decision; Wed AM (UX) and Thu AM (use cases)
  go back to the ones a user or a workflow runs into; Thu PM collects every decision into the triage (automatically)
  and sets the final priority; Fri AM and Fri PM get the list of what was agreed to solve, by priority.
- **Each session document** has: goal and agenda (the blocks with their problem numbers); *Problems to discuss* (number,
  title and status on v1/v2/new API, from the master document, and what to decide); working material of the session
  (maps, matrices, scripts, questions); the checks still open; and *Output: decisions*, one row per problem.
- **The tables are generated** from the master document by `tools/session_tables.py` (between `<!-- issues:... -->`,
  `<!-- decisions:... -->`, `<!-- triage -->` and `<!-- agreed -->` markers). Run it after changing the master document; it also checks
  that every problem has exactly one session:

  ```bash
  python workshop/trapper-v2-2026-11-30/tools/session_tables.py
  ```

  What is already written in the *Decision* rows (and in the *Decision* column of the triage) is kept.
- **A new problem found in a session** goes to the master document first, with the next number (#90, ...), written
  for v1, v2 and the new API with an example; then add it to `SESSIONS` (and `NOTES`) in the script.

"""Fill the issue tables of the session documents from the master document, TRAPPER_API_IMPROVEMENTS.md.

Each session document has blocks

    <!-- issues:<session> -->
    ...table, regenerated...
    <!-- /issues -->

The table lists the issues of that session (SESSIONS below) with their title and status on v1, v2 and the new API, read
from the summary table of the master document, and what the session has to decide (NOTES). Run it again whenever the
master document changes:

    python workshop/trapper-v2-2026-11-30/tools/session_tables.py
"""
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
MASTER = HERE.parent.parent / "TRAPPER_API_IMPROVEMENTS.md"
ANCHOR = "../../TRAPPER_API_IMPROVEMENTS.md"

# Each issue has one session where it is discussed (its "home"); others may list it as a reference.
SESSIONS = {
    "mon-am": [80, 84, 12, 9, 5, 81, 21, 31, 48, 13, 4, 17, 69, 70, 76, 36],
    "mon-pm": [87, 89, 88, 3, 14, 20, 23, 24, 28, 30, 35, 43, 44, 26, 18, 19, 38, 39, 45, 47, 65, 71, 74, 77, 78, 79, 83],
    "tue-am": [1, 2, 6, 7, 8, 11, 15, 16, 22, 27, 34, 42, 25, 32, 33, 29, 37, 40, 41, 46, 73],
    "tue-pm": [86, 61, 62, 64, 56, 75, 85, 57, 60],
    "wed-pm": [53, 10, 82, 55, 54, 59, 63, 58, 49, 50, 51, 52, 66, 67, 68],
}
REFERENCES = {
    "ux": [4, 17, 8, 9, 10, 76, 85, 53, 67, 68, 31, 48, 36, 69, 70, 86, 57],
    "thu-am": [1, 7, 8, 9, 46, 86, 53, 10, 76, 67, 80, 84, 26, 71, 79, 83, 81, 12, 89],
}

NOTES = {
    1: "Agree the create endpoint and its fields (members in the same call?)",
    2: "Agree `PATCH`/`DELETE` and who may use them",
    3: "Which fields the row must carry; choice fields as value + label",
    4: "Should owners and admins see pending projects? With which `status`?",
    5: "One error envelope for the whole API: which one of the three shapes?",
    6: "Endpoints for roles and for linking collections",
    7: "Create endpoints; agree the JSON of a classificator first",
    8: "Import routes on `/api/v2/` instead of admin actions; staff only?",
    9: "A task endpoint for every `task_id` (imports, packages, AI runs)",
    10: "Solved: keep it; add unknown `_id` and box shape to the validation",
    11: "Required fields in the location import (admin action today)",
    12: "Token for every write = an API route for every write (#1-#8)",
    13: "Confirm no change happens on a `GET` (admin deletes?)",
    14: "Relations as pks everywhere (`research_project` is a name here, an acronym elsewhere)",
    15: "Return species, tracked species and template of a classificator",
    16: "Reject unknown species when saving a classificator (admin)",
    17: "Approve/reject route, or writable `status`",
    18: "Add `name`/`status` filters; keywords by name or a keywords list",
    19: "Expose the choices (enums in the schema once #1 exists)",
    20: "Owner and members with pks, roles with values",
    21: "JSON 404/405 under `/api/v2/`; the 301 for a missing slash and `POST`",
    22: "CRUD routes for locations",
    23: "One complete location shape; the JSON and the export disagree",
    24: "Coordinates as numbers (or GeoJSON geometry)",
    25: "Solved (`in_bbox`): keep; `radius` wanted?",
    26: "Unknown parameters → `400`, as `sort_by` already does",
    27: "CRUD routes for deployments of any project (not only CS)",
    28: "One complete deployment shape (JSON as rich as the export)",
    29: "Solved (Camtrap DP export): document how groups/bait are packed",
    30: "ISO 8601 with colon in both; timezone name in the JSON",
    31: "Empty export → empty CSV; forbidden → `403`",
    32: "Collection filter for deployments",
    33: "Solved (`in_bbox`): keep",
    34: "Update/delete routes for resources",
    35: "Deployment and collections in the resource row (`resources/location/` is gone)",
    36: "Files with the token; signed URLs: expiry, revocation",
    37: "Solved: keep a test",
    38: "One convention for list parameters (repeated vs commas)",
    39: "Which model fields are filters; drop `token`, `file_checksum_hash`",
    40: "A resources export",
    41: "Asynchronous download of a filtered set of files",
    42: "CRUD for collections and their membership",
    43: "Return the count and the other fields of a collection",
    44: "Solved: keep one shape (`append/` as a filter?)",
    45: "Enum for `status`, `400` for an unknown value",
    46: "Follow the processing task (#9); package YAML schema in the API",
    47: "Booleans of the media table read as booleans (not checkable on this data)",
    48: "Empty table → empty answer; forbidden → `403`",
    49: "Paginate the tables, or a documented limit",
    50: "Observations in the media table; fill or drop `exifData`",
    51: "Key by collection pk, not by link pk",
    52: "`private_species`: does it hide anything? (no `500` now)",
    53: "Classification write/approve for every project; bulk approval",
    54: "Typed attributes with species pk; project pk in the row",
    55: "One importable format; what `observationID` is",
    56: "One box shape; one bad row must not break the table",
    57: "Bundle the Camtrap DP schema/profile; no internet needed",
    58: "Solved: keep",
    59: "Solved: keep",
    60: "Solved: keep",
    61: "AI row: owner, created_at, provider pk, model version, run",
    62: "One confidence scale (0-1 number) in list, table and filter",
    63: "Tables by deployment/collection without project (by design?)",
    64: "Document every filter the AI list applies",
    65: "`camtrapdp` (and every boolean) read as a boolean",
    66: "List parameters of the package (`keywords`, `licenses`, `private_species`)",
    67: "Package cache: no duplicates; `get_released` with no release → `404`",
    68: "Package of a project with no admin: fall back or say why",
    69: "Solved: keep (sequences scoped to the user)",
    70: "Who may list accounts at all? (e-mails already hidden)",
    71: "`pk` as tiebreaker of the default order",
    73: "One classification project per collection of a package",
    74: "Slice with the real queryset (check on the new paginator)",
    75: "Validate the box shape on import",
    76: "Experts/collaborators may import, or a clear `403`",
    77: "Paginate `classifications/map/` too",
    78: "Refresh the cached count on writes; what `clear_cache` is for",
    79: "Cursor pagination for large lists",
    80: "Versioning policy; transition for removed routes; stable version route",
    81: "No exception texts in errors; error codes",
    82: "Strict boolean parsing of the import flags",
    83: "Document the maximum `page_size` (or `400`)",
    84: "Public schema; publish it per release",
    85: "Validate species against the classificator",
    86: "API for AI providers, pipelines and runs",
    87: "Naming rules for `/api/v2/` before release",
    88: "Drop the meaningless calibration operations",
    89: "Declare errors and CSV media types in the schema",
}

SESSION_NAME = {"mon-am": "Mon AM", "mon-pm": "Mon PM", "tue-am": "Tue AM", "tue-pm": "Tue PM", "wed-pm": "Wed PM"}

# A priority to start the triage from (Thu PM); the sessions confirm or change it.
_P = {
    "Keep": [10, 25, 29, 33, 37, 44, 58, 59, 60, 69],
    "Critical": [8, 9, 12, 36, 53, 56, 57, 67, 70, 71, 73, 75, 76, 78, 80, 81, 85, 86, 87],
    "Future": [3, 15, 18, 19, 32, 40, 41, 50, 51, 52, 74, 79],
}
PRIORITY = {n: p for p, ns in _P.items() for n in ns}

MARK = {"yes": "❌ open", "partly": "🟡 partly", "no": "— no", "solved": "✅ solved", "worse": "⬇️ worse",
        "?": "❔ not checked"}


def master():
    text = MASTER.read_text()
    summary = text[text.index("## Summary"):text.index("### Checked with")]
    rows = {}
    for line in summary.splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) == 8 and cells[0].isdigit():
            rows[int(cells[0])] = dict(title=cells[1], v1=cells[3], v2=cells[4], ninja=cells[5])
    return rows


GROUPS = [
    ("solved", "Already solved in the new API",
     "Seen on v1/v2, gone on the new API: confirm it and keep a test, so that it does not come back."),
    ("partly", "Solved partly in the new API",
     "Better on the new API, but part of it is left: decide whether the rest has to be solved in the new API."),
    ("open", "Still to solve in the new API",
     "There on the new API (open, worse, or not checked there yet): decide whether the new API has to solve it, how and "
     "with which priority."),
    ("no", "Not a problem in the new API", "It does not happen on the new API."),
]


def group_of(r):
    return {"solved": "solved", "partly": "partly", "no": "no"}.get(r["ninja"], "open")


def home_of():
    return {n: SESSION_NAME[k] for k, ns in SESSIONS.items() for n in ns}


def table(numbers, rows, notes=True):
    """The issues of a session, grouped by what the new API did with them; the new API's column first."""
    home = home_of()
    out = []
    for key, title, lead in GROUPS:
        ns = [n for n in numbers if group_of(rows[n]) == key]
        if not ns:
            continue
        last = "What to decide for the new API" if notes else "Decided in"
        out += [f"**{title}** ({len(ns)}). {lead}", "",
                f"| # | Problem (master document) | New API | Seen on v1 | Seen on v2 | {last} |",
                "|---|---|---|---|---|---|"]
        out += [f"| {n} | {rows[n]['title']} | {MARK[rows[n]['ninja']]} | {MARK[rows[n]['v1']]} | {MARK[rows[n]['v2']]} "
                f"| {NOTES[n] if notes else home[n]} |" for n in ns]
        out.append("")
    return "\n".join(out).rstrip()


def kept_rows(block):
    """The rows already written in a table, by issue number, so that a new run does not wipe them."""
    rows = {}
    for line in block.splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if cells and cells[0].isdigit():
            rows[int(cells[0])] = cells
    return rows


def decisions(numbers, old="", rows=None):
    kept = kept_rows(old)
    if rows:
        order = [g[0] for g in GROUPS]
        numbers = sorted(numbers, key=lambda n: order.index(group_of(rows[n])))
    out = ["| # | Solve it? (yes / no, and why / later) | How (the master document's proposal, or another) "
           "| Priority (critical / desirable / future) | Owner |", "|---|---|---|---|---|"]
    for n in numbers:
        cells = kept.get(n, [str(n), "", "", "", ""])
        out.append("| " + " | ".join(cells[:5] + [""] * (5 - len(cells[:5]))) + " |")
    return "\n".join(out)


def session_decisions():
    """The decision rows written in the session documents (Mon AM - Wed PM), by issue number."""
    found = {}
    for doc in sorted(HERE.glob("0[1-6]-*.md")):
        for m in re.finditer(r"<!-- decisions:[a-z-]+ -->(.*?)<!-- /decisions -->", doc.read_text(), re.S):
            for n, cells in kept_rows(m.group(1)).items():
                if any(c for c in cells[1:]):
                    found[n] = cells
    return found


def triage(rows, old=""):
    kept = kept_rows(old)
    home = home_of()
    dec = session_decisions()
    out = []
    for key, title, lead in GROUPS:
        ns = [n for n in sorted(rows) if group_of(rows[n]) == key]
        if not ns:
            continue
        out += [f"**{title}** ({len(ns)})", "",
                "| # | Problem | New API | v1 | v2 | Session | Solve it? (session) | Priority (session) "
                "| Proposed priority | Final priority |", "|---|---|---|---|---|---|---|---|---|---|"]
        for n in ns:
            r = rows[n]
            d = dec.get(n, [""] * 5)
            prio = "Keep" if key == "solved" else ("—" if key == "no" else PRIORITY.get(n, "Desirable"))
            final = kept[n][9] if len(kept.get(n, [])) > 9 else ""
            out.append(f"| {n} | {r['title']} | {MARK[r['ninja']]} | {MARK[r['v1']]} | {MARK[r['v2']]} | {home[n]} | "
                       f"{d[1]} | {d[3] if len(d) > 3 else ''} | {prio} | {final} |")
        out.append("")
    from collections import Counter
    c = Counter(("Keep" if group_of(rows[n]) == "solved" else PRIORITY.get(n, "Desirable")) for n in rows)
    return "\n".join(out) + "\n" + "Proposed: " + ", ".join(f"{k}: {c[k]}" for k in ("Critical", "Desirable", "Future", "Keep"))


def agreed(rows):
    """What was agreed to solve in the new API, by final priority (from the triage of Thu PM)."""
    tri = HERE / "08-thu-pm-consolidation.md"
    m = re.search(r"<!-- triage -->(.*?)<!-- /triage -->", tri.read_text(), re.S)
    kept = kept_rows(m.group(1)) if m else {}
    by = {}
    for n, cells in kept.items():
        if len(cells) > 9 and cells[6].lower().startswith("yes"):
            by.setdefault(cells[9] or cells[8] or "?", []).append(n)
    if not by:
        return "*(Filled in from the triage of Thu PM: the rows whose session said \"yes\", by final priority.)*"
    out = ["| Priority | Problems to solve in the new API |", "|---|---|"]
    for p in ("Critical", "Desirable", "Future", "?"):
        if by.get(p):
            out.append(f"| {p} | " + ", ".join(f"#{n} {rows[n]['title']}" for n in sorted(by[p])) + " |")
    return "\n".join(out)


def main():
    rows = master()
    homed = [n for ns in SESSIONS.values() for n in ns]
    missing = sorted(set(rows) - set(homed))
    twice = sorted(n for n in set(homed) if homed.count(n) > 1)
    if missing or twice:
        raise SystemExit(f"issues without a session: {missing}; in two sessions: {twice}")
    lists = {**{k: (v, True) for k, v in SESSIONS.items()}, **{k: (v, False) for k, v in REFERENCES.items()}}
    for doc in sorted(HERE.glob("*.md")):
        text = doc.read_text()
        def fill(m):
            key = m.group(1)
            numbers, notes = lists[key]
            return f"<!-- issues:{key} -->\n{table(numbers, rows, notes)}\n<!-- /issues -->"
        new = re.sub(r"<!-- issues:([a-z-]+) -->.*?<!-- /issues -->", fill, text, flags=re.S)
        new = re.sub(r"<!-- decisions:([a-z-]+) -->.*?<!-- /decisions -->",
                     lambda m: f"<!-- decisions:{m.group(1)} -->\n{decisions(SESSIONS[m.group(1)], m.group(0), rows)}\n<!-- /decisions -->",
                     new, flags=re.S)
        new = re.sub(r"<!-- triage -->.*?<!-- /triage -->", lambda m: f"<!-- triage -->\n{triage(rows, m.group(0))}\n<!-- /triage -->",
                     new, flags=re.S)
        new = re.sub(r"<!-- agreed -->.*?<!-- /agreed -->", lambda m: f"<!-- agreed -->\n{agreed(rows)}\n<!-- /agreed -->",
                     new, flags=re.S)
        if new != text:
            doc.write_text(new)
            print("updated", doc.name)
    print(f"{len(rows)} issues, each in one session")


if __name__ == "__main__":
    main()

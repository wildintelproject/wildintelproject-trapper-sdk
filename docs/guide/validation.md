# Checking a CSV before importing it

Trapper reads an import table row by row, and one that fails half way can leave part of it in the project.
`trapper_client.validation` checks a CSV of locations or deployments on your side, with no request, and says
what is wrong and in which row.

```python
from trapper_client.validation import validate_deployments_csv, validate_locations_csv

report = validate_deployments_csv("deployments.csv", create_locations=True)
print(report)
# 2 errors and 1 warning in 120 rows
#   [warning] row 14: the deployment overlaps the one of row 9 at the same location 'don-01'
#   [error] row 31: deploymentEnd 2026-01-02 is not after deploymentStart 2026-03-05
#   [error] row 77: longitude 400 is out of range (within ±180)

report.ok                  # False: there are errors
report.errors              # list of Issue(severity, code, message, row, column)
report.raise_if_invalid()  # ValueError with the errors, if there is any
```

Rows are numbered as a spreadsheet shows them: the header is row 1. A file that is missing or is not UTF-8 is an
error of the report, not an exception.

## What is an error and what is a warning

**Errors** are what Trapper refuses, or would store wrongly:

| Code | When |
|---|---|
| `missing_column` | `locationID`, `longitude`, `latitude` (locations); `deploymentID`, `locationID`, `deploymentStart` (deployments), plus `longitude` and `latitude` with `create_locations`, and `_id` with `update` |
| `empty` | an identifier, coordinate or `deploymentStart` with no value |
| `duplicate` | an identifier twice; `"Don 01"` and `don-01` are the same one, because Trapper stores `slugify(value)` |
| `not_a_number`, `out_of_range` | longitude outside ±180, latitude outside ±90, or not a number |
| `invalid_value` | `coordinateUncertainty` that is not a whole number of 1 or more; an `_id` that is not a key |
| `invalid_date` | a `deploymentStart` or `deploymentEnd` that cannot be read |
| `end_before_start` | `deploymentEnd` not after `deploymentStart` |
| `unknown_location` | with `locations=`, a deployment at a location the project does not have |

**Warnings** are accepted by Trapper but nearly always a mistake, and do not make `report.ok` false:

| Code | When |
|---|---|
| `overlap` | two deployments at the same location whose dates overlap (one with no end overlaps every later one) |
| `null_island` | longitude and latitude both 0 |

## Locations that exist already

The table of deployments cannot say which locations the project has. Give them to find a deployment at a place
that is not there:

```python
known = [loc.location_id for loc in client.locations.where(research_project=7)]
report = validate_deployments_csv("deployments.csv", locations=known)
```

## Previewing an import

The checks above look only at the table. `preview_import()` adds what the project has, and says what each row **would
do**, with no write:

```python
preview = client.locations.preview_import("locations.csv", research_project=7)
print(preview)
# 40 locations: Trapper would refuse the table and import nothing (2 rows with errors, 38 others blocked by them)
#   [error] row 5: locationID 'don-01' exists already in the research project: Trapper refuses the whole table ...
#   [error] row 9: locationID 'Don 01' is the same as the one of row 5

preview = client.deployments.preview_import("deployments.csv", "Europe/Madrid", research_project=7,
                                            update=False, create_locations=False)
if preview:                       # no error: Trapper would take the table
    client.deployments.import_deployments("deployments.csv", "Europe/Madrid", research_project=7)
```

It reads the project's locations (and deployments) with one listing each, and returns an `ImportPreview`:

| | |
|---|---|
| `plans` | One `RowPlan(row, key, action)` per row. `create` or `update` (deployments with `update=True`) **only when the whole table is ok**. `refused`: the row has an error of its own. `blocked`: the row has none, but the table has errors elsewhere, so Trapper imports nothing. `key` is the identifier as Trapper stores it. |
| `report` | The findings: those of the local checks and those that come from comparing with the project. Rows count as a spreadsheet does. |
| `ok`, `bool(preview)` | `True` when there is no error: Trapper would take the table (warnings do not stop it). |
| `to_create`, `to_update`, `refused`, `blocked` | The plans of each kind. With any error, `to_create` and `to_update` are empty. |
| `raise_if_refused()`, `to_dict()` | A `ValueError` with the errors; the preview as plain data. |

Trapper imports a table in **one transaction**: with a single error, in a row or in the table as a whole (a time zone
that does not match), it imports nothing. That is why a row with no error of its own is `blocked`, not `create`.

What Trapper's importers do, and so what the preview reports (read in Trapper's source and checked on a live server):

| Import | Refuses the **whole table** when | Code |
|---|---|---|
| Locations | a `locationID` (as stored: `"Don 01"` is `don-01`) exists already in the research project: the import only creates | `already_exists` |
| Deployments, without `update` | a `deploymentID` exists already in the research project | `already_exists` |
| Deployments, with `update` | an `_id` is not a deployment of the research project | `unknown_id` |
| Deployments, with `create_locations` | a `locationID` exists already in the research project | `location_exists` |
| Deployments, without `create_locations` | a `locationID` is not a location of the project (`unknown_location`), or the locations do not all have the time zone and the `ignore_DST` of the import (`timezone_mismatch`, `ignore_dst_mismatch`) | |

!!! note "What it does not say"
    With `update=True` a row is `update`: the preview does not compare its values with the deployment's, so it does not
    say which fields change, or that none does. The time zone and `ignore_DST` of the locations are checked on the new
    API only (v1 does not give them). A GPX file of locations and the table of classifications are not previewed. The
    project can change between the preview and the import: it is a check, not a reservation.

## At import time

```python
client.locations.import_locations("locations.csv", research_project=7, timezone="Europe/Madrid", check_table=True)
client.deployments.import_deployments("deployments.csv", research_project=7, timezone="Europe/Madrid", check_table=True)
```

`check_table=True` raises `ValueError` with the errors before the first request; the warnings do not stop it. It is off
by default. The table of classifications has its own check (`check_table=True` there too, which also finds a
species the classificator does not offer).

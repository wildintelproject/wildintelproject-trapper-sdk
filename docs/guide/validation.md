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

## At import time

```python
client.locations.import_locations("locations.csv", research_project=7, timezone="Europe/Madrid", check_table=True)
client.deployments.import_deployments("deployments.csv", research_project=7, timezone="Europe/Madrid", check_table=True)
```

`check_table=True` raises `ValueError` with the errors before the first request; the warnings do not stop it. It is off
by default. The table of classifications has its own check (`check_table=True` there too, which also finds a
species the classificator does not offer).

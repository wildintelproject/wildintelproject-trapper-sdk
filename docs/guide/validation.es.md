# Comprobar un CSV antes de importarlo

Trapper lee la tabla de una importación fila a fila, y una que falla a mitad puede dejar parte en el proyecto.
`trapper_client.validation` comprueba por tu lado, sin ninguna petición, un CSV de localizaciones o de despliegues y dice
qué falla y en qué fila.

```python
from trapper_client.validation import validate_deployments_csv, validate_locations_csv

report = validate_deployments_csv("deployments.csv", create_locations=True)
print(report)
# 2 errors and 1 warning in 120 rows
#   [warning] row 14: the deployment overlaps the one of row 9 at the same location 'don-01'
#   [error] row 31: deploymentEnd 2026-01-02 is not after deploymentStart 2026-03-05
#   [error] row 77: longitude 400 is out of range (within ±180)

report.ok                  # False: hay errores
report.errors              # lista de Issue(severity, code, message, row, column)
report.raise_if_invalid()  # ValueError con los errores, si hay alguno
```

Las filas se numeran como las muestra una hoja de cálculo: la cabecera es la fila 1. Un fichero que no existe o que no es
UTF-8 es un error del informe, no una excepción.

## Qué es error y qué es aviso

Los **errores** son lo que Trapper rechaza, o guardaría mal:

| Código | Cuándo |
|---|---|
| `missing_column` | `locationID`, `longitude`, `latitude` (localizaciones); `deploymentID`, `locationID`, `deploymentStart` (despliegues), más `longitude` y `latitude` con `create_locations`, y `_id` con `update` |
| `empty` | un identificador, una coordenada o `deploymentStart` sin valor |
| `duplicate` | un identificador dos veces; `"Don 01"` y `don-01` son el mismo, porque Trapper guarda `slugify(valor)` |
| `not_a_number`, `out_of_range` | longitud fuera de ±180, latitud fuera de ±90, o que no es un número |
| `invalid_value` | `coordinateUncertainty` que no es un entero de 1 o más; un `_id` que no es una clave |
| `invalid_date` | un `deploymentStart` o `deploymentEnd` que no se puede leer |
| `end_before_start` | `deploymentEnd` que no es posterior a `deploymentStart` |
| `unknown_location` | con `locations=`, un despliegue en una localización que el proyecto no tiene |

Los **avisos** los acepta Trapper pero casi siempre son un error, y no hacen falso a `report.ok`:

| Código | Cuándo |
|---|---|
| `overlap` | dos despliegues en la misma localización con fechas que se solapan (uno sin fin se solapa con todos los posteriores) |
| `null_island` | longitud y latitud las dos a 0 |

## Localizaciones que ya existen

La tabla de despliegues no puede decir qué localizaciones tiene el proyecto. Dáselas para encontrar un despliegue en un
sitio que no está:

```python
known = [loc.location_id for loc in client.locations.where(research_project=7)]
report = validate_deployments_csv("deployments.csv", locations=known)
```

## Previsualizar una importación

Las comprobaciones anteriores miran solo la tabla. `preview_import()` añade lo que tiene el proyecto y dice qué
**haría** cada fila, sin escribir nada:

```python
preview = client.locations.preview_import("locations.csv", research_project=7)
print(preview)
# 40 locations: Trapper would refuse the table and import nothing (2 rows with errors, 38 others blocked by them)
#   [error] row 5: locationID 'don-01' exists already in the research project: Trapper refuses the whole table ...
#   [error] row 9: locationID 'Don 01' is the same as the one of row 5

preview = client.deployments.preview_import("deployments.csv", "Europe/Madrid", research_project=7,
                                            update=False, create_locations=False)
if preview:                       # sin errores: Trapper aceptaría la tabla
    client.deployments.import_deployments("deployments.csv", "Europe/Madrid", research_project=7)
```

Lee las localizaciones (y los despliegues) del proyecto con un listado cada una, y devuelve un `ImportPreview`:

| | |
|---|---|
| `plans` | Un `RowPlan(row, key, action)` por fila. `create` o `update` (despliegues con `update=True`) **solo si la tabla entera está bien**. `refused`: la fila tiene un error propio. `blocked`: la fila no tiene ninguno, pero la tabla tiene errores en otro sitio, así que Trapper no importa nada. `key` es el identificador tal como lo guarda Trapper. |
| `report` | Los hallazgos: los de las comprobaciones locales y los que salen de comparar con el proyecto. Las filas se cuentan como en una hoja de cálculo. |
| `ok`, `bool(preview)` | `True` si no hay errores: Trapper aceptaría la tabla (los avisos no la detienen). |
| `to_create`, `to_update`, `refused`, `blocked` | Los planes de cada tipo. Con cualquier error, `to_create` y `to_update` están vacíos. |
| `raise_if_refused()`, `to_dict()` | Un `ValueError` con los errores; la previsualización como datos planos. |

Trapper importa una tabla en **una sola transacción**: con un único error, en una fila o en la tabla entera (una zona
horaria que no coincide), no importa nada. Por eso una fila sin error propio es `blocked`, no `create`.

Lo que hacen los importadores de Trapper, y por tanto lo que informa la previsualización (leído en el código de Trapper y
comprobado en un servidor real):

| Importación | Rechaza la **tabla entera** cuando | Código |
|---|---|---|
| Localizaciones | un `locationID` (tal como se guarda: `"Don 01"` es `don-01`) ya existe en el proyecto de investigación: la importación solo crea | `already_exists` |
| Despliegues, sin `update` | un `deploymentID` ya existe en el proyecto de investigación | `already_exists` |
| Despliegues, con `update` | un `_id` no es un despliegue del proyecto de investigación | `unknown_id` |
| Despliegues, con `create_locations` | un `locationID` ya existe en el proyecto de investigación | `location_exists` |
| Despliegues, sin `create_locations` | un `locationID` no es una localización del proyecto (`unknown_location`), o las localizaciones no tienen todas la zona horaria y el `ignore_DST` de la importación (`timezone_mismatch`, `ignore_dst_mismatch`) | |

!!! note "Lo que no dice"
    Con `update=True` una fila es `update`: la previsualización no compara sus valores con los del despliegue, así que
    no dice qué campos cambian, ni que no cambie ninguno. La zona horaria y el `ignore_DST` de las localizaciones se
    comprueban solo en la API nueva (v1 no los da). No se previsualiza un fichero GPX de localizaciones ni la tabla de
    clasificaciones. El proyecto puede cambiar entre la previsualización y la importación: es una comprobación, no una
    reserva.

## Al importar

```python
client.locations.import_locations("locations.csv", research_project=7, timezone="Europe/Madrid", check_table=True)
client.deployments.import_deployments("deployments.csv", research_project=7, timezone="Europe/Madrid", check_table=True)
```

`check_table=True` lanza `ValueError` con los errores antes de la primera petición; los avisos no la detienen. Viene
apagado por defecto. La tabla de clasificaciones tiene su propia comprobación (también `check_table=True`, que además
encuentra una especie que el clasificador no ofrece).

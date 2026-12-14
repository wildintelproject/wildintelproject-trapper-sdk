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

## Al importar

```python
client.locations.import_locations("locations.csv", research_project=7, timezone="Europe/Madrid", check_table=True)
client.deployments.import_deployments("deployments.csv", research_project=7, timezone="Europe/Madrid", check_table=True)
```

`check_table=True` lanza `ValueError` con los errores antes de la primera petición; los avisos no la detienen. Viene
apagado por defecto. La tabla de clasificaciones tiene su propia comprobación (también `check_table=True`, que además
encuentra una especie que el clasificador no ofrece).

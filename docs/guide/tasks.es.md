# Tareas en segundo plano

!!! info "Compatibilidad con Trapper"
    **v2 (API nueva)** ✔ · v1 no tiene rutas de tareas. Consulta [Versiones de Trapper](versions.md).

Algunas operaciones de la API nueva no se ejecutan en la petición: Trapper encola una **tarea** y responde al momento
con su `task_id` (`202`, y `Location: /api/v2/tasks/{task_id}/`). Son la importación de clasificaciones, el proceso de
una colección y la construcción de un paquete de datos. `client.tasks` las lee, y espera a que acaben.

```python
result = client.classification_results.import_classifications(project_id=7, file="table.csv")
task = client.tasks.wait(result)            # consulta hasta que termina
print(task.status, task.result["message"])
```

## `wait()`

`client.tasks.wait(task)` toma el id, una `Task`, o lo que la inició (la respuesta de una importación, de un paquete
construido con `wait=False`, o el `httpx.Response` de una colección), consulta cada `interval` segundos (1) durante
`timeout` segundos como máximo (300) y devuelve la `Task` cuando ha terminado.

| Terminó como | Resultado |
|---|---|
| `SUCCESS` | Se devuelve la `Task`. `task.result` tiene un `message` y las claves propias de la tarea (un paquete de datos tiene `package` y `download_url`). |
| `FAILURE`, `REVOKED`, `EXPIRED` | `err.TaskFailedError`, con la `task` y su `error` (`"<tipo>: <mensaje>"`). Con `raise_on_failure=False` se devuelve la `Task` y `task.status` lo dice. |
| sin terminar tras `timeout` | `TimeoutError`; con `raise_on_timeout=False` se devuelve el último estado. |

Una tarea que informa de su avance está en estado `PROGRESS` mientras corre, con los recuentos hasta ahora en `task.result`.

`EXPIRED` es una tarea cuyo resultado ya no se conserva: el resultado de una tarea se guarda un tiempo limitado.

En los dos `wait()`, `timeout` es cuánto tiempo sigue consultando, no un límite estricto: al agotarse se lee el estado una
vez más, y una petición en curso solo la corta el `timeout` del propio cliente.

## Listar y leer

```python
for task in client.tasks.where(status="FAILURE", name="data_package"):      # la más reciente primero; `name` filtra por tarea
    print(task.created_at, task.name, task.error)

client.tasks.find("343c806d-2cc1-4022-89b2-8180cdd6545b")
```

Solo se listan las tareas de la propia cuenta; un superusuario lee las de otro usuario con `user=<pk>`. `task.name` es
`collection_processing`, `classification_import` o `data_package` (el nombre de la función para cualquier otra), y
`None` mientras la tarea está `PENDING`. Una tarea tiene las propiedades `ended` y `succeeded`, y los estados están en
`trapper_client.schemas.TaskStatus`.

!!! note "Lo que no usa una tarea"
    La importación de localizaciones y de despliegues, y la subida de un paquete, no son tareas de este recurso: espera
    a esas con `wait_for_import()` y con el uploader.

## Ejecuciones de IA

Una ejecución de IA no es una tarea: `client.ai_runs` las lee, y `client.ai_runs.wait(run)` espera a una, dada la
ejecución o su `pk` (el `ai_run` de una clasificación).

```python
run = client.ai_runs.wait(run_id)          # cada 5 segundos, hasta una hora
print(run.status, run.media_imported, run.media_failed)
```

| Terminó como | Resultado |
|---|---|
| `done` | Se devuelve el `AIRun`. |
| `partial` | También se devuelve el `AIRun`: mira `media_failed` y `error`. |
| `failed`, `canceled` | `err.TaskFailedError`, con la ejecución en `task`. Con `raise_on_failure=False` se devuelve. |
| no acabó tras `timeout` | `TimeoutError`; con `raise_on_timeout=False` se devuelve el último estado. |

Mientras se ejecuta, está en `submitted`, `running` o `importing`. Los estados están en
`trapper_client.schemas.AIRunStatus`; `run.ended` dice si ha terminado, y `run.succeeded` si acabó como `done`. El SDK no lanza ni
cancela ejecuciones.

## Proveedores de IA

Los modelos cuyos resultados puede registrar la cuenta están en `client.ai_providers` (`GET /api/v2/ai-providers/`): el
`ai_provider` que toman `ai_classifications.annotate()` y `evaluate_ai()`.

```python
for provider in client.ai_providers.where(is_active=True, provider_type="detection"):
    print(provider.pk, provider.name, provider.version, provider.kind)    # "trapper" o "external"
```

Un superusuario lee todos los proveedores, el resto los que un administrador les concedió; uno que la cuenta no puede
usar da `404`.

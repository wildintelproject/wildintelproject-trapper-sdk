# Comprobar el servidor

!!! info "Compatibilidad con Trapper"
    **v1** ✔ · **v2** ✔ (el informe dice qué ofrece cada una). Consulta [Versiones de Trapper](versions.md).

`client.status()` pregunta al servidor qué es y qué ofrece, y responde con un informe. **No lanza excepciones** si el
servidor está caído, rechaza las credenciales o le falta una ruta: cada caso es un valor del informe. Llámalo una vez al
empezar un script largo, o cuando un informe de error necesita decir «¿qué servidor era?».

```python
status = client.status()
print(status)
```

```text
http://localhost:12280: reachable
  version v2 (ninja), release 2.0.0a4
  authenticated: yes as sdktest
  locations               available
  ...
  ai_runs                 available
  tasks                   available
  uploads                 available
  citizen_science         available
```

## Qué informa

| Campo | Significado |
|---|---|
| `reachable` | El servidor respondió. |
| `version`, `flavor` | `"v1"` o `"v2"`, y la API que usa el SDK (`"legacy"` o `"ninja"`); `None` si no se pudieron saber. |
| `release` | La versión que informa el servidor (`"2.0.0a4"`, `"v1.7.4-2-g7540e9ed"`), si la da. |
| `authenticated` | `True` si las credenciales funcionan, `False` si el servidor las rechaza, `None` si no se pudo saber. |
| `user` | El nombre de usuario de la cuenta, cuando el servidor lo dice (v2). |
| `features` | El estado de cada función, por nombre. |
| `notes` | Lo que la comprobación encontró y no es una función (una versión no soportada, una sonda que falló). |
| `ok` | `reachable` y no rechazado: un «¿puedo seguir?» rápido. |

Cada función es un `FeatureStatus` con un `state`, el `status` HTTP de la sonda y un `detail`:

| Estado | Significa |
|---|---|
| `available` | La ruta responde: la función existe en este servidor y la cuenta puede usarla. |
| `forbidden` | La ruta existe pero rechaza la cuenta (`401` o `403`). |
| `unavailable` | El servidor no tiene esa ruta (`404`), o la función no existe en esta versión de Trapper (`tasks`, `ai_runs` y `ai_providers` son solo v2). |
| `unknown` | Un error del servidor, un servidor inalcanzable, o una función que no se sondea en esta versión (`uploads` en v1). |

Las funciones son los listados (`locations`, `deployments`, `resources`, `collections`, `research_projects`,
`classification_projects`, `classificators`, `species`, `user_classifications`, `ai_classifications`, `ai_runs`,
`ai_providers`, `tasks`) y dos más: `uploads` (el token puede subir paquetes) y `citizen_science`.

## Cómo usarlo

```python
status = client.status()

if not status.ok:
    raise SystemExit(f"no se puede seguir: {status}")

if not status.available("tasks", "ai_runs"):
    print("este servidor no puede seguir tareas en segundo plano ni ejecuciones de IA")

solo_lo_que_uso = client.status(["locations", "tasks"])   # menos peticiones
log.info("servidor: %s", status.to_dict())                 # datos planos, para un log o un JSON
```

`available(*names)` es `True` cuando todos los nombres están `available`; un nombre que no se comprobó cuenta como no
disponible.

!!! note "Coste"
    La comprobación pide una fila de cada listado: unas veinte peticiones ligeras, una tras otra. Pide solo las
    funciones que necesitas con `client.status([...])` si son demasiadas. No lee más que la primera fila de cada
    listado y no escribe nada.

# Versiones de Trapper (v1 y v2)

Trapper tiene dos APIs y el SDK trabaja con las dos: **v1** (Django REST Framework, las rutas de `/media_classification/api/...`)
y **v2**, la API nueva escrita con Django Ninja (`/api/v2/...`, versión `2.0.0a4`, todavía sin liberar). No hay compatibilidad entre
ellas ni se pretende. Un Trapper 2 que aún sirve las rutas antiguas con DRF (por ejemplo la imagen `2.0.0a2`) no está soportado por
el SDK (ver el final de esta página).

```python
client = TrapperClient(access_token="...", base_url="https://trapper.example.org")
client.server_version          # "v1" o "v2": se detecta una vez y se guarda en caché
client.server_release          # versión exacta, p. ej. "2.0.0a4" (None si el servidor no la indica)
```

## Detección de la versión

Con `trapper_version="auto"` (el valor por defecto) el cliente lee el público `GET api/cs/version/` (`GET api/v2/cs/version/` en v2)
y toma el número mayor de la versión que da:

| Versión que da | Versión |
|---|---|
| `v1.7.4-2-g7540e9ed` | v1 |
| `2.0.0a4` | v2 |

Si ninguna ruta da una respuesta utilizable, usa `GET storage/api/upload-auth/` (`api/v2/collections/upload-auth/` en v2), que solo existe
en v2: `404` en las dos es v1, y `200`, `401` o `403` es v2; cualquier otra cosa no concluye (`APIError`: indica tú la versión). Para
saltarte la sonda pasa `trapper_version="v1"` o `"v2"` (`"ninja"` es sinónimo).

## Qué hace el SDK en v2

En la API nueva:

- Toda lista, exportación y detalle va por sus rutas. Una lista se ordena por `id` (`sort_by=id`) salvo que pases `sort_by`: sus páginas
  no repiten ni se saltan filas. Para leer una lista entera en ese orden (`where()`, `get_all()`, `export()`), el SDK pide
  con `after=<id>` en vez de con números de página (Trapper `f2f6b02a` o posterior; las anteriores, y las listas que no lo
  admiten, se leen por páginas): las filas que se añaden o borran entretanto no desplazan las demás, y `get_all()` cuenta las
  filas que ha leído en vez de dar el `count` en caché del servidor. Las exportaciones (localizaciones, despliegues, medios, resultados, resultados de IA) son ficheros CSV
  que se leen en una sola petición.
- **`id` y `pk`:** la API nueva llama `id` a la clave primaria. El SDK da `pk` en cada fila (también en los objetos anidados) y acepta los
  filtros de v1 (`pk`, `owner`, `approved`, `classified`, `ftype`...) enviándolos con los nombres nuevos, así que el mismo código vale en las dos.
- Los errores llevan lo que dice el servidor (`status`, `code`, `errors`: ver `APIError`), y los filtros que no conoce son un `400`.
- `deployment` y `collection` de las listas de clasificaciones funcionan sin `project`.

## Listas en v1: el recuento en caché

La API antigua guarda el total de una lista durante una hora y **recorta las filas con él**: una lista pedida de nuevo
después de añadir algo llega con las mismas filas que antes, y nada avisa de que faltan. El SDK envía `clear_cache=1`
en cada lectura paginada de la API antigua, así que `get()`, `where()`, `get_all()` y `count()` dan las filas que hay.

!!! warning "Con `sort_by` no"
    Trapper guarda aparte el total de una lista ordenada y `clear_cache` no llega a él: con `sort_by`, una lista de v1
    puede seguir recortada hasta una hora. Para ver lo recién añadido, pídela sin `sort_by` y ordena tú las filas.

## Qué cambia

| Funcionalidad | v1 | v2 |
|---|---|---|
| Subida de paquetes | `HTTPUploader` (protocolo propio por trozos) | `TusUploader` (tus 1.0 / tusd) |
| `client.upload_auth()` | — | ✔ |
| `client.maps`, `client.locations_geojson`, `classifications_map` | ✔ | `UnsupportedVersionError` (usa `deployments.geojson()` y las listas paginadas de clasificaciones) |
| `deployments.geojson()` | `UnsupportedVersionError` | ✔ |
| `collections.where_map()`, `where_append()`, `*_ondemand` | ✔ | `UnsupportedVersionError` (usa `where(owner=True)`) |
| `locations.import_locations`, `deployments.import_deployments` | ✔ (formulario web de importación) | ✔ (`api/v2/…/import/` con el token, asíncrona) |
| `locations` y `deployments`: `create`, `update`, `delete`; `deployments.shift_timestamps` | ✘ | ✔ |
| `classification_results.import_classifications(overwrite_attrs=True)` | ✔ | `UnsupportedVersionError` (usa `overwrite=True`) |
| `bboxes` en `import_classifications` | una lista de cajas por fila | una caja por fila |
| `classification_projects.create()`, `.add_collections()`, `.remove_collection()` | ✔ (formularios web) | `UnsupportedVersionError` |
| Todo lo demás | ✔ | ✔ |

## Un Trapper 2 que no sirve la API nueva (no soportado)

Un servidor de Trapper 2 que no sirve `/api/v2/` (responde algo que no sea `200` ni `401` a `api/v2/probe/auth/`, como hace `404`; un `5xx` es un `APIError`)
es una versión DRF: el SDK no la soporta, sea cual sea la versión que dice. El número no distingue los servidores; la ruta sí. Con `trapper_version="auto"` el SDK lanza `UnsupportedVersionError` la primera vez que necesita la API, y el
mensaje da la versión que dice el servidor. No hay opción para leerla (`trapper_version="drf"` se quitó).

## Subir ficheros

```python
uploader = client.get_uploader()          # HTTPUploader en v1, TusUploader en v2
uploader.upload(Path("/data/package.zip"), "season1/package.zip")
```

En v2 el cargador se autentica con `Authorization: Token ...`, así que el cliente necesita un
`access_token`. Llama primero a `client.upload_auth()` para saber, antes de mover ningún byte, si el
token puede subir ficheros (`403` = no tiene cuenta de cargador). Una subida interrumpida se reanuda
desde el último byte que conserva el servidor; su URL se guarda en un fichero auxiliar
`<fichero>.tusmeta.json`.

### Cuenta de cargador (v1 y v2)

Un token válido no basta para subir ficheros: el usuario necesita además una **cuenta de cargador
HTTP** (`UserHttpUploaderAccount`), que un administrador de Trapper concede en el admin de Django
(*Accounts → User HTTP uploader accounts → Add*, eligiendo al usuario). Sin ella, el servidor rechaza
la subida con `403 "HTTP uploader access not granted"`.

```python
try:
    client.upload_auth()                    # {"username": "..."} cuando el token puede subir
except err.ForbiddenError:
    ...                                     # token válido, pero aún sin cuenta de cargador
except err.UnauthorizedError:
    ...                                     # token desconocido o ausente
```

Compruébalo una vez antes de una subida larga en lugar de descubrirlo en el primer byte. v1 también necesita la
cuenta —sin ella el cargador responde `403` al inicio de sesión (`uploader/auth/login`)—, pero no tiene `upload_auth()`
para comprobarlo antes (lanza `UnsupportedVersionError`).

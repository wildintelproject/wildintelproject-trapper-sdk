# Clasificaciones

!!! info "Compatibilidad con Trapper"
    **v1** ✔ · **v2** ✔ — salvo `import_classifications(overwrite_attrs=True)`, que es **solo v1**. Consulta [Versiones de Trapper](versions.md).

`client.classification_results` — las **clasificaciones finales** de un proyecto de clasificación. Su clase es
`ClassificationResultsComponent` (también `ClassificationsComponent`: es la misma clase).

## Qué representa

En un proyecto de clasificación cada resource tiene una **clasificación final**: el registro que guarda el resultado de
ese resource (qué muestra), tomado de la clasificación que alguien hizo o importó y que después se aprobó (según el
código de Trapper). `approved` dice si eso ha ocurrido; los resources que nadie ha clasificado tienen también una
clasificación final, con el tipo de observación `unclassified`. Este componente lee esos registros de tres formas,
cada una con su propia forma (comprobado en Trapper v1 y v2):

| | Lista (`where()`, `find()`) | Tabla de resultados (`where_project_results()`, `export_project_results()`) | Importación |
|---|---|---|---|
| Una fila por | **resource** | **observación** (un resource con dos especies tiene dos filas) | el `_id` de una clasificación final |
| Especie | texto (`"European Rabbit (Oryctolagus cuniculus)"`), sin pk | `scientificName` | `scientificName` |
| `sex`, `lifeStage`, `behavior`, `bboxes` | **no están** | sí | sí |
| Identificador | `pk`, la clave primaria de la clasificación | `_id` (solo con `camtrapdp=False`); `observationID` es solo el **número de fila** de la tabla que pediste (cambia con los filtros) y no está en la lista | `_id` |
| Necesita proyecto | para `deployment` y `collection` | sí, en la URL | sí |

Así que **para saber qué muestra cada imagen, usa la tabla de resultados**; la lista dice qué resources están
clasificados y aprobados, y nada más. En v1 sus `dynamic_attrs` solo llevan `observation_type`, `species` y `count`; en v2
cada observación tiene los campos de la tabla de resultados (`bbox`, `confidence`, `sex`, ... comprobado en un servidor
real), que es lo que lee `export_dataset()`.

### Qué es cada cosa

- **Clasificación:** lo que una persona (o la IA) decidió sobre un resource, y es un **conjunto de observaciones**: cero
  (aún sin clasificar), una o varias. La clasificación de cada usuario sobre un resource es un registro propio
  (`user_classifications`, véase [Clasificaciones de usuario](user_classifications.md)); la **final** es el único
  registro por resource que lee este componente. Cuando se aprueba la clasificación de alguien, la final se toma de ella
  (según el código de Trapper y comprobado en v1 y v2): es **una** clasificación elegida y copiada, no una mezcla.
- **Observación:** una cosa vista en el resource, con su tipo (`animal`, `human`, `blank`, ...), especie, `count`,
  `sex`, `lifeStage` y `behavior`. Es una fila de la tabla de resultados. Una imagen sin nada tiene una (`blank`, o
  `unclassified` si nadie la ha mirado).
- **Caja (bounding box):** una posición opcional de la observación en la imagen. Dice *dónde*, no *qué*: lo que hay lo
  dice la observación, y quién lo dijo, `classificationMethod` (`human` o `machine`) y `classifiedBy`. Las dos versiones
  de Trapper la guardan de forma distinta, véase [Cajas](#cajas) más abajo.
- **`_id`:** la clave primaria de la **clasificación** final, igual que el `pk` de la lista. Es el identificador de la
  clasificación, no de una observación: las filas de una misma imagen lo comparten (comprobado: un conejo y un lince en
  una imagen son dos filas con el mismo `_id`). Es lo que necesita la importación.
- **`observationID`:** solo el **número de fila** de la tabla que pediste. Cambia con los filtros (la misma observación
  es 4 en la tabla entera y 1 con `sex=male`) y con el formato (en v1 la misma observación es 4 con `camtrapdp=False` y
  28 con `camtrapdp=True`), así que no identifica nada y no se puede comparar entre dos peticiones. Una observación no
  tiene identificador propio: para volver a encontrarla, usa `_id` y la especie.

#### Varias cosas en una imagen

Son varias observaciones de **una** clasificación, una fila cada una, con el mismo `_id` y distinto `observationID`
(comprobado en v1 y v2: un conejo y un lince en una imagen dan dos filas). Varios animales de la **misma** especie son
una observación con un `count` (un conejo dos veces es `count=2`, una fila). Las cajas, que son opcionales, las guardan
de forma distinta las dos versiones de Trapper:

#### Cajas

| | Trapper v1 | Trapper v2 |
|---|---|---|
| Guardado por observación | una **lista de cajas**: `[[x, y, w, h], [x, y, w, h]]` | **una** caja: `[x, y, w, h]`, la de la primera aparición (según el modelo de Trapper) |
| `camtrapdp=False` | una fila por observación, `bboxes` es la lista | una fila por observación, `bboxes` es `[x, y, w, h]` |
| `camtrapdp=True` (por defecto) | **una fila por caja**, cada una con `count` 1 | una fila por observación, con `bboxX`, `bboxY`, `bboxWidth`, `bboxHeight` |

Así que en v1 una observación de `count=2` con dos cajas son **dos filas** en el formato por defecto, y una en el otro.
Son coordenadas relativas (de 0 a 1). Una caja es opcional: `[]` cuando no hay.

Con `camtrapdp=False` el SDK lee las dos formas en `row.bboxes`, una lista de `BBox` (una observación de v2 tiene una).

!!! warning "Una caja con la forma de la otra versión rompe toda la tabla de resultados"
    El formato por defecto (`camtrapdp=True`) contesta **`500` para todo el proyecto** si una fila tiene sus cajas con la
    forma de la otra versión (una caja plana en v1, una lista de cajas en v2). Me lo encontré al escribir datos de prueba
    a mano; no se comprobó si las herramientas de cada versión pueden producirlo. El formato `camtrapdp=False` sigue
    funcionando.

!!! note "Dos personas, una imagen"
    La tabla de resultados tiene solo la clasificación **final**, así que nunca contiene las observaciones de dos
    usuarios sobre la misma imagen. `user_classifications` lista **todas**, cada una un registro propio (comprobado con
    tres usuarios sobre una imagen: tres registros, con su `pk` y su propietario), y `approved` marca aquella de la que se
    toma la clasificación final. Al aprobar otra, la final la **copia** (en v1 sustituye las observaciones, cajas
    incluidas; las demás quedan como estaban), y la marca `approved` se mueve.

    Trapper no empareja las observaciones de dos clasificaciones (según su código y comprobado en v1 y v2): no hay enlace
    entre "el conejo de ana" y "el conejo de luis", y la lista de clasificaciones de usuario **no trae las cajas** (solo
    `bboxes: true`; sí la especie, el tipo y el conteo), así que por la API las cajas de la clasificación de un usuario no
    se pueden leer hasta que se aprueba, y entonces están en la tabla de resultados. Su único uso de las cajas es la
    tarea `CopyBboxesFromAI`, que copia las cajas de una clasificación de la IA a la del experto aprobada **cuando las dos
    tienen el mismo conteo total y tipo de observación y los objetos del experto son indistinguibles**, repartiéndolas al
    azar (su docstring). Para saber si dos observaciones son el mismo animal, compara su especie y su conteo y, solo en la
    clasificación aprobada, sus cajas (su solapamiento).

!!! note "No confundir con la tabla de media"
    [`client.classification_media`](classification_media.md) es la tabla de los *ficheros* del proyecto; esto es *lo que
    muestran*. Se unen por `mediaID`: hay un ejemplo allí.

!!! note "Leer y luego editar"
    La API no puede crear, editar ni aprobar una clasificación: la lista es de solo lectura (`Allow: GET, HEAD, OPTIONS`
    en v1 y v2) y la única escritura es la [importación](#importar-observaciones-desde-un-csv). Para corregir
    clasificaciones con un script: exporta la tabla de resultados con **`camtrapdp=False`** (el formato que lleva `_id`,
    que la importación exige; el `camtrapdp=True` por defecto no lo lleva), edítala e impórtala.

**Endpoints:**

- `GET /media_classification/api/classifications` (listado + detalle)
- `GET /media_classification/api/classifications/results/{project_id}/` — exportación CSV/modelos de las observaciones de un proyecto
- `POST /media_classification/api/classifications/import/` — importa observaciones desde un CSV

## Filtros

| Parámetro | Tipo | Descripción |
|---|---|---|
| `project` | PK | El proyecto de la lista. **Obligatorio para `deployment` y `collection`**: Trapper los comprueba contra los del proyecto y, sin él, contesta `400 "Select a valid choice"` (que parece decir que el deployment no existe), así que el SDK lanza un `ValueError` antes de la petición. Los métodos por proyecto de más abajo lo toman de la URL |
| `owner` | booleano | `true` = recursos donde el usuario es propietario/gestor |
| `deployment` | lista de PK | PK de despliegue (necesita `project`) |
| `collection` | lista de PK | La pk del **vínculo entre el proyecto y la colección**, no la de la colección (necesita `project`; véase la entrada 51 de `TRAPPER_API_IMPROVEMENTS.md`) |
| `locations_map` | PK separadas por comas | Filtra por PK de localización |
| `rdate_from` / `rdate_to` | fecha | Rango de `date_recorded` |
| `rtime_from` / `rtime_to` | HH:MM | Rango de hora del día |
| `ftype` | opción | Tipo de recurso (IMAGE, VIDEO, ...) |
| `bboxes` | booleano | Tiene cajas delimitadoras |
| `classified`, `classified_ai` | booleano | Tiene una clasificación de un usuario / de la IA (en **v2** la tabla de resultados y la de media contestan `500` a estos dos; la lista funciona) |
| `approved` | booleano | Aprobada. Funciona en **las dos**: Trapper v1 ignora `approved` y llama `status` al mismo filtro, así que el SDK lo envía como `status` allí |
| `status` | booleano | Aprobada, el nombre propio de Trapper v1 (Trapper v2 lo ignora, y el SDK avisa) |
| `species` | lista de PK | Filtra por PK de especie |
| `observation_type` | opción | Filtra por tipo de observación |
| `sex` | opción | Filtra por sexo |
| `age` | opción | Filtra por edad |

!!! warning "Filtros que este endpoint ignora"
    Trapper ignora un parámetro que no conoce **sin dar error**, y la lista vuelve sin filtrar. Además de los de
    arriba, `user`, `feedback`, `confidence` y `ai_provider`, que una versión anterior de esta guía listaba, no hacen
    nada aquí (comprobado en v1 y v2: `user=1` y `ai_provider=1` devuelven todas las filas; son de las listas de
    clasificaciones de usuario y de IA). Un filtro que no deja ninguna fila contesta `200` con una lista vacía, pero la
    tabla de resultados y la de media contestan `400 "Empty queryset..."`, que el SDK lee como un resultado vacío (es también
    la respuesta a un permiso que falta).

    El SDK emite un `UnknownFilterWarning` que nombra un parámetro que la versión del servidor no aplica (la petición se
    envía igualmente). Trapper también hace un filtro de cada atributo personalizado del clasificador del proyecto, que el
    SDK no puede conocer: el aviso lo dice, y `warnings.simplefilter("ignore", err.UnknownFilterWarning)` lo silencia.

## Los seis patrones de acceso

```python
page = client.classification_results.get(page=1, page_size=50, approved=True)
for row in client.classification_results.where(species=42):
    print(row)
result = client.classification_results.get_all(page_size=100)
row = client.classification_results.find(1)
```

Consulta [Uso](../usage.md) si algo de esto te resulta desconocido: es la misma interfaz en todos los componentes.

!!! warning "La lista no tiene un orden estable"
    Trapper no ordena la lista de clasificaciones, así que sus páginas repiten unas filas y se saltan otras.
    `where()`, `all()` y `get_all()` la piden en páginas de 500, lo máximo que envía Trapper: una lista que cabe se
    lee en una petición y sale completa. Una más larga se lee página a página quitando las filas repetidas, y un
    `UnstableOrderWarning` avisa de que pueden faltar algunas — acótala con un filtro (`project`, `deployment`, ...).
    `get()` devuelve la página que pides, tal como llega.

## Anotar y aprobar (solo Trapper v2)

En la API nueva se puede anotar, aprobar y comentar una clasificación sin CSV. El `classification_id` de estos métodos es
la clasificación **final** del recurso. Necesitan un token de acceso; en v1 lanzan `UnsupportedVersionError`.

```python
from trapper_client import Observation

project = client.classification_projects.find(1)
species = client.classificators.find(project.classificator).species     # las especies del clasificador
fox = next(s for s in species if s.latin_name == "Vulpes vulpes")
final = next(c for c in client.classification_results.where(query={"project": project.pk}) if not c.approved)

annotation = client.classification_results.annotate(                    # la tuya; sustituye a la anterior
    final, [Observation(observation_type="animal", species=fox, count=2)])
client.classification_results.approve(final, annotation.owner)          # propietario y administradores
client.classification_results.give_feedback(final, [Observation(observation_type="animal", species=fox, count=3)])

result = client.classification_results.annotate_many(                   # un conjunto de recursos
    project, [15, 21, 22], Observation(observation_type="animal", species=fox, count=1))
print([(s.id, s.reason) for s in result.skipped])                       # [(22, "approved")]

client.ai_classifications.annotate(                                     # la anotación de un modelo
    final, ai_provider_id=1,
    observations=[Observation(observation_type="animal", species=fox, count=1, confidence=0.8)])
```

| Método | Qué hace |
|---|---|
| `annotate`, `annotate_many` | Crea o sustituye tu anotación de un recurso, o aplica una a un conjunto |
| `set_group_annotations`, `set_group_annotations_many` | Sustituye tus recuentos que no van ligados a un objeto, en un recurso o en un conjunto (hasta 10 000) |
| `approve` | Convierte la anotación de un usuario en el resultado (de un recurso en un recurso) |
| `give_feedback`, `give_feedback_many` | Comenta, con observaciones, recursos aprobados |
| `delete_annotations`, `delete_user_annotation` | Borra las tuyas, o la de un usuario (administradores) |
| `mark_favorite` | Añade un recurso a tus favoritos, o lo quita (`is_favorite=False`); no alterna |
| `request_new_species` | Pide a los administradores del proyecto que añadan una especie (50 y 500 caracteres como máximo; Trapper permite 10 por hora y usuario, después `err.TooManyRequestsError`) |
| `ai_classifications.annotate` | Registra la anotación de un modelo |

Ten en cuenta:

- **Una especie fuera del clasificador se guarda.** Trapper acepta cualquier especie que tenga; si el clasificador no
  la ofrece, llega un `err.AnnotationValueWarning`. Los atributos que el clasificador no registra, y las anotaciones de
  grupo que no activa, son un `err.BadRequestError`. Para rechazarla antes de guardar, pasa `check_species=True` a
  `annotate()`, `annotate_many()`, `give_feedback()`, `give_feedback_many()`, `set_group_annotations()`, `set_group_annotations_many()` o
  `ai_classifications.annotate()`: un `ValueError` nombra las especies que el clasificador del proyecto no lista. Lee el
  proyecto y su clasificador una vez y los guarda 5 minutos; un clasificador vacío ofrece todas las especies. Trapper
  acepta también los **ancestros** de una especie listada (un género de una de ellas), que el SDK no puede saber, así que
  esta comprobación los rechaza: déjala apagada si anotas a un rango superior.
- **Un conjunto puede quedar a medias.** Trapper responde con éxito; los recursos que deja están en `skipped` y se emite
  un `SkippedAnnotationsWarning`.
- **`Observation` rechaza las claves desconocidas.** Los atributos propios del clasificador van en `attributes`, y
  `derived_from` indica la observación (su `pk`) de la que se editó la tuya, como la de la IA.
- **En proyectos de ciencia ciudadana** la cuenta debe haber aceptado los términos RGPD y de uso (si no, `403`), y un
  experto solo anota lo que le muestra la aplicación de ciencia ciudadana.

## De dónde vienen los resultados (Trapper v2)

Una clasificación de la API nueva dice quién la hizo. La final tiene `approved_by`, `approved_at`,
`source_classification` y `ai_classifications`; cada observación de una clasificación de usuario o de IA tiene
`derived_from`, `ai_run`, `ai_provider` y `predictions`.

```python
ai = next(iter(client.ai_classifications.where(project=1, with_candidates=True)))  # candidatos de cada predicción
run = client.ai_runs.find(ai.ai_run)                       # estado, tiempos, recuentos y etapas de los modelos
client.ai_runs.snapshot(run)                               # los ajustes que usó
client.classification_results.predictions(ai)              # por observación; no vale una clasificación final
client.classification_results.download_frames(ai, "frames.msgpack.zst")   # todas las cajas, MessagePack zstd
```

## Exportación de observaciones, limitada a un proyecto

El endpoint de exportación devuelve un esquema *distinto* al anterior: filas de observación con formato
CamtrapDP o de Trapper (`ClassificationRecordExport`), según lo que devuelva el servidor:

```python
# Una página
page = client.classification_results.get_project_results(
    project_id=7, page=1, page_size=50, approved=True,
)
for row in page.results:
    print(row.observationID, row.scientificName)

# Iteración perezosa
for row in client.classification_results.where_project_results(project_id=7):
    print(row)

# Directamente a CSV
client.classification_results.export_project_results(project_id=7, file="observations.csv")

# O recibir instancias de modelo en lugar de un fichero
records = client.classification_results.export_project_results(project_id=7, file=None)
```

Campo adicional en los endpoints de exportación:

| Parámetro | Tipo | Por defecto | Descripción |
|---|---|---|---|
| `camtrapdp` | booleano | `True` | `True` = filas en el estándar CamtrapDP, `False` = formato interno de Trapper |

## Anotaciones en JSONL o CSV (solo Trapper v2)

`export_annotations()` escribe las clasificaciones de un proyecto en un formato sencillo, para analizarlas o
compartirlas. JSONL tiene **un registro por clasificación** con sus observaciones anidadas; CSV tiene **una fila por
observación** (una clasificación sin ninguna, un blanco, es una fila con las columnas de la observación vacías). El
formato sale del sufijo del fichero.

```python
done = client.classification_results.export_annotations(
    project_id=7, file="annotations.jsonl",
    approved=True,               # los filtros de where()
    include_resource=True,       # nombre, fecha, despliegue ... y no solo el pk
    include_predictions=True,    # lo que dijeron los modelos de IA de cada recurso
)
print(done)   # AnnotationExport(path=..., format='jsonl', classifications=1250, rows=1250)
```

Se escribe en streaming: el fichero va saliendo a medida que llegan las páginas, en un `.part` junto a él, y se mueve a su
sitio cuando está entero. Lo único que se guarda en memoria, con `include_predictions=True`, es un índice compacto de
las clasificaciones de IA, leído una vez y no fila a fila. `ai_provider=` y `ai_run=` eligen un solo modelo para las
predicciones.

Un registro JSONL:

```json
{"classification": 12, "project": 7, "approved": true, "approved_by": "ana", "approved_at": "2026-12-09T10:00:00+00:00",
 "updated_at": "...", "resource": 5,
 "observations": [{"observation": 31, "observation_type": "animal", "species": "Lynx pardinus", "count": 1,
                   "sex": "male", "age": "adult", "behaviour": "undefined", "individual_id": null,
                   "bbox": [0.1, 0.2, 0.3, 0.4], "observation_level": "group", "first_frame_index": 0, "distance": null,
                   "attrs": {"collar": "yes"}, "attr_confidence": null}],
 "predictions": [{"ai_classification": 54, "ai_provider": 1, "ai_provider_name": "...", "ai_run": "...",
                  "observations": [{"observation": 28, "species": "Lynx pardinus", "confidence": 0.93,
                                    "predictions": [{"attribute_type": "species", "value": "Lynx pardinus",
                                                     "numeric_value": null, "species": "Lynx pardinus",
                                                     "confidence": 0.93, "is_winner": true,
                                                     "candidates": [{"label": "", "value": "Lynx lynx",
                                                                     "species": "Lynx lynx", "confidence": 0.05}]}]}]}]}
```

Con `include_resource=True`, `resource` es un objeto: `pk`, `name`, `resource_type`, `mime`, `date_recorded`,
`deployment` (su pk), `deployment_id` (su id legible) y `url`. En CSV son las columnas `resource_*`, y `predictions`
es una columna con un texto JSON, igual que `bbox`, `attrs` y `attr_confidence`. `attrs` guarda los atributos personalizados del clasificador del proyecto, distintos en cada uno, así que van en una sola columna y la cabecera no cambia. Cada predicción dice quién la hizo (`ai_provider`, `ai_provider_name`, `ai_run`, `stage_order`, `created_at`), porque las predicciones de una observación pueden venir de etapas o modelos distintos. Una predicción de un número (un recuento) lo lleva en `numeric_value` y deja `value` vacío; una de especie lleva `species` (su nombre latino). Los `candidates` de cada predicción (las alternativas que dio el modelo) vienen rellenos cuando el servidor los tiene. Los nombres son los propios de Trapper, no los de Camtrap DP: para
filas Camtrap DP usa `export_project_results()`, más arriba.

**Hojas de cálculo.** Una celda de texto que empieza por `=`, `+`, `-`, `@`, un tabulador o un retorno se ejecutaría
como fórmula al abrir el CSV en una hoja de cálculo, y el texto de una anotación es libre (un id de individuo, un
nombre). Por defecto el CSV pone un `'` delante de esa celda, para que la hoja la muestre. Pasa
`spreadsheet_safe=False` para escribir el texto tal cual (para un programa que lee el CSV); JSONL nunca se cambia.

Envía un evento de `progress_callback` por clasificación (`task="export"`, `unit="classifications"`).

## Un dataset para entrenar un modelo (solo Trapper v2)

`export_dataset()` descarga las imágenes de un proyecto y escribe sus cajas con la estructura que espera una herramienta
de entrenamiento: **YOLO**, **COCO** o **MegaDetector**.

```python
done = client.classification_results.export_dataset(
    project_id=7, directory="dataset/",
    format="yolo",               # "coco" (por defecto), "yolo" o "megadetector"
    source="human",              # las clasificaciones finales; "ai" para las cajas de los modelos
    val_fraction=0.2,            # aparta una quinta parte de las imágenes para validación
)
print(done)   # DatasetExport(images=840, boxes=1213, classes={'Lynx pardinus': 0, ...}, splits={'train': 672, 'val': 168})
```

| Formato | Qué se escribe |
|---|---|
| `yolo` | `images/<split>/`, `labels/<split>/<imagen>.txt` (`clase cx cy w h`, normalizado), `classes.txt` y `data.yaml` (con `val` solo si hay partición de validación: pasa `val_fraction`) |
| `coco` | `images/<split>/` y `annotations/instances_<split>.json` (cajas en píxeles `[x, y, w, h]`, categorías desde 1) |
| `megadetector` | `images/` y `megadetector.json` (`detection_categories`, `classification_categories`, cajas normalizadas `[x, y, w, h]`) |

**De dónde salen las cajas.** Una caja es el `bbox` de una observación, `[x, y, w, h]` normalizado de 0 a 1 desde la
esquina superior izquierda. `source="human"` lee las clasificaciones finales (`approved=True` por defecto; `None` las
toma todas); `source="ai"` lee las clasificaciones de IA y guarda su `confidence` (`score` en COCO, `conf` en
MegaDetector), y `min_confidence=` descarta las débiles. No se mezclan. Una observación sin caja no es una detección y se
deja fuera, una caja que se sale de la imagen se recorta a ella, y una sin área se descarta. Con `source="ai"`, pasa
`ai_provider=` o `ai_run=` para elegir un modelo: una imagen con las clasificaciones de varios recibiría las cajas de todos.

**Las clases.** La clase de una caja es la especie (su nombre latino) de un animal, o el tipo de la observación
(`human`, `vehicle`) en las demás. Los ids siguen el orden de `classes=[...]` si lo das (una caja de otra clase se deja
fuera), y si no el orden alfabético de los nombres encontrados, así que el mismo proyecto da los mismos ids. Están en
`done.classes`, `classes.txt`, `data.yaml` y las categorías del JSON, con los ids que hay en los ficheros: desde 0 en
YOLO, desde 1 en COCO. En MegaDetector el fichero tiene dos clases de categoría: las detecciones (`animal` 1, `person` 2,
`vehicle` 3, que son las del formato y no están en `done.classes`) y la clasificación de la especie de un animal, que son
las de `done.classes`, desde 0, así que un proyecto sin especies no tiene ninguna.

**La partición.** `val_fraction=0.2` aparta cerca de una quinta parte de las imágenes. Cuáles depende del resource y de
`seed=`, así que es igual en cada ejecución y un resource nunca cambia de lado. MegaDetector tiene un solo fichero y no
puede apartar una partición.

**El fichero de MegaDetector** declara `format_version` `"1.4"` y lleva el `max_detection_conf` de cada imagen, que la
documentación actual del formato (1.6) ya no lista. Es válido como la versión que dice ser, y las detecciones van en el
orden de las observaciones (no por confianza). Si una herramienta necesita una versión más nueva, cambia esa línea.

**Las imágenes.** Los originales se descargan de `max_workers=4` en `max_workers=4` y un fichero que ya está no se baja
otra vez, así que una exportación interrumpida se continúa ejecutándola de nuevo. La carpeta guarda
`.trapper-dataset.json`, la lista de los ficheros que el SDK escribió en ella: si exportas a la misma carpeta con otros
parámetros (otro `seed`, otro formato, otras `classes`), una imagen que cambia de partición se mueve (no se descarga
otra vez) y lo que ya no pertenece al dataset se borra, así que una imagen de validación no queda también en `train`. Un
fichero que el SDK no escribió no se toca nunca (una imagen que ya estaba en su sitio se usa tal cual, y nunca se mueve ni
se borra: si su recurso pasara ahora a la otra partición, se queda en la de tu imagen, y un aviso lo dice). Una imagen
solo entra en la lista cuando está en su sitio; durante una ejecución se anotan en `.trapper-dataset.journal`, así que una
ejecución cortada no las pierde. La lista solo puede hacer que borre lo que está dentro de la carpeta y
tiene la forma de lo que escribe (`images/`, `labels/`, `annotations/` y los ficheros de arriba; nunca una ruta con `..`).
No distingue una imagen que escribió el SDK de un fichero tuyo con la misma forma en esas carpetas, así que no guardes
ficheros tuyos en `images/<split>/` de una carpeta de dataset. Una descarga que falla no detiene el resto: la imagen se
deja fuera y queda en `done.failed` (`{pk del resource: error}`, sin ningún token). `download_images=False` no descarga
nada: COCO necesita entonces las imágenes en su sitio, para leer su tamaño, y las de un export anterior se siguen
moviendo o borrando cuando cambia la selección. Una imagen sin cajas se deja fuera salvo con `include_empty=True`; con
una fuente humana, una imagen sin cajas es una en la que nadie dibujó una caja, que no es lo mismo que una imagen sin
nada. Un vídeo o un sonido no es una imagen y se cuenta en `done.skipped`.

**Cómo tiene que ser la carpeta.**

- **Sin enlaces** en `images`, `labels`, `annotations`, los ficheros de arriba ni nada de lo que haya debajo: es un
  `ValueError` antes de descargar o escribir nada. La carpeta en sí puede ser un enlace, para tener el dataset en otro
  disco.
- **Nombres propios.** `classes.txt`, `data.yaml`, `megadetector.json`, `annotations/instances_<split>.json` y las
  etiquetas de las imágenes se escriben encima de lo que haya en esas rutas, y un export posterior puede borrarlos. No
  guardes ficheros tuyos con esos nombres.
- **Un solo servidor.** `.trapper-dataset.json` anota cuál, y una carpeta con el dataset de otro es un `ValueError`.
- **Un export cada vez.** Dos a la vez en la misma carpeta no están soportados.
- **Se modifica en el sitio.** Un export que falla o se corta deja la carpeta a medias: ejecútalo otra vez, o exporta a
  una carpeta nueva si el dataset anterior tiene que seguir como estaba hasta que el nuevo esté listo.

Las clasificaciones y las cajas se leen primero y se guardan en memoria (son pequeñas); las imágenes no. Envía un
evento de `progress_callback` por imagen (`task="export"`, `unit="images"`).

## Importar observaciones desde un CSV

A diferencia de la importación de localizaciones y despliegues (que simula un formulario HTML), este es un
**endpoint REST real, autenticado con token**: la forma correcta de hacer una importación, y el modelo
al que las soluciones de localizaciones y despliegues explícitamente no llegan.

```python
result = client.classification_results.import_classifications(
    project_id=7,
    file="observations.csv",
    approve=True,
    import_bboxes=True,
    import_expert_classifications=True,
    import_ai_classifications=False,   # pon True + ai_provider_id para importar también filas de IA
    overwrite_attrs=False,             # True solo funciona en Trapper v1
)
print(result.data.message, result.data.task_id)
```

Si el servidor ejecuta la importación como una tarea de Celery, `result.data.task_id` tiene valor y el
mensaje indica que se está ejecutando de forma asíncrona; si no, el mensaje refleja el resultado
síncrono.

La **API nueva siempre la encola** (`202`, desde Trapper `27c0250`): `result.data.message` y `result.data.task_id` se
leen igual que en v1, y `client.tasks.wait(result)` espera a que la importación se haya ejecutado, y lanza
`err.TaskFailedError` (con la tarea y su `error`) si falló. Ver [Tareas en segundo plano](tasks.es.md).

Por defecto, `check_table=True` comprueba la tabla en local antes de enviarla (columnas `_id` y
`classificationMethod` presentes, `sex` solo `female`/`male`) y lanza un `ValueError` que nombra el
problema, en lugar de dejar que Trapper responda con un HTTP 500 sin explicación. Usa
`check_table=False` para omitir la comprobación.

La columna `bboxes` (con `import_bboxes=True`) es una lista JSON cuya forma **depende de la versión**:

| Versión | Una fila con dos cajas |
|---|---|
| v1 | `[[0.1, 0.2, 0.3, 0.4], [0.5, 0.5, 0.1, 0.1]]` en una sola fila |
| v2 | dos filas, cada una con su caja: `[0.1, 0.2, 0.3, 0.4]` y `[0.5, 0.5, 0.1, 0.1]` |

Trapper v2 guarda sin protestar la forma de v1, y a partir de ahí **todas** las exportaciones del proyecto fallan
(los resultados con un 500 y el paquete con un 400). Por eso `check_table` comprueba también esta columna según la
versión del servidor, y que cada celda sea JSON válido (Trapper descarta en silencio la que no lo es).

### Dividir CSV grandes

Igual que `import_locations`/`import_deployments`, acepta `split`/`delay`/`chunk_size` para dividir un
CSV grande en varios fragmentos más pequeños y autocontenidos (cada uno repite la fila de cabecera),
subidos de uno en uno con una pausa entre ellos:

```python
results = client.classification_results.import_classifications(
    project_id=7, file="huge_observations.csv",
    split=True, delay=2,  # fragmentos de <=512 KiB, separados 2 s
)
for r in results:
    print(r.data.message, r.data.task_id)
```

Con `split=True` el valor devuelto es una **lista** de resultados (uno por fragmento), en lugar de uno solo.

### Reintentar una subida fallida

Si no se puede establecer la conexión con el servidor, la subida falla con un error de red en lugar de
una respuesta de error normal.
`retry_attempts`/`retry_min_wait`/`retry_max_wait` reintentan ese modo de fallo concreto (con
[tenacity](https://github.com/jd/tenacity) y espera exponencial), nunca una respuesta 4xx/5xx, porque
es un fallo de validación que un reintento no arregla:

```python
client.classification_results.import_classifications(
    project_id=7, file="observations.csv",
    split=True, chunk_size=128 * 1024,  # fragmentos más pequeños si el servidor sigue agotando el tiempo
    retry_attempts=5, retry_min_wait=2, retry_max_wait=30,
)
```

Usa `retry_attempts=1` para desactivar los reintentos.

!!! warning "Por defecto solo se reintenta un fallo al conectar"
    Tras un agotamiento de tiempo de lectura o una conexión cortada, el servidor puede haber procesado ya la
    petición, y estas importaciones no llevan clave de idempotencia: reenviarla podría importar las mismas filas
    dos veces (o fallar por lo que escribió el primer intento). Por eso, por defecto solo se reintentan los fallos
    en los que la petición no llegó a enviarse (no se puede abrir la conexión, o no hay ninguna libre).
    `retry_ambiguous=True` reintenta también los resultados desconocidos: úsalo solo en una importación que
    puedas repetir sin riesgo, y comprueba el resultado después.

!!! note "Este endpoint no lo necesita como las localizaciones y los despliegues"
    A diferencia de las localizaciones y los despliegues, este es un endpoint REST real pensado para
    recibir un fichero completo en una sola petición: recurre a `split` solo si un CSV grande choca
    con un límite de tamaño de petición o agota el tiempo.

!!! note "Esto actualiza clasificaciones existentes: no crea observaciones nuevas"
    La columna `_id` del CSV debe referirse a clasificaciones que **ya existen** en el proyecto de
    destino (el servidor la comprueba contra una lista blanca de PK de clasificación de ese proyecto y
    rechaza cualquier otra). Esta importación vuelve a aplicar datos de clasificación de expertos o de IA
    (especie, recuento, aprobación, ...) a esas filas existentes; no sirve para añadir observaciones
    totalmente nuevas.

!!! warning "Una tabla inválida da un HTTP 500"
    Cuando la tabla no supera la validación, Trapper (v1 y v2) responde con un HTTP 500 sin detalle,
    porque no puede serializar su informe de validación. El `APIError` lo indica y enumera qué revisar.

También hay un script listo para ejecutar: [`examples/import_classifications.py`](https://github.com/wildintelproject/wildintelproject-trapper-sdk/blob/refactor/examples/import_classifications.py).
Tiene un modo `--fetch N` que escribe en un CSV N filas de observaciones *reales* ya existentes en tu
propio proyecto (solo lectura, seguro): como un CSV con valores `_id` inventados siempre será
rechazado, es la forma práctica de obtener algo con lo que probar de verdad.

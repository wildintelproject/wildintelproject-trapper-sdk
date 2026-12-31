# Uso

## Crear un cliente

Autenticación con un token estático:

```python
from trapper_client import TrapperClient

client = TrapperClient(
    base_url="https://your-trapper.example",
    access_token="<token>",
)
```

O con usuario y contraseña:

```python
client = TrapperClient(
    base_url="https://your-trapper.example",
    user_name="user",
    user_password="password",
)
```

### Un servidor con su propio certificado

Un servidor con un certificado autofirmado, o firmado por la CA de tu institución, no es de confianza por defecto. Pasa el
certificado de la CA (un fichero en formato PEM) como `verify_ssl`:

```python
client = TrapperClient(
    base_url="https://your-trapper.example",
    access_token="<token>",
    verify_ssl="/etc/ssl/institution-ca.pem",   # o un Path
)
```

`verify_ssl=True` (el valor por defecto) usa la CA del sistema y `verify_ssl=False` desactiva la comprobación, solo para un
servidor de pruebas. `verify_ssl=None` es `True`, y un `ssl.SSLContext` tuyo se usa tal cual. Una ruta que no es un fichero, o que no es un certificado, lanza `ValueError` al crear el cliente.
Cuando el certificado de un servidor no es de confianza, `err.CertificateVerificationError` (un `OSError`, no un `APIError`: el servidor no respondió) lo dice y qué pasar; los uploaders también la lanzan.

Cada recurso está disponible como atributo de `client`: `client.locations`, `client.deployments`,
`client.classification_results`, etc. (la lista completa está en la página de [Inicio](index.md#recursos-disponibles)).
Todos comparten exactamente la misma interfaz que se describe a continuación, porque la heredan de la
misma clase base (`TrapperComponent`). Aprenderla una vez significa que ya sabes usar todos los
componentes del SDK.

Con `trapper_version="auto"` (el valor por defecto) el cliente detecta si el servidor es Trapper v1 o
v2; consulta [Versiones de Trapper](guide/versions.md).

---

## Los seis patrones de acceso

Todos los componentes exponen los mismos seis métodos. Se diferencian solo en *cuántos* datos traen y
*cuándo*:

| Método | Devuelve | Úsalo cuando... |
|---|---|---|
| `get(page=1, page_size=50, **filters)` | Una página `PaginatedResult` | Quieres una página concreta, p. ej. para construir tu propia paginación |
| `get_all(page_size=100, **filters)` | Un `PaginatedResult` con *todos* los elementos unidos | Quieres todo de una vez y cabe cómodamente en memoria |
| `where(**filters)` | Iterador perezoso `APIQuery` | Quieres recorrer los elementos página a página, sin cargarlos todos de entrada |
| `all(**filters)` | Igual que `where()`: es un simple alias | Solo quieres leer «recorre todo este recurso» |
| `find(pk)` | Una instancia de modelo tipada | Ya conoces la clave primaria |
| `export(file=..., **filters)` | `Path` a un CSV, o `list[Model]` si `file=None` | Quieres volcar a CSV, o instancias de modelo sin gestionar paginación |

Cada argumento `**filters` se convierte en un parámetro de la query string enviada al servidor; cuáles
se aceptan depende del componente (consulta la página de cada componente en **Guías de componentes**).

### `get()` — una página

```python
page = client.locations.get(page=1, page_size=25)

print(page.pagination.count)   # total de elementos en el servidor
print(page.pagination.pages)   # número total de páginas
for loc in page.results:
    print(loc.pk, loc.name)
```

Pasa argumentos adicionales para filtrar los resultados:

```python
page = client.deployments.get(page=1, page_size=50, research_project=3)
```

### `get_all()` — todas las páginas, unidas

`get_all()` llama a `get()` repetidamente y une todas las páginas en un único `PaginatedResult`. Es
cómodo, pero carga todo en memoria antes de devolver.

```python
result = client.research_projects.get_all(page_size=100)
print(len(result.results), "projects")
```

### `where()` y `all()` — iteración perezosa

`where()` devuelve un [`APIQuery`](api/api_query.md): las páginas se piden bajo demanda mientras
iteras, así que el uso de memoria se mantiene constante sea cual sea el número de elementos del
servidor.

```python
for loc in client.locations.where(page_size=100):
    print(loc.pk, loc.name)
```

`all()` es exactamente el mismo método con otro nombre; usa el que se lea mejor en cada caso:

```python
for loc in client.locations.all():
    print(loc.pk, loc.name)
```

Ambos aceptan los mismos argumentos: filtros de consulta como palabras clave, más un `filter_fn`
aplicado en el cliente:

```python
active = client.deployments.where(
    page_size=50,
    filter_fn=lambda d: d.end_date is None,
)
for dep in active:
    print(dep.pk)
```

Y ambos pueden usarse como gestor de contexto para parar antes sin agotar el iterador:

```python
with client.locations.where(page_size=50) as query:
    first_ten = [next(query) for _ in range(10)]
```

### `find()` — un elemento por su PK

```python
loc = client.locations.find(42)
print(loc.name, loc.coordinates)
```

### `export()` — volcar a CSV (o recibir modelos)

`export()` escribe todos los resultados en un CSV y devuelve la ruta:

```python
path = client.locations.export(file="locations.csv")
print(f"Saved to {path}")
```

El CSV se escribe con los nombres de columna del SDK (`pk`, `location_id`, ...), ordenadas
alfabéticamente. Para guardar el fichero **tal como lo envía Trapper**, con su cabecera, el orden de sus
columnas y sus valores (`locationID`, `_id`, `ignoreDST`, ...), pasa `raw=True` (necesita `file`, y
`validate` no se aplica):

```python
client.locations.export(file="locations.csv", raw=True)
```

Pasa `file=None` para recibir una lista de instancias de modelo, sin CSV de por medio: simplemente
todos los elementos descargados y parseados:

```python
records = client.deployments.export(file=None)
```

Algunos componentes validan o exportan un esquema *distinto* al que usan `get()`/`where()` (por
ejemplo, filas con formato CamtrapDP en lugar del formato interno de Trapper). Es el `export_schema`, y
se documenta en la página de cada componente cuando aplica.

---

`find()` lanza `err.NotFoundError` cuando no existe el elemento; con `raise_if_missing=False` devuelve `None`:

```python
loc = client.locations.find(999999, raise_if_missing=False)   # None
```

### `first()`: un solo elemento que cumpla los filtros

`first()` admite los filtros de `where()` y devuelve el primer elemento. Si no hay ninguno lanza `err.NotFoundError`;
con `raise_if_missing=False` devuelve `None`:

```python
dep = client.deployments.first(research_project=1)
loc = client.locations.first(search="don-99", raise_if_missing=False)   # None si no hay ninguna
```

`find(pk)` es para cuando conoces la clave primaria. El orden es el de la lista (por `pk` en v2), y `search` busca
parte de un texto: para exigir un valor exacto añade `filter_fn=lambda l: l.location_id == "don-01"`.

### `exists()`: ¿hay alguno?

`exists()` admite los mismos filtros y responde `True` o `False`, pidiendo una sola fila al servidor:

```python
if not client.deployments.exists(research_project=1):
    print("todavía no hay despliegues")
```

`False` quiere decir que la cuenta no ve ninguno. Un filtro de texto como `search` busca partes de un valor: para
uno exacto añade `filter_fn`.

### `sole()`: exactamente uno

`sole()` es `first()` para cuando solo puede haber uno: lanza `err.NotFoundError` si no hay ningún elemento y
`err.MultipleResultsError` si hay más de uno.

```python
loc = client.locations.sole(search="don-01", filter_fn=lambda l: l.location_id == "don-01")
```

`search` por sí solo busca partes de un valor (`don-01` también encuentra `don-010`), de ahí el `filter_fn`.

### Sobre una consulta: `where(...).first()`

La consulta que devuelve `where()` (y los métodos `where_by_...()`) también tiene `first()`, `sole()` y `exists()`:

```python
client.locations.where(research_project=1).first(raise_if_missing=False)
client.locations.where(search="don-01").sole()
client.resources.where_by_location(42).exists()
```

Leen desde el principio, aunque ya hayas recorrido parte de la consulta, y no la consumen. En las consultas que
Trapper v2 responde con un fichero entero cada llamada vuelve a leerlo.

!!! warning "Consultas sobre un fichero entero (v2)"
    En v2 las observaciones, los medios y los recursos de una colección de un proyecto no se leen por páginas: `exists()`, `first()`, `sole()`, `count()`, `take()`, `pluck()`, `chunk()` y recorrer la consulta
    **lo vuelven a descargar todo cada vez**. No se guarda nada en caché, para que nunca recibas filas desfasadas. Si
    vas a usar el resultado más de una vez, léelo una sola:

    ```python
    rows = list(client.classification_media.where_project_media(1))
    if rows:
        print(len(rows), rows[0])
    ```

### Encadenar `where()`

Una consulta se puede acotar con otro `where()`; los filtros se suman (**y**):

```python
deployments = client.deployments.where(research_project=1)
if only_mine:
    deployments = deployments.where(owner=True)

deployments.where(filter_fn=lambda d: d.camera_model == "X").first(raise_if_missing=False)
```

Cada llamada da una consulta nueva y deja la anterior como estaba. Dar otra vez un filtro con otro valor es un
`ValueError`, no una sustitución. En las consultas sobre un fichero entero (observaciones y medios en v2) solo se
puede añadir `filter_fn`.

### `union()`: un "o"

Trapper no tiene un "o" entre filtros distintos. `union()` une consultas sobre el mismo endpoint: cada una se lee por su
cuenta, una tras otra, y se descarta la fila que ya llegó (por su `pk`).

```python
near = client.locations.where(search="don")
also = client.locations.where(search="sierra")
for location in near.union(also):             # también union(a, b, c)
    ...
near.union(also).count()                       # una fila de las dos cuenta una vez
```

No se pide nada hasta recorrerla, y la primera consulta se lee antes que la segunda. Se leen todas las filas, también
para `count()`. Funcionan `first()`, `exists()`, `sole()`, `take()`, `chunk()`, `pluck()` y `to_dataframe()`; `where()` y
`order_by()` no (acota cada consulta antes de unirlas, y usa `sorted()`). Para varios valores de **un** filtro que admite
una lista no hace falta: `client.deployments.where(location=[1, 2])`.

### `count()`, `take()` y `chunk()`

En un componente, con filtros, o sobre una consulta:

```python
client.deployments.count(research_project=1)               # cuántos hay
client.locations.where(research_project=1).take(10)        # una lista con los 10 primeros

for batch in client.resources.where(deployment=1).chunk(100):
    process(batch)                                         # listas de 100; la última puede ser menor
```

`count()` pide al servidor su total con una sola fila. Trapper guarda ese total en caché, así que puede ir
retrasado un rato (en v2 el SDK pide reconstruirlo, lo que no alcanza a todos los totales guardados):
`count(exact=True)` lee y cuenta las filas, como hace `count()` con un `filter_fn`. `chunk()` lee página a página: no borres ni
cambies lo que miran los filtros mientras lees, o se saltarán filas.

**Trapper v1 recorta sus listas** al total que guarda durante una hora, así que una lista leída otra vez después de
añadir filas vuelve incompleta, sin ningún aviso. El SDK le pide a v1 que vuelva a contar en cada lectura
(`clear_cache`), lo que lo arregla para las listas en su orden por defecto. **No** lo arregla para una lista pedida con
`order_by()` o `sort_by`: esa puede seguir incompleta hasta una hora. Para leerlo todo, no pidas orden y ordena tú las
filas.

### `order_by()`, `latest()` y `oldest()`

Ordena el servidor. Funcionan en un componente, con filtros, y sobre una consulta:

```python
client.locations.order_by("location_id", research_project=1)
client.deployments.where(location=3).latest("start_date").first()   # el que empezó el último
client.resources.latest().take(10)                                  # los 10 últimos creados (por pk)
```

Un segundo orden sustituye al primero. Un campo por el que la lista no se puede ordenar falla al leer la consulta
(`400` en v2, `500` en v1), y las dos versiones no ordenan por los mismos campos. En v1 las filas empatadas no tienen
un orden fijo. Las consultas que leen un fichero entero (observaciones y medios en v2) no se pueden ordenar: usa
`sorted()`.

### `pluck()` y `when()`

```python
client.locations.pluck("location_id", research_project=1)    # ['don-01', 'don-02', ...]

query = client.deployments.where(research_project=1)
query = query.when(solo_mios, lambda q: q.where(owner=True))  # solo si solo_mios
```

`pluck()` lee todas las filas. El paso de `when()` debe devolver una consulta; un tercer argumento se aplica cuando la
condición es falsa.

### `first_or_create()` y `update_or_create()`

Para localizaciones y despliegues, en v2, de modo que un script de carga se pueda repetir:

```python
location, created = client.locations.update_or_create(
    "don-07", research_project=1, longitude=-6.44, latitude=37.05, name="Don 7")

deployment, created = client.deployments.first_or_create(
    "2024A", research_project=1, location=location, start_date="2024-03-01T10:00:00")
```

Una localización se busca por su identificador en el proyecto de investigación, y un despliegue por su código en la
localización, comparados como los guarda Trapper (`"Don 07"` es `"don-07"`). `first_or_create()` deja como está lo que
ya existe; `update_or_create()` escribe en él los demás campos que se le den. No son atómicos.

### `find_many()`

Varios elementos por `pk`, sin una petición por cada uno:

```python
client.deployments.find_many([3, 1, 2])                        # en ese orden
client.locations.find_many([1, 999], raise_if_missing=False)   # solo los que haya
```

La respuesta sigue el orden de las claves, así que pasa una lista o una tupla: un `set` no tiene orden propio.
Envía las claves en tandas de 100. Una clave sin elemento lanza `NotFoundError` salvo con `raise_if_missing=False`.
Funciona en localizaciones, despliegues, recursos, colecciones, proyectos de investigación y de clasificación,
clasificadores, secuencias, especies, usuarios, resultados de clasificación y clasificaciones de usuario y de IA. Los
usuarios son la excepción a las tandas: v1 ignora el filtro, así que se lee la lista y se filtra en el cliente, y en v2
una cuenta que no es de personal pide los perfiles de uno en uno. Como v1 ignora todos los filtros de usuarios, allí `users.find_many()`
rechaza los filtros adicionales.

## Más allá de los seis patrones: métodos propios de cada componente

Varios componentes añaden sus propios métodos a los seis anteriores, porque su endpoint necesita algo
que la interfaz genérica no puede expresar: un recurso anidado bajo otro
(`client.classification_media.get_project_media(project_id=7)`), una operación de escritura que
simula la interfaz web clásica (`client.locations.import_locations(...)`) o una respuesta no paginada
(`client.classification_package.get_project_package(...)`). Se explican uno a uno en **Guías de
componentes**; empieza por ahí cuando sepas *qué* recurso necesitas. Esta página trata de la mecánica
que todos comparten.

!!! warning "`collection_id` no siempre significa lo mismo"
    Algunos de esos métodos específicos aceptan un `collection_id` (o un filtro `collection=`) que
    **no** es la pk de la colección de almacenamiento, sino la de una tabla intermedia de enlace
    (`ClassificationProjectCollection` o `ResearchProjectCollection`), porque a eso apunta realmente
    la clave foránea `Classification.collection` del servidor. El nombre del parámetro es el mismo en
    ambos casos, así que es fácil pasar la pk equivocada sin ningún error hasta que los resultados
    llegan vacíos. Consulta [Proyectos de clasificación](guide/classification_projects.md#recursos-clasificados-dentro-de-un-vinculo-proyecto-coleccion)
    y [Proyectos de investigación](guide/research_projects.md#colecciones-vinculadas-a-un-proyecto) para
    saber qué métodos esperan qué pk y cómo obtener una a partir de la otra.

---

## Resultados de clasificación — un ejemplo completo

Obtener resultados paginados de un proyecto de clasificación:

```python
page = client.classification_results.get_project_results(
    project_id=7,
    page=1,
    page_size=50,
    approved=True,
)
for row in page.results:
    print(row.observationID, row.scientificName)
```

Exportar todos los resultados de un proyecto directamente a CSV:

```python
client.classification_results.export_project_results(
    project_id=7,
    file="observations.csv",
)
```

Iterar de forma perezosa:

```python
for row in client.classification_results.where_project_results(project_id=7):
    print(row)
```

Consulta la [guía de Clasificaciones](guide/classifications.md) para ver el panorama completo,
incluido `import_classifications()`.

---

## Pasar objetos donde va una clave primaria

Todos los parámetros `*_pk` (y el `pk` de `find()`) aceptan la clave primaria como `int` —o un texto numérico— y
también el objeto del SDK al que corresponde, tal como lo devuelven los métodos:

```python
proyecto = client.classification_projects.find(2)
client.classification_results.get_project_results(proyecto)        # igual que get_project_results(2)
enlace = client.classification_projects.get_all_project_collections(proyecto).results[0]
client.classification_projects.get_all_collection_resources(enlace)  # el enlace, un ClassificationProjectCollection
client.resources.get_all_by_location(client.locations.find(27))
```

Las firmas dicen qué objetos acepta cada uno (`project_id: int | ClassificationProject`). Un objeto de otro tipo
—un `ClassificationProject` donde va un proyecto de investigación— es un `TypeError` antes de ninguna petición.

## Endpoint genérico

Para cualquier endpoint que no cubra un componente, usa `client.where()` directamente:

```python
for item in client.where("api/deployments/", query={"research_project": 7}):
    print(item)
```

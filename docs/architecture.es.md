# Arquitectura

Cómo está construido el SDK, en cinco diagramas. Trapper tiene dos API: **v1** (Django REST Framework) y **v2**, escrita con Django Ninja (`/api/v2/`). Véase [Versiones de Trapper](guide/versions.md).

## Componentes

Tu script solo habla con `TrapperClient`. Cada uno de sus 19 componentes cubre un área de la API, y todos envían sus peticiones por la capa HTTP que el cliente hereda de `APIClientBase`.

```mermaid
flowchart TB
    script["Tu script o aplicación"]
    subgraph sdk["wildintel-trapper-sdk"]
        direction TB
        facade["TrapperClient<br/>fachada"]
        subgraph comps["19 componentes de dominio"]
            direction LR
            subgraph geo["Geomap"]
                c1["locations<br/>locations_geojson<br/>deployments<br/>maps"]
            end
            subgraph sto["Almacenamiento"]
                c2["resources<br/>collections"]
            end
            subgraph res["Investigación"]
                c3["research_projects"]
            end
            subgraph mc["Clasificación de medios"]
                c4["classification_projects<br/>classificators<br/>classification_results<br/>classification_results_agg<br/>classification_media<br/>classification_package<br/>classifications_map<br/>ai_classifications<br/>user_classifications<br/>sequences"]
            end
            subgraph tax["Taxonomía"]
                c5["species"]
            end
            subgraph acc["Cuentas"]
                c6["users"]
            end
        end
        base["APIClientBase<br/>HTTP, autenticación, paginación, errores, detección de versión"]
        up["HTTPUploader / TusUploader"]
    end
    v1[("Trapper v1<br/>Django REST Framework")]
    v2[("Trapper v2<br/>Django Ninja, /api/v2/")]

    script --> facade
    facade -- "client.&lt;componente&gt;" --> comps
    facade -- "get_uploader()" --> up
    facade -. "hereda" .-> base
    comps --> base
    base -- "API REST" --> v1
    base -- "API REST" --> v2
    up -- "uploader/" --> v1
    up -- "uploader/tus/" --> v2
```

## Secuencias

### Iteración perezosa con `where()`

No se pide nada hasta que se recorre la consulta. Cada página se convierte entera al llegar; `filter_fn` se ejecuta en el cliente, elemento a elemento, así que no reduce lo que se descarga. Con `unique_by`, las filas repetidas se descartan antes del filtro.

```mermaid
sequenceDiagram
    actor U as Usuario
    participant C as Componente
    participant Q as APIQuery
    participant B as APIClientBase
    participant T as Trapper

    U->>C: where(query, filter_fn=f)
    C-->>U: APIQuery (aún sin peticiones)
    loop hasta que no queden elementos
        U->>Q: next()
        opt no quedan filas de la última página
            Q->>B: get(endpoint, page, page_size)
            B->>T: GET ?page=N&page_size=M
            T-->>B: filas JSON
            B-->>Q: {pagination, results}
            Q->>Q: convertir cada fila con Pydantic
        end
        Q->>Q: filter_fn(item)
        alt el filtro lo acepta (o no hay filtro)
            Q-->>U: yield item
        else el filtro lo rechaza
            Q->>Q: pasar al siguiente
        end
    end
    Q-->>U: StopIteration
```

### Subida de un paquete

`get_uploader()` elige según la versión del servidor. Los dos guardan un fichero junto al que se envía, para poder continuar una subida interrumpida. Subir no crea la colección: llama después a `client.collections.trigger_collection()`.

```mermaid
sequenceDiagram
    actor U as Usuario
    participant F as TrapperClient
    participant Up as Subidor
    participant T as Trapper

    U->>F: get_uploader()
    alt server_version == "v1"
        F-->>U: HTTPUploader (necesita el extra upload)
        U->>Up: upload(file, remote_path)
        Up->>T: POST uploader/auth/login
        Up->>Up: calcular el hash y leer el estado guardado
        opt ningún trozo enviado antes
            Up->>T: POST uploader/upload/init
        end
        loop cada trozo que falte
            Up->>T: POST uploader/upload/chunk/{index}
        end
        Up->>T: POST uploader/upload/complete
    else server_version == "v2"
        F-->>U: TusUploader
        U->>Up: upload(file, remote_path)
        Up->>Up: leer la URL guardada
        opt hay una URL guardada
            Up->>T: HEAD uploader/tus/{id}
            T-->>Up: Upload-Offset
        end
        opt sin URL, o el servidor ya no la tiene
            Up->>T: POST uploader/tus/
            T-->>Up: 201 Location
        end
        loop cada trozo desde la posición
            Up->>T: PATCH uploader/tus/{id}
            T-->>Up: 204
        end
    end
    Up-->>U: subida completa
```

## Dominio

Las entidades principales y cómo se relacionan, tal como las modela Trapper. Un proyecto de investigación se enlaza con colecciones, y un proyecto de clasificación clasifica esos enlaces. Una `Classification` es el resultado final de un recurso en un proyecto de clasificación; las personas y los modelos hacen sus propias clasificaciones de él. Las secuencias pertenecen a una colección de un proyecto de clasificación.

```mermaid
erDiagram
    RESEARCH_PROJECT ||--o{ LOCATION : "posee"
    RESEARCH_PROJECT ||--o{ DEPLOYMENT : "posee"
    LOCATION ||--o{ DEPLOYMENT : "acoge"
    DEPLOYMENT |o--o{ RESOURCE : "registra"
    COLLECTION }o--o{ RESOURCE : "agrupa"
    RESEARCH_PROJECT }o--o{ COLLECTION : "enlaza"
    RESEARCH_PROJECT ||--o{ CLASSIFICATION_PROJECT : "tiene"
    CLASSIFICATOR |o--o{ CLASSIFICATION_PROJECT : "define"
    CLASSIFICATOR }o--o{ SPECIES : "admite"
    CLASSIFICATION_PROJECT }o--o{ COLLECTION : "clasifica"
    CLASSIFICATION_PROJECT ||--o{ CLASSIFICATION : "contiene"
    RESOURCE ||--o{ CLASSIFICATION : "resultado final"
    CLASSIFICATION ||--o{ USER_CLASSIFICATION : "de personas"
    CLASSIFICATION ||--o{ AI_CLASSIFICATION : "de modelos"
    SEQUENCE |o--o{ CLASSIFICATION : "ordena"
    USER ||--o{ USER_CLASSIFICATION : "hace"
    USER }o--o{ RESEARCH_PROJECT : "tiene un rol en"
    USER }o--o{ CLASSIFICATION_PROJECT : "tiene un rol en"
    SPECIES |o--o{ CLASSIFICATION : "observada en"
    SPECIES |o--o{ USER_CLASSIFICATION : "observada en"
```

## Capa de compatibilidad

v1 y v2 responden con claves y formas distintas. Los modelos leen ambas, así que tu código usa los mismos nombres en los dos servidores.

```mermaid
flowchart TB
    v1["v1<br/>pk, date_created, roles[]<br/>relaciones por nombre"]
    v2["v2 (Ninja)<br/>id, created_at, role<br/>relaciones por pk, nombre aparte"]
    get["APIClientBase.get()<br/>mismo envoltorio de paginación y resultados"]
    pk{"¿v2?"}
    withpk["with_pk()<br/>copia id en pk"]
    subgraph model["Modelo Pydantic"]
        direction TB
        ren["renamed_keys (ninja_names)<br/>created_at → date_created ..."]
        val["validadores previos a los campos<br/>_one_role: role → roles[]<br/>_read_trapper_attrs: desenvuelve observaciones<br/>_once_each: quita recursos repetidos"]
        fields["validación de campos<br/>NullListsAreEmpty: null → []<br/>read_datetime: str → datetime"]
        extra["TrapperSchema: extra='allow'<br/>las claves desconocidas se conservan"]
        ren --> val --> fields --> extra
    end
    out["Un único modelo estable"]

    v1 --> get
    v2 --> get
    get --> pk
    pk -- "sí" --> withpk --> ren
    pk -- "no" --> ren
    extra --> out
```

## Clases de los modelos

La herencia de los modelos principales. `extra="allow"` y la regla de las listas vacías vienen de las dos clases base.

```mermaid
classDiagram
    direction LR
    BaseModel <|-- NullListsAreEmpty
    NullListsAreEmpty <|-- TrapperSchema
    TrapperSchema <|-- ResearchProject
    TrapperSchema <|-- Collection
    TrapperSchema <|-- Location
    TrapperSchema <|-- Deployment
    TrapperSchema <|-- Resource
    TrapperSchema <|-- Classification
    TrapperSchema <|-- ClassificationProject
    NullListsAreEmpty <|-- UserClassification
    NullListsAreEmpty <|-- AIClassification
    NullListsAreEmpty <|-- Classificator
    NullListsAreEmpty <|-- Sequence
    NullListsAreEmpty <|-- User
    BaseModel <|-- Species
    BaseModel <|-- ResourceUser

    class NullListsAreEmpty {
        _null_list(value) null → []
    }
    class TrapperSchema {
        model_config extra="allow"
    }
    class ResearchProject {
        +int pk
        +str|None name
        +list~ResearchProjectRole~ project_roles
        +datetime|str|None date_created
        ninja_names
        _date_as_datetime()
    }
    class Deployment {
        +int pk
        +str|None deployment_id
        +datetime|str|None start_date
        +int|str|None research_project
        ninja_names
        _dates_as_datetimes()
    }
    class Resource {
        +int pk
        +int|str|None deployment
        +list~Any~ species
        +datetime|str|None date_recorded
        ninja_names
        _date_as_datetime()
    }
    class Classification {
        +int pk
        +Resource resource
        +int collection
        +list~DynamicAttr~ dynamic_attrs
        ninja_names
    }
    class UserClassification {
        +int pk
        +ResourceUser resource
        +list~UserObservationAttr~ dynamic_attrs
        ninja_names
    }
    class Sequence {
        +int pk
        +list~int~ resources
        _once_each()
    }
    class ResourceUser {
        +int pk
        +int deployment
        ninja_names
    }
```

**Para auditorías:** tres modelos tienen `ninja_names` y no heredan de ninguna de las dos clases base: `ClassificationResource`, `ResourceAI` y `ResourceUser`. No tienen `extra="allow"` ni `null` → `[]`. Otros tres (`AIClassification`, `Classificator`, `UserClassification`) tienen `ninja_names` y solo heredan de `NullListsAreEmpty`.

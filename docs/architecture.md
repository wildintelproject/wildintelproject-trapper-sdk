# Architecture

How the SDK is built, in diagrams. Trapper has two APIs: **v1** (Django REST Framework) and **v2**, written with Django Ninja (`/api/v2/`). See [Trapper versions](guide/versions.md).

## Components

Your script only talks to `TrapperClient`. Each of its 22 components covers one area of the API, and all of them send their requests through the HTTP layer the client inherits from `APIClientBase`.

Some components or operations exist in one version only: see [what differs](guide/versions.md#what-differs).

```mermaid
flowchart TB
    script["Your script or application"]
    subgraph sdk["wildintel-trapper-sdk"]
        direction TB
        facade["TrapperClient<br/>facade"]
        subgraph comps["22 domain components"]
            direction LR
            subgraph geo["Geomap"]
                c1["locations<br/>locations_geojson<br/>deployments<br/>maps"]
            end
            subgraph sto["Storage"]
                c2["resources<br/>collections"]
            end
            subgraph res["Research"]
                c3["research_projects"]
            end
            subgraph mc["Media classification"]
                c4["classification_projects<br/>classificators<br/>classification_results<br/>classification_results_agg<br/>classification_media<br/>classification_package<br/>classifications_map<br/>ai_classifications<br/>user_classifications<br/>sequences"]
            end
            subgraph tax["Taxonomy"]
                c5["species"]
            end
            subgraph acc["Accounts"]
                c6["users"]
            end
            subgraph ai["AI and tasks, v2 only"]
                c7["ai_runs<br/>ai_providers<br/>tasks"]
            end
        end
        base["APIClientBase<br/>HTTP, authentication, paging, errors, version detection"]
        up["HTTPUploader / TusUploader"]
        web["Web session<br/>login, CSRF, cookies"]
    end
    v1[("Trapper v1<br/>Django REST Framework")]
    v2[("Trapper v2<br/>Django Ninja, /api/v2/")]

    script --> facade
    facade -- "client.&lt;component&gt;" --> comps
    facade -- "get_uploader()" --> up
    facade -. "inherits" .-> base
    comps --> base
    comps --> web
    web -- "downloads, forms, imports" --> v1
    web -- "downloads, forms, imports" --> v2
    base -- "REST API" --> v1
    base -- "REST API" --> v2
    up -- "uploader/" --> v1
    up -- "uploader/tus/" --> v2
```

## Sequences

### Lazy iteration with `where()`

Nothing is requested until the query is iterated. Each page is parsed as a whole when it arrives; `filter_fn` runs on the client, one item at a time, so it does not reduce what is downloaded. With `unique_by`, repeated rows are dropped before the filter.

```mermaid
sequenceDiagram
    actor U as User
    participant C as Component
    participant Q as APIQuery
    participant B as APIClientBase
    participant T as Trapper

    U->>C: where(query, filter_fn=f)
    C-->>U: APIQuery (no request yet)
    loop until there are no more items
        U->>Q: next()
        opt no rows left from the last page
            Q->>B: get(endpoint, page, page_size)
            B->>T: GET ?page=N&page_size=M
            T-->>B: JSON rows
            B-->>Q: {pagination, results}
            Q->>Q: parse every row with Pydantic
        end
        Q->>Q: filter_fn(item)
        alt the filter accepts it (or there is none)
            Q-->>U: yield item
        else the filter rejects it
            Q->>Q: take the next item
        end
    end
    Q-->>U: StopIteration
```

### Downloads and web forms

Some operations have no REST route and use the web pages of Trapper. Downloading a file is one: v2 accepts the access token there, while v1 needs `user_name` and `user_password`. On v1 the imports of locations and deployments, and creating a classification project or changing its collections, also use web forms and need them. On v2 the imports go through the API with the token.

```mermaid
sequenceDiagram
    actor U as User
    participant C as TrapperClient
    participant T as Trapper (web)

    U->>C: client.resources.download(pk, "dir/")
    alt server_version == "v1"
        C->>T: GET /account/login/
        T-->>C: HTML + csrftoken
        C->>T: POST /account/login/ (user_name, user_password, CSRF)
        T-->>C: 302 + cookie sessionid
        C->>T: GET /storage/resource/media/{pk}/file/
    else server_version == "v2"
        C->>T: GET /storage/resource/media/{pk}/file/ (access token)
    end
    T-->>C: bytes, written to .part and then renamed
```

### Uploading a package

`get_uploader()` chooses by the version of the server. Both uploaders keep a file next to the one being sent, so that an interrupted upload can go on. Uploading does not create the collection: call `client.collections.trigger_collection()` afterwards.

```mermaid
sequenceDiagram
    actor U as User
    participant F as TrapperClient
    participant Up as Uploader
    participant T as Trapper

    U->>F: get_uploader()
    alt server_version == "v1"
        F-->>U: HTTPUploader (needs the upload extra)
        U->>Up: upload(file, remote_path)
        Up->>T: POST uploader/auth/login
        Up->>Up: hash the file, load the saved state
        opt no chunk sent before
            Up->>T: POST uploader/upload/init
        end
        loop each missing chunk
            Up->>T: POST uploader/upload/chunk/{index}
        end
        Up->>T: POST uploader/upload/complete
    else server_version == "v2"
        F-->>U: TusUploader
        U->>Up: upload(file, remote_path)
        Up->>Up: load the saved upload URL
        opt there is a saved URL
            Up->>T: HEAD uploader/tus/{id}
            T-->>Up: Upload-Offset
        end
        opt no URL, or the server no longer has it
            Up->>T: POST uploader/tus/
            T-->>Up: 201 Location
        end
        loop each chunk from the offset
            Up->>T: PATCH uploader/tus/{id}
            T-->>Up: 204 (or 409, and HEAD again)
        end
    end
    Up-->>U: upload complete
```

## Domain

The main entities and how they relate, as Trapper models them. A research project is linked to storage collections, and a classification project classifies those links. A `Classification` is the final result of one resource in one classification project; people and models make their own classifications of it. Sequences belong to a collection of a classification project. On v2, each execution of AI models is recorded as a run, and an AI classification points to its run and its provider.

```mermaid
erDiagram
    USER ||--o{ RESEARCH_PROJECT : "owns"
    RESEARCH_PROJECT ||--o{ LOCATION : "owns"
    RESEARCH_PROJECT |o--o{ DEPLOYMENT : "owns"
    LOCATION ||--o{ DEPLOYMENT : "hosts"
    DEPLOYMENT |o--o{ RESOURCE : "records"
    COLLECTION }o--o{ RESOURCE : "groups"
    RESEARCH_PROJECT }o--o{ COLLECTION : "links"
    RESEARCH_PROJECT ||--o{ CLASSIFICATION_PROJECT : "has"
    CLASSIFICATOR |o--o{ CLASSIFICATION_PROJECT : "defines"
    CLASSIFICATOR }o--o{ SPECIES : "allows"
    CLASSIFICATION_PROJECT }o--o{ COLLECTION : "classifies"
    CLASSIFICATION_PROJECT ||--o{ CLASSIFICATION : "contains"
    RESOURCE ||--o{ CLASSIFICATION : "final result"
    CLASSIFICATION ||--o{ USER_CLASSIFICATION : "by people"
    CLASSIFICATION ||--o{ AI_CLASSIFICATION : "by models"
    CLASSIFICATION_PROJECT ||--o{ AI_RUN : "runs"
    AI_RUN |o--o{ AI_CLASSIFICATION : "produces"
    AI_PROVIDER |o--o{ AI_CLASSIFICATION : "predicts"
    SEQUENCE |o--o{ CLASSIFICATION : "orders"
    USER ||--o{ USER_CLASSIFICATION : "makes"
    USER }o--o{ RESEARCH_PROJECT : "has a role in"
    USER }o--o{ CLASSIFICATION_PROJECT : "has a role in"
    SPECIES }o--o{ CLASSIFICATION : "observed in"
    SPECIES }o--o{ USER_CLASSIFICATION : "observed in"
```

## Compatibility layer

v1 and v2 answer with different keys and shapes. The models read both, so your code uses the same names on either server.

```mermaid
flowchart TB
    v1["v1<br/>pk, date_created, roles[]<br/>relations by name"]
    v2["v2 (Ninja)<br/>id, created_at, role<br/>relations by pk, name apart"]
    get["APIClientBase.get()<br/>same pagination and results envelope"]
    pk{"v2?"}
    withpk["with_pk()<br/>copies id into pk"]
    subgraph model["Pydantic model"]
        direction TB
        ren["renamed_keys (ninja_names)<br/>created_at → date_created ..."]
        val["validators of some models only<br/>_one_role: role → roles[]<br/>_read_trapper_attrs: unwraps observations<br/>_once_each: drops repeated resources"]
        fields["field validation<br/>NullListsAreEmpty: null → []<br/>read_datetime: str → datetime"]
        extra["TrapperSchema: extra='allow'<br/>unknown keys are kept"]
        ren --> val --> fields --> extra
    end
    out["One stable model"]

    v1 --> get
    v2 --> get
    get --> pk
    pk -- "yes" --> withpk --> ren
    pk -- "no" --> ren
    extra --> out
```

## Model classes

The inheritance of the main models. `extra="allow"` and the empty-list rule come from the two base classes.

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
    BaseModel <|-- EmbeddedResource
    EmbeddedResource <|-- ClassificationResource
    EmbeddedResource <|-- ResourceAI
    EmbeddedResource <|-- ResourceUser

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
        +int|None deployment
        ninja_names
    }
```

**For audits:** three models, `ClassificationResource`, `ResourceAI` and `ResourceUser`, inherit `EmbeddedResource`, which has `ninja_names` but is neither of the two base classes: they get no `extra="allow"` and no `null` → `[]`. Three more (`AIClassification`, `Classificator`, `UserClassification`) have `ninja_names` and inherit only `NullListsAreEmpty`.

## Which method to use

A query from `where()` is an iterator: once read, ask for a new one.

```mermaid
flowchart TD
    Start["What do you need to do?"] --> Q1{"A single item by pk?"}
    Q1 -- Yes --> Find["component.find(pk)<br/>(an int or the model)"]
    Q1 -- No --> Q2{"Export to CSV?"}

    Q2 -- Yes --> Export["component.export(file=...)"]
    Q2 -- No --> Q3{"One particular page?"}

    Q3 -- Yes --> Get["component.get(page=1, page_size=50)<br/>PaginatedResult"]
    Q3 -- No --> Q4{"Many rows?"}

    Q4 -- "Yes (recommended)" --> Where["component.where(...)<br/>(lazy, read it once)"]
    Q4 -- "No, all in memory" --> GetAll["component.get_all()<br/>(merges every page)"]

    Start --> Q5{"Files or packages?"}
    Q5 -- Download --> DL["resources.download(pk, path)<br/>resources.download_many(...)"]
    Q5 -- Upload a package --> Up["client.get_uploader().upload(...)<br/>(v1 HTTP or v2 tus, chosen for you)"]
```

## Errors and warnings

What to catch in `try`/`except`, and the warnings to expect.

```mermaid
classDiagram
    class Exception
    class UserWarning

    Exception <|-- APIError
    APIError <|-- UploaderError
    UploaderError <|-- TusUploaderError
    UploaderError <|-- HTTPUploaderError

    APIError : +int status
    APIError : +str code
    APIError : +str title
    APIError : +str detail
    APIError : +list errors
    APIError : +errors_for(field)

    APIError <|-- TaskFailedError : a task of Trapper failed
    APIError <|-- CaptureMethodError : imported, capture method not set
    APIError <|-- BadRequestError : 400
    APIError <|-- UnauthorizedError : 401, or redirected to login
    APIError <|-- ForbiddenError : 403
    APIError <|-- NotFoundError : 404
    APIError <|-- ConflictError : 409
    APIError <|-- UnprocessableEntityError : 422
    APIError <|-- TooManyRequestsError : 429
    APIError <|-- ServerError : 500, 502, 503, 504
    APIError <|-- TransientDownloadError : 502, 503, 504 in downloads (retried)
    APIError <|-- MultipleResultsError : sole() found several
    APIError <|-- UnsupportedVersionError : not in this Trapper version

    UserWarning <|-- AnnotationValueWarning : annotation saved, value flagged
    UserWarning <|-- UnknownFilterWarning : filter the server ignores
    UserWarning <|-- UnstableOrderWarning : paging without a stable order
    UserWarning <|-- SkippedAnnotationsWarning : resources left out of a bulk call
```

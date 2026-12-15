# Background tasks

!!! info "Trapper compatibility"
    **v2 (new API)** ✔ · v1 has no task routes. See [Trapper versions](versions.md).

Some operations of the new API do not run in the request: Trapper queues a **task** and answers at once with its
`task_id` (`202`, and `Location: /api/v2/tasks/{task_id}/`). They are the classification import, the processing of a
collection and the building of a data package. `client.tasks` reads them, and waits for them.

```python
result = client.classification_results.import_classifications(project_id=7, file="table.csv")
task = client.tasks.wait(result)            # polls until it ends
print(task.status, task.result["message"])
```

## `wait()`

`client.tasks.wait(task)` takes the id, a `Task`, or what started it (the answer of an import, of a package built with
`wait=False`, or a collection's `httpx.Response`), polls every `interval` seconds (1) for up to `timeout` seconds (300),
and returns the `Task` when it has ended.

| It ended as | Result |
|---|---|
| `SUCCESS` | The `Task` is returned. `task.result` has a `message` and the task's own keys (a data package has `package` and `download_url`). |
| `FAILURE`, `REVOKED`, `EXPIRED` | `err.TaskFailedError`, with the `task` and its `error` (`"<type>: <message>"`). With `raise_on_failure=False` the `Task` is returned and `task.status` says. |
| not over after `timeout` | `TimeoutError`; with `raise_on_timeout=False` the last state is returned. |

A task that reports how far it is has the state `PROGRESS` while it runs, with the counts so far in `task.result`.

`EXPIRED` is a task whose outcome is no longer kept: the outcome of a task is kept for a limited time.

## Listing and reading

```python
for task in client.tasks.where(status="FAILURE", name="data_package"):      # newest first; `name` filters by task
    print(task.created_at, task.name, task.error)

client.tasks.find("343c806d-2cc1-4022-89b2-8180cdd6545b")
```

Only the account's own tasks are listed; a superuser reads another user's with `user=<pk>`. `task.name` is
`collection_processing`, `classification_import` or `data_package` (the name of the function for any other), and
`None` while the task is `PENDING`. A task has `ended` and `succeeded` properties, and the states are in
`trapper_client.schemas.TaskStatus`.

!!! note "What does not take a task"
    The import of locations and deployments, and the upload of a package, are not tasks of this resource: wait for those
    with `wait_for_import()` and the uploader.

## AI providers

The models whose results the account may record are in `client.ai_providers` (`GET /api/v2/ai-providers/`): the
`ai_provider` that `ai_classifications.annotate()` and `evaluate_ai()` take.

```python
for provider in client.ai_providers.where(is_active=True, provider_type="detection"):
    print(provider.pk, provider.name, provider.version, provider.kind)    # "trapper" or "external"
```

A superuser reads every provider, anyone else the ones an administrator granted them; one the account may not use is a
`404`.

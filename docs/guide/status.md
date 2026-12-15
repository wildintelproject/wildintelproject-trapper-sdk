# Checking the server

!!! info "Trapper compatibility"
    **v1** ✔ · **v2** ✔ (the report says what each one offers). See [Trapper versions](versions.md).

`client.status()` asks the server what it is and what it offers, and answers with a report. It does **not raise** for a
server that is down, that refuses the credentials or that lacks a route: each is a value in the report. Call it once at
the start of a long script, or when a bug report needs to say "what server was it?".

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

## What it reports

| Field | Meaning |
|---|---|
| `reachable` | The server answered at all. |
| `version`, `flavor` | `"v1"` or `"v2"`, and the API the SDK uses (`"legacy"` or `"ninja"`); `None` if they could not be told. |
| `release` | The release the server reports (`"2.0.0a4"`, `"v1.7.4-2-g7540e9ed"`), when it does. |
| `authenticated` | `True` if the credentials work, `False` if the server refuses them, `None` if that could not be told. |
| `user` | The user name of the account, when the server says it (v2). |
| `features` | The state of each feature, by name. |
| `notes` | What the check found that is not a feature (a version that is not supported, a probe that failed). |
| `ok` | `reachable` and not refused: a quick "can I go on?". |

Each feature is a `FeatureStatus` with a `state`, the HTTP `status` of the probe and a `detail`:

| State | Means |
|---|---|
| `available` | The route answers: the feature exists on this server and the account may use it. |
| `forbidden` | The route is there but refuses the account (`401` or `403`). |
| `unavailable` | The server has no such route (`404`), or the feature does not exist in this version of Trapper (`tasks`, `ai_runs` and `ai_providers` are v2 only). |
| `unknown` | A server error, an unreachable server, or a feature that is not probed on this version (`uploads` on v1). |

The features are the lists (`locations`, `deployments`, `resources`, `collections`, `research_projects`,
`classification_projects`, `classificators`, `species`, `user_classifications`, `ai_classifications`, `ai_runs`,
`ai_providers`, `tasks`) and two more: `uploads` (the token may upload packages) and `citizen_science`.

## Using it

```python
status = client.status()

if not status.ok:
    raise SystemExit(f"cannot go on: {status}")

if not status.available("tasks", "ai_runs"):
    print("this server cannot follow background tasks or AI runs")

only_what_i_use = client.status(["locations", "tasks"])   # fewer requests
log.info("server: %s", status.to_dict())                   # plain data, for a log or a JSON file
```

`available(*names)` is `True` when every name is `available`; a name that was not checked counts as not available.

!!! note "Cost"
    The check asks for one row of each list: about twenty light requests, one after the other. Ask only for the
    features you need with `client.status([...])` if that is too many. It reads nothing but the first row of each list,
    and writes nothing.

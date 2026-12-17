# Instructions for Copilot code review

This repository is `wildintel-trapper-sdk`: a typed Python client (`src/trapper_client/`) for the API of Trapper, a
camera-trap data platform. Python 3.10+, `httpx`, `pydantic` v2 and `tenacity`.

## Know this before you comment

- **Two server versions live together.** Trapper v1 is the legacy DRF API and v2 is the new Django Ninja API
  (`/api/v2/`). A method may exist on one only: it must say so and refuse early (`require_new_api`). `is_ninja(client)`
  tells them apart.
- **Pydantic models drop what they do not declare.** A field Trapper sends that a model lacks disappears without an
  error. Check a missing field against a real answer, not only against the model.
- **There are no automatic CI checks on purpose.** The GitHub Actions run by hand. The checks are
  `uv run pytest tests --ignore=tests/e2e` and `mkdocs build --strict`. The end-to-end tests (`tests/e2e`) need a local
  Trapper server and are skipped without it.
- **Docs are bilingual.** Each guide in `docs/guide/` has an English file and a Spanish one (`.es.md`) that must say
  the same.

## What matters most in a review

1. **Credentials.** The token is sent only to a URL with the scheme, host and port of `base_url` (`_target()`,
   `is_own_server()`). Tokens, signed URLs and passwords must not reach a log or an exception message
   (`_redact.py`).
2. **Retries.** A request that may have reached the server (a read timeout, a cut connection) is not retried when it
   changes data, such as the imports. Downloads and reads can be retried.
3. **Files.** A download or an export is written to a `.<random>.part` file beside the destination and moved into place when whole, and a failure
   leaves nothing behind.
4. **Both API versions.** A change in a shared path is tested for v1 and v2.
5. **A test that fails without the change.** Unit tests use `httpx.MockTransport` and need no network.

## Please do not

- Do not ask for a style change that the existing code does not follow: the repo has no linter configured.
- Do not report a problem you cannot show: give the input that makes it fail. A comment is a hypothesis that the
  author will reproduce.
- Do not suggest a new dependency for something the standard library or `httpx` already does.

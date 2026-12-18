# The account of the user

!!! info "Trapper compatibility"
    **v2 (new API)** ✔ · v1 has no such routes: every method raises `UnsupportedVersionError` before it asks for them (a client built with `trapper_version="v1"` sends nothing; one that detects the version reads it from the server first). See
    [Trapper versions](versions.md).

`client.account` is the account that the client logs in with: its profile, its consents and its default citizen-science
project. The public profile of *any* user is `client.users.find(pk)` ([Users](users.md)); this is the account's own data.

```python
profile = client.account.get()
print(profile.username, profile.institution, profile.consented)
```

## Reading the profile

`get()` returns a `UserProfile`: `id`, `username`, `first_name`, `last_name`, `phone_number`, `avatar` (a URL, or `""`),
`about_me`, `institution`, `email`, the consents (`gdpr`, `gdpr_accepted_at`, `tos`, `tos_accepted_at`),
`default_cs_project` (a slug, or `None`) and `is_cs_only`. `profile.consented` is `True` when both consents were given.
`get(validate=False)` returns the dict (with a `pk` next to `id`, as the rest of the SDK does).

## Changing it

`update()` changes the fields you give and leaves the rest, and returns the whole profile:

```python
client.account.update(institution="University of Doñana", about_me="Camera trapping since 2019")
client.account.update(phone_number="")                    # "" clears a field that can be empty
client.account.update(avatar="me.png")                    # a new avatar (see below)
client.account.update(avatar=None)                        # removes it
```

| Field | Rule |
|---|---|
| `username` | not blank, at most 30 characters, not used by another account |
| `first_name`, `last_name` | not blank |
| `phone_number` | 7 to 24 characters: digits, spaces and `+-()`; `""` clears it |
| `institution` | at most 255 characters |
| `about_me` | free text |
| `avatar` | the path of an image, at least 250×250 pixels and at most 1 MB; `None` removes it |

The e-mail address, the dates of the consents, `default_cs_project` and `is_cs_only` cannot be changed here. A value that
Trapper refuses is an `err.BadRequestError`, and `errors_for("phone_number")` says what is wrong with that field.
`update()` with nothing to change, or with an `avatar` that is not a file, is a `ValueError` before any request, also on a client that detects the version.

## Accepting the terms

The citizen-science routes answer `403` until the account has accepted the GDPR notice and the terms of service.
Read the documents, then accept:

```python
print(client.account.terms().version)            # the terms of service, as HTML in .content
print(client.account.gdpr_notice("es").content)  # in a language; empty if there is no document in it
if not client.account.get().consented:
    client.account.accept_terms()                # both; accept_terms(tos=False) accepts only the GDPR notice
```

A consent can be given but not withdrawn through the API, and what Trapper keeps is that it was accepted and when, not
which text was shown: `version` of the document you read is yours to keep if you need it. `terms()` and `gdpr_notice()` return a `Consent`
(`content`, `version`, `updated_at`).

## The default citizen-science project

```python
client.account.set_default_cs_project("mamiferos-donana-sm")   # a slug, or anything with a .slug
client.account.set_default_cs_project(None)                    # clears it
```

It returns the slug that is set now. The project must be a citizen-science project with a classificator that the account
can see (a public one, or one in which it holds a role); any other slug, one that does not exist included, is an
`err.BadRequestError` with `errors_for("default_cs_project")`.

!!! note "Not here"
    Deleting the account (`DELETE accounts/profile/`, which anonymises it for good) and sending the activation e-mail again
    are left to the web.

# La cuenta del usuario

!!! info "Compatibilidad con Trapper"
    **v2 (API nueva)** ✔ · v1 no tiene esas rutas: todos los métodos lanzan `UnsupportedVersionError` antes de pedirlas (un cliente creado con
    `trapper_version="v1"` no envía nada; uno que detecta la versión se la pregunta antes al servidor). Ver [Versiones de Trapper](versions.md).

`client.account` es la cuenta con la que entra el cliente: su perfil, sus consentimientos y su proyecto de ciencia ciudadana
por defecto. El perfil público de *cualquier* usuario es `client.users.find(pk)` ([Users](users.md)); esto son los datos de
la propia cuenta.

```python
profile = client.account.get()
print(profile.username, profile.institution, profile.consented)
```

## Leer el perfil

`get()` devuelve un `UserProfile`: `id`, `username`, `first_name`, `last_name`, `phone_number`, `avatar` (una URL, o `""`),
`about_me`, `institution`, `email`, los consentimientos (`gdpr`, `gdpr_accepted_at`, `tos`, `tos_accepted_at`),
`default_cs_project` (un slug, o `None`) e `is_cs_only`. `profile.consented` es `True` cuando se dieron los dos
consentimientos. `get(validate=False)` devuelve el dict (con un `pk` junto a `id`, como hace el resto del SDK).

## Cambiarlo

`update()` cambia los campos que das, deja el resto y devuelve el perfil entero:

```python
client.account.update(institution="Universidad de Doñana", about_me="Fototrampeo desde 2019")
client.account.update(phone_number="")                    # "" vacía un campo que puede estar vacío
client.account.update(avatar="me.png")                    # un avatar nuevo (ver abajo)
client.account.update(avatar=None)                        # lo quita
```

| Campo | Regla |
|---|---|
| `username` | no vacío, hasta 30 caracteres, no usado por otra cuenta |
| `first_name`, `last_name` | no vacíos |
| `phone_number` | de 7 a 24 caracteres: dígitos, espacios y `+-()`; `""` lo vacía |
| `institution` | hasta 255 caracteres |
| `about_me` | texto libre |
| `avatar` | la ruta de una imagen, de al menos 250×250 píxeles y como mucho 1 MB; `None` la quita |

El correo, las fechas de los consentimientos, `default_cs_project` e `is_cs_only` no se cambian aquí. Un valor que Trapper
rechaza es un `err.BadRequestError`, y `errors_for("phone_number")` dice qué le pasa a ese campo. `update()` sin nada que
cambiar, o con un `avatar` que no es un fichero, es un `ValueError` antes de cualquier petición, también en un cliente que detecta la versión.

## Aceptar los términos

Las rutas de ciencia ciudadana responden `403` hasta que la cuenta acepta el aviso GDPR y los términos de servicio. Lee los
documentos y acepta:

```python
print(client.account.terms().version)            # los términos de servicio, en HTML en .content
print(client.account.gdpr_notice("es").content)  # en un idioma; vacío si no hay documento en él
if not client.account.get().consented:
    client.account.accept_terms()                # los dos; accept_terms(tos=False) acepta solo el aviso GDPR
```

Un consentimiento se puede dar pero no retirar con la API, y lo que guarda Trapper es que se aceptó y cuándo, no qué texto
se mostró: la `version` del documento que leíste es cosa tuya si la necesitas. `terms()` y `gdpr_notice()` devuelven un `Consent`
(`content`, `version`, `updated_at`).

## El proyecto de ciencia ciudadana por defecto

```python
client.account.set_default_cs_project("mamiferos-donana-sm")   # un slug, o algo con .slug
client.account.set_default_cs_project(None)                    # lo quita
```

Devuelve el slug que queda puesto. El proyecto debe ser de ciencia ciudadana y tener un clasificador que la cuenta pueda
ver (uno público, o uno en el que tenga un rol); cualquier otro slug, también uno que no existe, es un
`err.BadRequestError` con `errors_for("default_cs_project")`.

!!! note "Aquí no"
    Borrar la cuenta (`DELETE accounts/profile/`, que la anonimiza para siempre) y reenviar el correo de activación se dejan
    a la web.

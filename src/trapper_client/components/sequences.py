# SPDX-FileCopyrightText: 2026 WildINTEL Project <https://wildintel.eu/>
# SPDX-License-Identifier: GPL-3.0-or-later
# Project: https://github.com/wildintelproject/wildintelproject-trapper-sdk
"""Component for the sequences of Trapper (events: resources recorded close in time)."""

from __future__ import annotations

from typing import Any, Dict, Iterable, List

from trapper_client.components.base import TrapperComponent, is_ninja, versioned
from trapper_client import err
from trapper_client._pk import as_pk
from trapper_client.schemas import Classification, CSSequence, Sequence

_SEQUENCE_FILTERS = frozenset({"sequence_id", "sequence_uuid", "interval", "collection", "deployment", "pk"})


class SequencesComponent(TrapperComponent[Sequence]):
    """The sequences of Trapper (``client.sequences``).

    A sequence is a group of resources recorded within ``interval`` seconds of each other in a collection of a
    classification project: the events of Camtrap DP (``eventID``).

    - ``GET /media_classification/api/sequences`` (and ``/{pk}``): **not paginated** (one answer with every row;
      ``page``/``page_size`` do nothing) and **not limited to what the user can see**: every sequence of the server.
      Read-only: Trapper builds them in the classification UI.

    A row has ``sequence_id`` (its number inside the collection), ``sequence_uuid`` (the ``eventID``),
    ``resources`` (the resource PKs; Trapper v2 repeats a resource once per classification of it, the SDK keeps one)
    and ``created_at``.

    **Filters** (Trapper ignores any other without an error; the SDK emits an ``UnknownFilterWarning``):

    | Parameter | Type | Description |
    |---|---|---|
    | sequence_id | int | Number of the sequence inside its collection |
    | sequence_uuid | str | UUID (the ``eventID``) |
    | interval | int | Grouping interval in seconds |
    | collection | PK | PK of the **link** between the classification project and the collection |
    | deployment | list of PKs | Deployments of its resources (sent comma-separated: Trapper reads only one repeated value) |
    | pk | PK | The sequence |

    ``search`` answers ``500`` (Trapper searches a ``name`` that sequences do not have): the SDK warns.
    """

    endpoint = versioned("media_classification/api/sequences", ninja="api/v2/sequences/")
    schema = Sequence
    supports_find_many = True
    known_filters = {"v1": _SEQUENCE_FILTERS}
    broken_filters = {"search": "answers 500 (it searches a field 'name' that sequences do not have)"}
    ninja_broken_filters = {
        "search": "answers 500 (it searches a field 'name' that sequences do not have)",
        "deployment": "answers 500 on the new API (400 for several comma-separated PKs)",
    }

    def _normalize_query(self, query: Dict[str, Any]) -> Dict[str, Any]:
        """``deployment`` as Trapper reads it: comma-separated PKs."""
        return self._normalize_lists(query, comma=("deployment",))

    def of_cs_project(
        self,
        cs_project_slug: str,
        sequences: Iterable[int | Sequence],
        classifications: Iterable[int] | None = None,
        **filters: Any,
    ) -> List[CSSequence]:
        """The classifications that make up each sequence of a citizen-science project (**Trapper v2 only**).

        ``GET /api/v2/cs/projects/{slug}/sequences/``. For each sequence asked for that belongs to the project,
        Trapper lists the ids of its classifications that the account can see, as in the ``id`` of the project's
        citizen-science media listing. The answer is not paginated and comes ordered by ``sequence_id``. A sequence
        of another project is left out, without an error.

        Args:
            cs_project_slug: The **slug** of the classification project (it must be a citizen-science one).
            sequences: The sequences: their primary keys, or :class:`~trapper_client.schemas.Sequence` objects.
                Without any, Trapper answers an empty list.
            classifications: Keep only these classifications (ids of the media listing) in each sequence.
            **filters: The filters of the citizen-science media listing (``species``, ``observation_type``,
                ``deployment``...) narrow the classifications. A wrong value is a ``400``; Trapper ignores a name it
                does not know.

        Returns:
            A :class:`~trapper_client.schemas.CSSequence` per sequence.

        Raises:
            UnsupportedVersionError: On Trapper v1, which has no such route in the SDK.
            ValueError: ``cs_project_slug`` is empty.
            NotFoundError: The project does not exist or is not a citizen-science project you can see.
            ForbiddenError: The account has not accepted the GDPR terms and the terms of service.

        Example::

            rows = client.sequences.of_cs_project("lynx-watch", [12, 15], species=[8650])
            print({row.id: row.classifications for row in rows})
        """
        if not is_ninja(self.client):
            raise err.UnsupportedVersionError("of_cs_project() needs the new API of Trapper (v2): v1 has no route for it")
        if not isinstance(cs_project_slug, str) or not cs_project_slug.strip():
            raise ValueError("cs_project_slug must be the slug of a citizen-science project")
        if isinstance(sequences, (str, bytes)) or not isinstance(sequences, Iterable):
            raise TypeError(f"of_cs_project() takes a list of sequences, not {type(sequences).__name__}")
        pks = [as_pk(s, Sequence, "sequences") for s in sequences]
        if None in pks:
            raise TypeError("of_cs_project(): None is not a sequence")
        if not pks:
            return []
        query = {**filters, "id": ",".join(str(pk) for pk in pks)}
        if classifications is not None:
            if isinstance(classifications, (str, bytes)) or not isinstance(classifications, Iterable):
                raise TypeError(f"classifications takes a list of ids, not {type(classifications).__name__}")
            ids = [as_pk(c, Classification, "classifications") for c in classifications]
            if None in ids:
                raise TypeError("of_cs_project(): None is not a classification")
            query["classifications"] = ",".join(str(i) for i in ids)
        response = self.client.make_request(f"api/v2/cs/projects/{cs_project_slug.strip()}/sequences/", "GET", query=query)
        return [CSSequence.model_validate(row) for row in response.json()]

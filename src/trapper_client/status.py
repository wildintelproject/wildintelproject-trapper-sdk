# SPDX-FileCopyrightText: 2026 WildINTEL Project <https://wildintel.eu/>
# SPDX-License-Identifier: GPL-3.0-or-later
# Project: https://github.com/wildintelproject/wildintelproject-trapper-sdk
"""A report of what a Trapper server is and offers: :meth:`TrapperClient.status() <trapper_client.TrapperClient.status>`.

The report never raises for a server that is down, refuses the credentials or lacks a route: each of those is a value
in it. It uses light requests (one row of each list), so it costs about twenty of them.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, List, Mapping

import httpx

from trapper_client import err
from trapper_client.api_client_base import (
    NINJA_PROBE_ENDPOINT,
    NINJA_UPLOAD_AUTH_ENDPOINT,
    NINJA_VERSION_ENDPOINT,
    VERSION_ENDPOINT,
)

#: The route answers: the feature exists on this server and this account may use it.
AVAILABLE = "available"
#: The route exists but refuses this account (``401`` / ``403``).
FORBIDDEN = "forbidden"
#: The server has no such route (``404``), or the feature does not exist in this version of Trapper.
UNAVAILABLE = "unavailable"
#: Not known: a server error, an answer that says nothing, an unreachable server, a route that is not probed.
UNKNOWN = "unknown"

#: The components whose list is asked for one row, and the name each has in the report.
LIST_FEATURES = (
    "locations", "deployments", "resources", "collections", "research_projects", "classification_projects",
    "classificators", "species", "user_classifications", "ai_classifications", "ai_runs", "ai_providers", "tasks",
)

#: The features that are not a component: their route in each version (``None``: not probed there).
SPECIAL_FEATURES: Dict[str, Dict[str, str | None]] = {
    "uploads": {"v1": None, "v2": NINJA_UPLOAD_AUTH_ENDPOINT},
    "citizen_science": {"v1": VERSION_ENDPOINT, "v2": NINJA_VERSION_ENDPOINT},
}


@dataclass(frozen=True)
class FeatureStatus:
    """One feature: its ``state`` (:data:`AVAILABLE`, :data:`FORBIDDEN`, :data:`UNAVAILABLE` or :data:`UNKNOWN`), the
    HTTP ``status`` of the probe when there was one, and a ``detail`` that says why."""

    state: str
    status: int | None = None
    detail: str = ""

    def __bool__(self) -> bool:
        return self.state == AVAILABLE


@dataclass(frozen=True)
class ServerStatus:
    """What a Trapper server is and offers.

    Attributes:
        base_url: The server asked.
        reachable: Whether the server answered at all.
        version: ``"v1"`` or ``"v2"``; ``None`` if it could not be told.
        flavor: ``"legacy"`` or ``"ninja"`` (the API the SDK uses); ``None`` if it could not be told.
        release: The release the server reports (``"2.0.0a"``), when it does.
        authenticated: ``True`` if the credentials work, ``False`` if the server refuses them, ``None`` if that could not
            be told.
        user: The user name of the account, when the server says it.
        features: The state of each feature, by name (see :data:`LIST_FEATURES` and :data:`SPECIAL_FEATURES`).
        notes: Things the check found that are not a feature (a version that is not supported, a probe that failed).
    """

    base_url: str
    reachable: bool
    version: str | None = None
    flavor: str | None = None
    release: str | None = None
    authenticated: bool | None = None
    user: str | None = None
    features: Dict[str, FeatureStatus] = field(default_factory=dict)
    notes: List[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        """The server answers and does not refuse the credentials."""
        return self.reachable and self.authenticated is not False

    def available(self, *names: str) -> bool:
        """Whether every feature named is available (a name that was not checked counts as not available)."""
        return all(name in self.features and self.features[name].state == AVAILABLE for name in names)

    def to_dict(self) -> Dict[str, Any]:
        """The report as plain data (for a log or a JSON file)."""
        return {
            "base_url": self.base_url, "reachable": self.reachable, "version": self.version, "flavor": self.flavor,
            "release": self.release, "authenticated": self.authenticated, "user": self.user,
            "features": {n: {"state": f.state, "status": f.status, "detail": f.detail} for n, f in self.features.items()},
            "notes": list(self.notes),
        }

    def __str__(self) -> str:
        lines = [f"{self.base_url}: " + ("reachable" if self.reachable else "NOT reachable")]
        lines.append(f"  version {self.version or '?'} ({self.flavor or '?'}), release {self.release or '?'}")
        who = {True: "yes", False: "NO", None: "?"}[self.authenticated]
        lines.append(f"  authenticated: {who}" + (f" as {self.user}" if self.user else ""))
        for name, feature in self.features.items():
            lines.append(f"  {name:<24}{feature.state}" + (f"  ({feature.detail})" if feature.detail else ""))
        lines.extend(f"  note: {note}" for note in self.notes)
        return "\n".join(lines)


def _state_of(status: int) -> str:
    if 200 <= status < 300 or status in (400, 422):  # a 400 or 422 to a bare probe: the route is there, a parameter is not
        return AVAILABLE
    if status in (401, 403):
        return FORBIDDEN
    if status in (404, 405, 410):
        return UNAVAILABLE
    return UNKNOWN


def _probe(client: Any, endpoint: str, query: Mapping[str, Any] | None = None) -> httpx.Response | Exception:
    """``GET endpoint``: the response, or the error that kept it from coming (never raised)."""
    try:
        return client._send_request(endpoint, "GET", dict(query) if query else None, None)
    except (httpx.HTTPError, err.APIError, OSError) as exc:
        return exc


def _feature(client: Any, endpoint: str, query: Mapping[str, Any] | None = None) -> FeatureStatus:
    response = _probe(client, endpoint, query)
    if isinstance(response, Exception):
        return FeatureStatus(UNKNOWN, None, f"{type(response).__name__}: {response}")
    return FeatureStatus(_state_of(response.status_code), response.status_code,
                         "" if _state_of(response.status_code) == AVAILABLE else f"HTTP {response.status_code}")


def check_server(client: Any, features: Iterable[str] | None = None) -> ServerStatus:
    """Build the :class:`ServerStatus` of the server ``client`` talks to; see :meth:`TrapperClient.status`."""
    notes: List[str] = []
    wanted = list(features) if features is not None else [*LIST_FEATURES, *SPECIAL_FEATURES]
    unknown_names = [n for n in wanted if n not in LIST_FEATURES and n not in SPECIAL_FEATURES]
    if unknown_names:
        raise ValueError(f"no such feature: {', '.join(unknown_names)}; they are {', '.join([*LIST_FEATURES, *SPECIAL_FEATURES])}")

    base_url = client.base_url
    version = flavor = release = None
    try:
        version = client.server_version
        flavor = client.api_flavor
    except (httpx.HTTPError, err.APIError, OSError) as exc:  # includes UnsupportedVersionError
        notes.append(f"the version could not be told: {exc}")
    try:
        release = client.server_release
    except (httpx.HTTPError, err.APIError, OSError):
        release = None

    if version is None:  # nothing about the server is known: say whether it answers at all
        response = _probe(client, VERSION_ENDPOINT)
        reachable = not isinstance(response, Exception)
        if not reachable:
            notes.append(f"the server did not answer: {type(response).__name__}: {response}")
        return ServerStatus(base_url, reachable, None, None, release, None, None,
                            {name: FeatureStatus(UNKNOWN, None, "the version of the server is not known") for name in wanted},
                            notes)

    reachable = True
    skipped: set[str] = set()  # features for which no request was made
    results: Dict[str, FeatureStatus] = {}
    user = None
    authenticated: bool | None = None
    for name in wanted:
        if name in SPECIAL_FEATURES:
            route = SPECIAL_FEATURES[name].get(version)
            if route is None:
                results[name] = FeatureStatus(UNKNOWN, None, f"not probed on Trapper {version}")
                skipped.add(name)
                continue
            response = _probe(client, route)
            if isinstance(response, Exception):
                results[name] = FeatureStatus(UNKNOWN, None, f"{type(response).__name__}: {response}")
                continue
            results[name] = FeatureStatus(_state_of(response.status_code), response.status_code,
                                          "" if _state_of(response.status_code) == AVAILABLE else f"HTTP {response.status_code}")
            if name == "uploads" and response.status_code == 200:
                try:
                    user = response.json().get("username")
                except (ValueError, AttributeError):
                    user = None
            continue
        component = getattr(client, name, None)
        if component is None:
            results[name] = FeatureStatus(UNKNOWN, None, "the client has no such component")
            skipped.add(name)
            continue
        if version not in component.supported_versions:
            results[name] = FeatureStatus(UNAVAILABLE, None, f"only in Trapper {' / '.join(component.supported_versions)}")
            skipped.add(name)
            continue
        if flavor is None:  # the API could not be told (an unsupported server): do not guess a route
            results[name] = FeatureStatus(UNKNOWN, None, "the API of the server is not known")
            skipped.add(name)
            continue
        results[name] = _feature(client, component.endpoint, {"page_size": 1})

    if flavor == "ninja":
        response = _probe(client, NINJA_PROBE_ENDPOINT)
        if not isinstance(response, Exception):
            authenticated = {200: True, 401: False}.get(response.status_code)
    else:  # v1 has no probe: a private list that answers says the credentials work
        for name in ("locations", "research_projects", "deployments"):
            feature = results.get(name)
            if feature is not None and feature.status is not None:
                authenticated = True if feature.state == AVAILABLE else False if feature.state == FORBIDDEN else None
                break
    asked = [f for name, f in results.items() if name not in skipped]
    if asked and all(f.status is None for f in asked):  # something was asked and nothing answered
        reachable = False
        notes.append("no request was answered: the server may be down")
    return ServerStatus(base_url, reachable, version, flavor, release, authenticated, user, results, notes)

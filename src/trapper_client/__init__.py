# SPDX-FileCopyrightText: 2026 WildINTEL Project <https://wildintel.eu/>
# SPDX-License-Identifier: GPL-3.0-or-later
# Project: https://github.com/wildintelproject/wildintelproject-trapper-sdk
"""trapper_client — Python client for the Trapper API."""

from trapper_client.api_client_base import APIClientBase
from trapper_client.api_query import APIQuery
from trapper_client.trapper_client import TrapperClient
from trapper_client.status import FeatureStatus, ServerStatus
from trapper_client.import_preview import ImportPreview, RowPlan
from trapper_client.annotation_export import AnnotationExport
from trapper_client.dataset_export import DatasetExport
from trapper_client import err
from trapper_client.uploader import UploaderProtocol
from trapper_client.enums import (
    AnimalTypes,
    BaitUse,
    ClassificationProjectRoleType,
    ClassificatorTemplate,
    CollectionStatus,
    ResearchProjectRoleType,
    ResearchProjectStatus,
    SamplingDesign,
    SensorMethod,
)

# Re-export every component and schema declared by the sub-packages' own
# __all__, instead of hand-duplicating a third list here. Components and
# schemas are added often enough that a manually curated copy always went
# stale (this file used to only export the first ~7 components ever added).
from trapper_client.components import *  # noqa: F401,F403
from trapper_client.components import __all__ as _components_all
from trapper_client.schemas import *  # noqa: F401,F403
from trapper_client.schemas import __all__ as _schemas_all
from trapper_client._deprecated import deprecated_getattr

__all__ = [
    "APIClientBase",
    "APIQuery",
    "TrapperClient",
    "ServerStatus",
    "FeatureStatus",
    "ImportPreview",
    "AnnotationExport",
    "DatasetExport",
    "RowPlan",
    "err",
    "UploaderProtocol",
    "AnimalTypes",
    "BaitUse",
    "ClassificationProjectRoleType",
    "ClassificatorTemplate",
    "CollectionStatus",
    "ResearchProjectRoleType",
    "ResearchProjectStatus",
    "SamplingDesign",
    "SensorMethod",
    *sorted(set(_components_all) | set(_schemas_all)),
]


__getattr__ = deprecated_getattr(__name__)

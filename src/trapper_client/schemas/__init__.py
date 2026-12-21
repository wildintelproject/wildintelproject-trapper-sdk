# SPDX-FileCopyrightText: 2026 WildINTEL Project <https://wildintel.eu/>
# SPDX-License-Identifier: GPL-3.0-or-later
# Project: https://github.com/wildintelproject/wildintelproject-trapper-sdk
"""Pydantic schemas used by Trapper components.

These models keep a permissive ``extra='allow'`` config so they can parse
API payloads even when fields vary across Trapper deployments.
"""
from .base import Pagination, PaginatedResult, TrapperSchema, TTrapperSchema
from .locations import (
    Location,
    LocationExport,
    LocationGeoJsonGeometry,
    LocationGeoJsonProperties,
    LocationGeoJsonFeature,
    LocationGeoJsonFeatureCollection,
)
from .deployments import Deployment, DeploymentExport
from .resources import Resource
from .collections import Collection
from .research_projects import (
    ResearchProject,
    ResearchProjectCollection,
    ResearchProjectRole,
)
from .classifications import (
    BBox,
    ClassificationAgg,
    ClassificationImportData,
    ClassificationImportResponse,
    ClassificationProject,
    ClassificationProjectCollection,
    ClassificationProjectCreate,
    ClassificationProjectMember,
    Classification,
    ClassificationRecordExport,
    ClassificationResource,
    ClassificationResourceClassificationData,
    ClassifiedResource,
    ClassificationResultRecordCamtrapDP,
    ClassificationResultRecordTrapper,
    DynamicAttr,
    DynamicAttrValue,
    Media,
    ResultsDataPackageData,
    ResultsDataPackageResponse,
    DataPackage,
    TrapperClassificationProjectRole,
)
from .ai_classifications import (
    AIClassification,
    AIClassificationRecordExport,
    AIClassificationRecordExportCamTrap,
    AIClassificationRecordExportTrapper,
    AIObservationAttr,
    ResourceAI,
)
from .user_classifications import (
    ResourceUser,
    UserClassification,
    UserObservationAttr,
)
from .classifications_map import (
    ResourceClassificationMap,
    ClassificationMap,
)
from .classificators import Classificator
from .species import Species
from .maps import Map
from .sequences import CSSequence, Sequence
from .users import User
from .ai_providers import AIProvider
from .tasks import Task, TaskStatus
from .account import Consent, UserProfile
from .provenance import (
    AIRun,
    AIRunStatus,
    AIRunStage,
    ClassificationPredictions,
    ClassificationRef,
    ObservationPredictions,
    Prediction,
    PredictionCandidate,
)
from .annotations import (
    AnnotationWarning,
    BulkAnnotationResult,
    BulkDeleteResult,
    GroupAnnotationsSetResult,
    Observation,
    SkippedAnnotation,
)
from trapper_client._deprecated import deprecated_getattr

__all__ = [
    "AIProvider",
    "Task",
    "UserProfile",
    "Consent",
    "TaskStatus",
    # provenance
    "AIRun",
    "AIRunStatus",
    "AIRunStage",
    "AnnotationWarning",
    "ClassificationPredictions",
    "ClassificationRef",
    "ObservationPredictions",
    "Prediction",
    "PredictionCandidate",
    # annotations
    "BulkAnnotationResult",
    "BulkDeleteResult",
    "GroupAnnotationsSetResult",
    "Observation",
    "SkippedAnnotation",
    # base
    "Pagination",
    "PaginatedResult",
    "TrapperSchema",
    "TTrapperSchema",
    # locations
    "Location",
    "LocationExport",
    "LocationGeoJsonGeometry",
    "LocationGeoJsonProperties",
    "LocationGeoJsonFeature",
    "LocationGeoJsonFeatureCollection",
    # deployments
    "Deployment",
    "DeploymentExport",
    # resources
    "Resource",
    # collections
    "Collection",
    # research projects
    "ResearchProject",
    "ResearchProjectCollection",
    "ResearchProjectRole",
    # classifications
    "BBox",
    "ClassificationAgg",
    "ClassificationImportData",
    "ClassificationImportResponse",
    "ClassificationProject",
    "ClassificationProjectCollection",
    "ClassificationProjectCreate",
    "ClassificationProjectMember",
    "Classification",
    "ClassificationRecordExport",
    "ClassificationResource",
    "ClassificationResourceClassificationData",
    "ClassifiedResource",
    "ClassificationResultRecordCamtrapDP",
    "ClassificationResultRecordTrapper",
    "DynamicAttr",
    "DynamicAttrValue",
    "Media",
    "ResultsDataPackageData",
    "ResultsDataPackageResponse",
    "DataPackage",
    "TrapperClassificationProjectRole",
    # ai classifications
    "AIClassification",
    "AIClassificationRecordExport",
    "AIClassificationRecordExportCamTrap",
    "AIClassificationRecordExportTrapper",
    "AIObservationAttr",
    "ResourceAI",
    # user classifications
    "UserClassification",
    "UserObservationAttr",
    "ResourceUser",
    # classifications map
    "ClassificationMap",
    "ResourceClassificationMap",
    # classificators
    "Classificator",
    # species
    "Species",
    # maps
    "Map",
    # sequences
    "Sequence",
    "CSSequence",
    # users
    "User",
]


__getattr__ = deprecated_getattr(__name__)

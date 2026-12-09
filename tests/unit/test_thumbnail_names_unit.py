"""Thumbnails and previews have one extension (#229)."""
from unittest.mock import MagicMock

import pytest

from trapper_client.components.resources import ResourcesComponent


@pytest.mark.parametrize("name, kind, expected", [
    ("IMG_001.jpg", "thumbnail", "IMG_001-thumbnail.jpg"),
    ("IMG_001.JPG", "preview", "IMG_001-preview.jpg"),
    ("video.mp4", "thumbnail", "video-thumbnail.jpg"),
    ("don01_2024.a", "thumbnail", "don01_2024.a-thumbnail.jpg"),
    ("IMG_001", "thumbnail", "IMG_001-thumbnail.jpg"),
    ("IMG_001.jpg", "original", "IMG_001.jpg"),
])
def test_names(name, kind, expected):
    resource = MagicMock(pk=7, mime="image/jpeg")
    resource.name = name
    assert ResourcesComponent._file_name(resource, kind, set()) == expected

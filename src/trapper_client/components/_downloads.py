# SPDX-FileCopyrightText: 2026 WildINTEL Project <https://wildintel.eu/>
# SPDX-License-Identifier: GPL-3.0-or-later
# Project: https://github.com/wildintelproject/wildintelproject-trapper-sdk
"""What the components that download files share: the report of a run and the names of the files."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

__all__ = ["DownloadReport", "safe_filename"]


@dataclass
class DownloadReport:
    """What a :meth:`~trapper_client.components.resources.ResourcesComponent.download_many` run did, file by file.

    Attributes:
        downloaded: Paths written in this run.
        skipped: Paths that were already there (``skip_existing``).
        failed: ``{resource pk: message}`` for the files that could not be downloaded.
        directory: Where the files went.
    """

    directory: Path
    downloaded: list[Path] = field(default_factory=list)
    skipped: list[Path] = field(default_factory=list)
    failed: dict[int, str] = field(default_factory=dict)

    @property
    def total(self) -> int:
        """How many resources were looked at."""
        return len(self.downloaded) + len(self.skipped) + len(self.failed)

    @property
    def ok(self) -> bool:
        """``True`` when no file failed."""
        return not self.failed

    def __str__(self) -> str:
        """Summarize the download in a sentence.

        Returns:
            How many files were downloaded, were already there and failed, and where.
        """
        return (f"{len(self.downloaded)} downloaded, {len(self.skipped)} already there, "
                f"{len(self.failed)} failed, in {self.directory}")


_UNSAFE = re.compile(r'[\\/:*?"<>|\x00-\x1f]+')


def safe_filename(name: str, fallback: str = "resource") -> str:
    """A name that is safe as a file name: no path separators or characters Windows refuses, no dot-only names.

    Returns:
        ``name`` cleaned, or ``fallback`` if nothing is left of it.
    """
    cleaned = _UNSAFE.sub("_", str(name or "")).strip(" .")
    return cleaned or fallback

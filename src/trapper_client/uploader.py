# SPDX-FileCopyrightText: 2026 WildINTEL Project <https://wildintel.eu/>
# SPDX-License-Identifier: GPL-3.0-or-later
# Project: https://github.com/wildintelproject/wildintelproject-trapper-sdk
"""What the two package uploaders have in common."""
from __future__ import annotations

from pathlib import Path
from typing import Protocol, runtime_checkable


@runtime_checkable
class UploaderProtocol(Protocol):
    """What :meth:`~trapper_client.trapper_client.TrapperClient.get_uploader` gives, on v1 and on v2.

    Both raise a subclass of :class:`~trapper_client.err.UploaderError`.
    """

    def upload(self, file_path: Path, remote_path: str) -> None:
        """Upload ``file_path`` to ``remote_path``, resuming if possible."""

    async def upload_file(self, file_path: Path, remote_path: str) -> None:
        """The same, for code that already runs an event loop."""

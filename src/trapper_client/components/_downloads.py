# SPDX-FileCopyrightText: 2026 WildINTEL Project <https://wildintel.eu/>
# SPDX-License-Identifier: GPL-3.0-or-later
# Project: https://github.com/wildintelproject/wildintelproject-trapper-sdk
"""What the components that download files share: the report of a run, the manifest and the names of the files."""
from __future__ import annotations

import json
import logging
import os
import re
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Iterator, TextIO

from trapper_client._redact import redact_text

__all__ = ["DEFAULT_MANIFEST", "DownloadManifest", "DownloadReport", "safe_filename"]

logger = logging.getLogger(__name__)

#: The manifest of a folder when ``manifest=True``.
DEFAULT_MANIFEST = ".trapper-download.jsonl"


@dataclass
class DownloadReport:
    """What a batch download did, file by file: the result of every download of the SDK that writes several files
    (``resources``, ``deployments``, ``collections`` and ``classification_media``).

    Iterating it goes over the paths written in this run (``for path in report``) and ``len(report)`` counts them.
    It is **always true** in an ``if``, even when nothing was written: ask ``report.ok`` whether something failed. It has
    no index (``report[0]``): use ``report.downloaded``.

    Attributes:
        downloaded: Paths written in this run.
        skipped: Paths that were already there (``skip_existing``).
        failed: The files that could not be downloaded, once their retries ran out, as ``{id: message}``. The id is the pk
            of the resource for ``resources``, ``deployments`` and ``collections``, and the id of the media row for
            ``classification_media``.
        directory: Where the files went.
        manifest: The manifest of the run (``manifest=``), or ``None``.
        archive: The ZIP made with ``compress=True`` (``classification_media``), or ``None``.
    """

    directory: Path
    downloaded: list[Path] = field(default_factory=list)
    skipped: list[Path] = field(default_factory=list)
    failed: dict[int, str] = field(default_factory=dict)
    manifest: Path | None = None
    archive: Path | None = None

    def __iter__(self) -> Iterator[Path]:
        """Go over the paths written in this run (``downloaded``)."""
        return iter(self.downloaded)

    def __len__(self) -> int:
        """How many files were written in this run (``len(report.downloaded)``)."""
        return len(self.downloaded)

    def __bool__(self) -> bool:
        """Always ``True``, so that ``if report:`` does not mean "something was written": use :attr:`ok`."""
        return True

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


class DownloadManifest:
    """The record of a batch download, file by file: ``pending``, ``done`` (with the size it was written with) or ``failed``.

    It is a JSON Lines file: a first line with the version and the server, then one line per change, appended as the
    run goes (so an interrupted run leaves it up to date, and a torn last line is ignored), and rewritten whole, one
    line per file, when the run ends. The reader folds the lines in order, so the last one of a file wins.

    A file counts as done only if the manifest says so for that resource and that place (its path from the folder of the
    manifest), and its size on disk is the one that was written: a file that was cut, or changed afterwards, is
    downloaded again. A manifest of another server is
    discarded. There is one writer, the thread that runs the download.

    Args:
        path: The file of the manifest.
        server: The ``base_url`` of the server: a manifest of another one is not used.
    """

    #: The format of the file. 2: the id of an entry has the path (``kind:pk@path``); 1, in a branch that was never released, had not.
    VERSION = 2

    def __init__(self, path: str | Path, server: str) -> None:
        self.path = Path(path)
        if self.path.is_dir():
            raise ValueError(f"manifest must be a file, not the folder {self.path}")
        self.server = server.rstrip("/")
        self.entries: Dict[str, Dict[str, Any]] = {}
        self._by_path: Dict[str, set[str]] = {}  # path -> the ids of the entries that have it (so a lookup is not a scan)
        self.discarded = False
        self.refused = False  # a download was refused because it would be written over this file: it is not rewritten
        self._out: TextIO | None = None
        self._dirty = False
        self._load()

    def _load(self) -> None:
        if not self.path.is_file():
            return
        header: Dict[str, Any] | None = None
        entries: Dict[str, Dict[str, Any]] = {}
        try:
            with open(self.path, encoding="utf-8") as lines:
                for line in lines:
                    try:
                        row = json.loads(line)
                    except ValueError:  # a line that was being written when the run was cut
                        continue
                    if not isinstance(row, dict):
                        continue
                    if "manifest" in row:
                        header = row
                    elif isinstance(row.get("id"), str) and row.get("state") in ("pending", "done", "failed"):
                        entries[row["id"]] = row
        except UnicodeDecodeError:
            pass  # not text: it is not a manifest
        if header is None and self.path.stat().st_size:
            # a file that is there and is not a manifest of this SDK is not replaced: it is somebody's
            raise ValueError(f"{self.path} is not a download manifest: use another path for it")
        if header is None or header.get("manifest") != self.VERSION or header.get("server") != self.server:
            logger.warning("%s is a manifest of another server or version: it is not used", self.path)
            self.discarded = True
            return
        self.entries = entries
        for key, entry in entries.items():
            self._index(key, None, entry.get("path"))

    def relative(self, target: Path) -> str:
        """The path of ``target`` from the folder of the manifest, with ``/``: the same wherever the two are moved to.

        If there is no relative path (on Windows, the two are on different drives), it is the absolute one.
        """
        target = os.path.abspath(target)
        try:
            return Path(os.path.relpath(target, os.path.abspath(self.path.parent))).as_posix()
        except ValueError:
            return Path(target).as_posix()

    def key(self, kind: str, pk: Any, target: Path) -> str:
        """The id of a file in the manifest: the resource, the kind (an original and a preview are two files) and where
        it goes, so a manifest used for two folders keeps one entry for each, and never mistakes one for the other."""
        return f"{kind}:{pk}@{self.relative(target)}"

    def verified(self, key: str, target: Path) -> bool | None:
        """Whether the file of ``key`` is there and whole.

        Returns:
            ``None`` if the manifest does not know it, ``True`` if it is ``done`` and the file has the size that was
            written, ``False`` otherwise (not done, missing or another size).
        """
        entry = self.entries.get(key)
        if entry is None:
            return None
        if entry["state"] != "done":
            return False
        try:
            return target.is_file() and target.stat().st_size == entry.get("size")
        except OSError:
            return False

    def claimed_by_other(self, key: str, target: Path) -> bool:
        """Whether another resource has an entry for the path of ``target``, in whatever state.

        A file there may hold its bytes (a download that failed does not remove the file it was going to replace, and
        one that was written over goes back to ``pending``), so it is not this resource's to adopt by its name.
        """
        return any(other != key for other in self._by_path.get(self.relative(target), ()))

    def collides(self, target: Path) -> bool:
        """Whether the manifest is the file ``target`` is, or is inside it.

        Inside it, the manifest would make ``target`` a folder, and the file could not be written there. The paths are
        compared once the links are followed. The staging file of a download has a random name of its own, so the
        manifest cannot be it.
        """
        mine, there = Path(os.path.realpath(self.path)), Path(os.path.realpath(target))
        return mine == there or there in mine.parents or self._same_file(there)   # a hard link is another name for it

    def _same_file(self, other: Path) -> bool:
        try:
            return os.path.samefile(self.path, other)
        except OSError:  # one of them is not there
            return False

    def start(self, key: str, target: Path) -> None:
        """Note that the file is about to be downloaded: if the run is cut now, it is ``pending``.

        What another resource had completed in the same path is not whole any more once this one is written over it,
        so it goes back to ``pending``.
        """
        path = self.relative(target)
        for other in list(self._by_path.get(path, ())):
            if other != key and self.entries[other]["state"] == "done":
                self._set(other, {"state": "pending", "path": path, "size": None, "error": None})
        self._set(key, {"state": "pending", "path": path, "size": None, "error": None})

    def done(self, key: str, target: Path) -> None:
        """Note that the file was written, with its size."""
        self._set(key, {"state": "done", "path": self.relative(target), "size": target.stat().st_size, "error": None})

    def failed(self, key: str, target: Path, error: BaseException | str) -> None:
        """Note that the file could not be downloaded."""
        self._set(key, {"state": "failed", "path": self.relative(target), "size": None,
                          "error": redact_text(str(error))})  # a redirect or a signed link can carry a token

    def counts(self) -> Dict[str, int]:
        """How many files are ``pending``, ``done`` and ``failed``."""
        out = {"pending": 0, "done": 0, "failed": 0}
        for entry in self.entries.values():
            out[entry["state"]] += 1
        return out

    def _header(self) -> Dict[str, Any]:
        return {"manifest": self.VERSION, "server": self.server}

    def _index(self, key: str, old: Any, new: Any) -> None:
        """Keep ``_by_path`` exact when an entry is added, or the path of one changes."""
        if old == new:
            if isinstance(new, str):
                self._by_path.setdefault(new, set()).add(key)
            return
        if isinstance(old, str) and old in self._by_path:
            self._by_path[old].discard(key)
            if not self._by_path[old]:
                del self._by_path[old]
        if isinstance(new, str):
            self._by_path.setdefault(new, set()).add(key)

    def _set(self, key: str, fields: Dict[str, Any]) -> None:
        self._index(key, (self.entries.get(key) or {}).get("path"), fields.get("path"))
        self.entries[key] = {"id": key, **fields}
        if self._out is None:
            fresh = self.discarded or not self.path.is_file()
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self._out = open(self.path, "w" if fresh else "a", encoding="utf-8")
            if fresh:
                self._out.write(json.dumps(self._header()) + "\n")
            elif not self._ends_with_newline():  # a line that was being written when the last run was cut
                self._out.write("\n")  # ends it, so the next entry is a line of its own and not glued to the fragment
            self.discarded = False
        self._out.write(json.dumps(self.entries[key]) + "\n")
        self._out.flush()
        self._dirty = True

    def _ends_with_newline(self) -> bool:
        with open(self.path, "rb") as f:
            f.seek(0, os.SEEK_END)
            if f.tell() == 0:
                return True
            f.seek(-1, os.SEEK_END)
            return f.read(1) == b"\n"

    def close(self) -> None:
        """End the run: rewrite the file whole, one line per file, replacing it atomically."""
        if self._out is not None:
            self._out.close()
            self._out = None
        if self.refused:  # its path was refused: it is not written whole over a file that is something else
            return
        if not self._dirty and not self.discarded:  # a discarded one is replaced even if the run wrote no entry
            return
        part = self.path.with_name(f".{uuid.uuid4().hex}.tmp")
        try:
            with open(part, "x", encoding="utf-8") as out:
                out.write(json.dumps(self._header()) + "\n")
                for entry in self.entries.values():
                    out.write(json.dumps(entry) + "\n")
            part.replace(self.path)
        except BaseException:
            part.unlink(missing_ok=True)
            raise
        self._dirty = False
        self.discarded = False

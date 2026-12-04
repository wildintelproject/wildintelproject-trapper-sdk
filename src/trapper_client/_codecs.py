# SPDX-FileCopyrightText: 2026 WildINTEL Project <https://wildintel.eu/>
# SPDX-License-Identifier: GPL-3.0-or-later
# Project: https://github.com/wildintelproject/wildintelproject-trapper-sdk
"""The payloads Trapper answers with: CSV, alone or inside ZIP, gzip or bzip2."""
from __future__ import annotations

import bz2
import csv
import gzip
import io
import logging
import re
import zipfile
from pathlib import Path

import httpx

from trapper_client import err

# the logger of the client: these lines were its own
logger = logging.getLogger("trapper_client.api_client_base")


def is_csv(response: httpx.Response) -> bool:
    """Check whether response contains CSV payload.

    Args:
        response: HTTP response object.

    Returns:
        ``True`` when response looks like CSV; otherwise ``False``.
    """
    content_type = response.headers.get("Content-Type", "").lower()
    return "text/csv" in content_type


def is_zip(response: httpx.Response) -> bool:
    """Check whether response contains ZIP payload.

    Args:
        response: HTTP response object.

    Returns:
        ``True`` when response looks like ZIP; otherwise ``False``.
    """
    content_type = response.headers.get("Content-Type", "").lower()
    return "application/zip" in content_type or response.content[:4] == b"PK\x03\x04"


def is_gzip(response: httpx.Response) -> bool:
    """Check whether response contains gzip payload.

    Args:
        response: HTTP response object.

    Returns:
        ``True`` when response looks like gzip; otherwise ``False``.
    """
    content_type = response.headers.get("Content-Type", "").lower()
    return "gzip" in content_type or response.content[:2] == b"\x1f\x8b"


def is_bzip2(response: httpx.Response) -> bool:
    """Check whether response contains bzip2 payload.

    Args:
        response: HTTP response object.

    Returns:
        ``True`` when response looks like bzip2; otherwise ``False``.
    """
    content_type = response.headers.get("Content-Type", "").lower()
    return "bzip2" in content_type or response.content[:3] == b"BZh"


def is_json(response: httpx.Response) -> bool:
    """Check whether response contains JSON payload.

    Args:
        response: HTTP response object.

    Returns:
        ``True`` when content type is JSON; otherwise ``False``.
    """
    content_type = response.headers.get("Content-Type", "").lower()
    return "application/json" in content_type


def write_csv(rows: list[dict], path: Path) -> None:
    """Write rows to CSV file.

    Args:
        rows: List of row dictionaries.
        path: Output CSV file path.

    Returns:
        ``None``.
    """
    if not rows:
        path.write_text("", encoding="utf-8")
        return

    fieldnames = list(dict.fromkeys(k for row in rows for k in row))  # as they come
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def _csv_in_zip(content: bytes) -> str:
    """The text of the first CSV file of a ZIP.

    Raises:
        err.APIError: The ZIP has no CSV file.
    """
    with zipfile.ZipFile(io.BytesIO(content)) as z:
        for name in z.namelist():
            if name.lower().endswith(".csv"):
                with z.open(name) as f:
                    logger.debug(f"Reading CSV from ZIP file: {name}")
                    return f.read().decode("utf-8-sig")
    raise err.APIError("ZIP file does not contain a CSV")


def extract_csv_text(response: httpx.Response) -> str:
    """Extract CSV text from plain, ZIP, gzip or bzip2 responses.

    Args:
        response: HTTP response object.

    Returns:
        Decoded CSV text.

    Raises:
        err.APIError: If payload is unsupported or ZIP has no CSV file.
    """
    content_type = response.headers.get("Content-Type", "").lower()
    logger.debug(f"Extracting CSV from content type: {content_type}")

    # The magic bytes go first: a compressed file may come labelled text/csv. The is_*() below read the Content-Type.
    if response.content[:2] == b"\x1f\x8b":
        logger.debug("Reading CSV from gzip content (detected by magic bytes)")
        return gzip.decompress(response.content).decode("utf-8-sig")
    if response.content[:4] == b"PK\x03\x04":
        return _csv_in_zip(response.content)
    if re.match(rb"BZh[1-9]1AY&SY", response.content):
        return bz2.decompress(response.content).decode("utf-8-sig")

    if is_csv(response):
        return response.text.removeprefix("\ufeff")

    if is_zip(response):
        return _csv_in_zip(response.content)

    if is_gzip(response):
        logger.debug("Reading CSV from gzip content")
        return gzip.decompress(response.content).decode("utf-8-sig")

    if is_bzip2(response):
        logger.debug("Reading CSV from bzip2 content")
        return bz2.decompress(response.content).decode("utf-8-sig")

    raise err.APIError(f"Unsupported CSV content type or format: {content_type}")

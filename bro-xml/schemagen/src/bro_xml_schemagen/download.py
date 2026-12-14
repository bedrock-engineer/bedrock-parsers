"""Downloads, each fetched once into a cache under its host and path."""

from __future__ import annotations

import urllib.request
from pathlib import Path

import xmlschema

from .paths import XSD_CACHE


def cached_url(url: str, cache: Path) -> Path:
    """Where the cache keeps a download of `url`: under its host and path."""
    host, _, path = url.split("://", 1)[1].partition("/")
    return cache / host / path


def fetch(url: str, cache: Path) -> bytes:
    target = cached_url(url, cache)
    if not target.exists():
        request = urllib.request.Request(url, headers={"User-Agent": "bedrock-parsers"})
        with urllib.request.urlopen(request, timeout=60) as response:
            data = response.read()
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    return target.read_bytes()


def load_xsd(url: str, cache: Path = XSD_CACHE) -> xmlschema.XMLSchema:
    """The XSD at `url` with everything it imports, downloaded into the cache once."""
    directory = cached_url(url, cache).parent / ".download"
    entry = directory / url.rsplit("/", 1)[-1]
    if not entry.exists():
        directory.mkdir(parents=True, exist_ok=True)
        xmlschema.download_schemas(url, target=directory, save_remote=True, modify=True)
    return xmlschema.XMLSchema(entry)

"""Where the tables package reads and writes, and the downloads it caches."""

from __future__ import annotations

import json
import time
import urllib.request
from pathlib import Path

TABLES = Path(__file__).resolve().parents[2]
BRO_XML = TABLES.parent
SCHEMAS = BRO_XML / "schemagen" / "output" / "schemas"
APIS = TABLES / "input" / "apis.json"
CORPUS = BRO_XML / "testdata" / "corpus"
CHOICES = TABLES / "input" / "choices"
LAYOUTS = TABLES / "output" / "layouts"
DDL = TABLES / "output" / "ddl"
PROFILES = TABLES / "output" / "profile"
VIEWS = TABLES / "views"
CACHE = BRO_XML.parent / ".cache"


def types() -> dict[str, dict]:
    return {
        name: spec
        for name, spec in json.loads(APIS.read_text(encoding="utf-8")).items()
        if name != "$comment"
    }


def object_schema(name: str) -> dict:
    return json.loads((SCHEMAS / f"{name}.schema.json").read_text(encoding="utf-8"))


def download(
    url: str,
    target: Path,
    data: bytes | None = None,
    content_type: str = "application/json",
) -> bytes:
    """`url`'s body, cached at `target`; `data` makes it a POST. Retries a few
    times, since BRO's services sometimes answer 503 under load."""
    if target.exists():
        return target.read_bytes()
    headers = {"User-Agent": "bedrock-parsers"}
    if data is not None:
        headers["Content-Type"] = content_type
    for attempt in range(4):
        request = urllib.request.Request(url, data=data, headers=headers)
        try:
            with urllib.request.urlopen(request, timeout=120) as response:
                body = response.read()
            break
        except OSError:
            if attempt == 3:
                raise
            time.sleep(2**attempt)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(body)
    return body

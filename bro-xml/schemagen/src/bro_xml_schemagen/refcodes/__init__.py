"""BRO's code lists as JSON, one file per code list the object schemas name.

    uv run python -m bro_xml_schemagen.refcodes

Every code a schema reads (`bedrock:decode: code`) fixes its codeSpace to its code
list (`urn:bro:cpt:QualityClass`). This fetches exactly those from BRO's
refcodes API, through the cache in `.cache/bro-refcodes`, and writes
`bro-xml/schemagen/output/refcodes/<domain>.json`, where <domain> is the URN without `urn:bro:` and
with `:` as `.` (`cpt.QualityClass`).

A code list of a BRO registration type comes in versions; the one taken is the newest at or
below the release the type's schema was generated from (`bedrock:source.version`), so
the code lists follow the schemas.
"""

from __future__ import annotations

import json
import urllib.parse

from ..download import fetch
from ..paths import OBJECT_SCHEMA_SUFFIX, REFCODES, SCHEMAS
from ..paths import REFCODES_CACHE as CACHE

API = "https://publiek.broservices.nl/bro/refcodes/v1"


def domain_file(uri: str) -> str:
    return uri.removeprefix("urn:bro:").replace(":", ".") + ".json"


def release(schema: dict) -> tuple[int, int]:
    major, minor, *_ = (int(p) for p in schema["bedrock:source"]["version"].split("."))
    return major, minor


def select(versions: list[dict], target: tuple[int, int] | None) -> dict | None:
    """The newest version at or below `target`, else the newest."""
    ordered = sorted(
        versions, key=lambda v: (v["majorVersion"], v["minorVersion"]), reverse=True
    )
    if target:
        for version in ordered:
            if (version["majorVersion"], version["minorVersion"]) <= target:
                return version
    return ordered[0] if ordered else None


def domains(node) -> set[str]:
    """The code list of every code in a schema: the codeSpace it fixes."""
    if isinstance(node, dict):
        code_space = node.get("properties", {}).get("codeSpace", {})
        found = {code_space["const"]} if "const" in code_space else set()
        return found.union(*(domains(v) for v in node.values()))
    if isinstance(node, list):
        return set().union(*(domains(v) for v in node))
    return set()


def referenced() -> dict[str, tuple[int, int] | None]:
    """Every code list the schemas name, with the release of the schema of its
    type; a shared code list (`urn:bro:CoordinateTransformation`) has none."""
    result: dict[str, tuple[int, int] | None] = {}
    for path in sorted(SCHEMAS.glob(f"*{OBJECT_SCHEMA_SUFFIX}")):
        name = path.name.removesuffix(OBJECT_SCHEMA_SUFFIX)
        schema = json.loads(path.read_text(encoding="utf-8"))
        for uri in domains(schema):
            own = uri.split(":")[2] == name if uri.count(":") >= 3 else False
            result[uri] = release(schema) if own else result.get(uri)
    return result


def fetch_domain(uri: str) -> dict | None:
    url = f"{API}/codes?domain={urllib.parse.quote(uri)}"
    body = fetch(url, CACHE)
    return json.loads(body) if body.strip() else None


def write() -> None:
    known = {
        d["uri"]
        for d in json.loads(fetch(f"{API}/domains", CACHE))["refDomains"]
        if d.get("uri")
    }
    # Fetch every code list before touching the directory, so a failed fetch
    # leaves the existing files as they were.
    listings: list[dict] = []
    missing: list[str] = []
    for uri, target in sorted(referenced().items()):
        if uri not in known:
            missing.append(uri)
            continue
        domain = fetch_domain(uri)
        version = domain and select(domain["refDomainVersions"], target)
        if not domain or not version:
            missing.append(uri)
            continue
        listing = {
            "uri": uri,
            "name": domain["name"],
            "version": f"{version['majorVersion']}.{version['minorVersion']}",
            "source": f"{API}/codes?domain={urllib.parse.quote(uri)}",
            "codes": [
                {
                    "code": c["code"],
                    "description": c["description"],
                    # Whether the code may be used under quality regime IMBRO and IMBRO/A.
                    "imbro": c["imbro"] == "J",
                    "imbroA": c["imbroA"] == "J",
                }
                for c in version["refCodes"]
            ],
        }
        listings.append(listing)
    REFCODES.mkdir(exist_ok=True)
    for old in REFCODES.glob("*.json"):
        old.unlink()
    for listing in listings:
        (REFCODES / domain_file(listing["uri"])).write_text(
            json.dumps(listing, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
    codes = sum(len(listing["codes"]) for listing in listings)
    print(
        f"{REFCODES}: {len(listings)} code lists, {codes} codes; not in the API: {missing}"
    )

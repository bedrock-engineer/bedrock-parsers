"""A sample of real documents per BRO type, fetched from BRO's public REST API.

The sample is reproducible: a seeded set of small areas across the Netherlands and
its sea, searched through the API's characteristics (a summary per object), from
which documents are picked for the reasons the profile needs: both quality regimes,
the deepest, those with dissipation tests, corrected and deregistered ones. The
manifest (`bro-xml/testdata/corpus/<type>.json`) lists every document with its reasons. The
documents are committed with it as one zstd-compressed tar (`<type>.tar.zst`), so
tests read the same documents offline even after BRO corrects them, and BRO's
characteristics of each (`<type>.characteristics.json`), its own summary of the
object, to reconcile the tables with.

The API always serves the current XSD release, so older releases come only from
files saved earlier, such as those in `bro-xml/testdata/<type>/`.
"""

from __future__ import annotations

import io
import json
import random
import re
import tarfile
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date

import zstandard
from lxml import etree

from .paths import CACHE, CORPUS, download, types

SEED = 20261214
# The Netherlands and its part of the North Sea, as (south, west, north, east).
EXTENT = (50.75, 3.0, 53.7, 7.25)
AREA_SIZE = 0.05
AREAS = 60
CORRECTION_PERIOD = {"beginDate": "2015-01-01", "endDate": "2026-12-01"}


@dataclass
class Characteristics:
    """An object's summary from a characteristics search."""

    bro_id: str
    fields: dict[str, str]


@dataclass
class Pick:
    bro_id: str
    reasons: list[str] = field(default_factory=list)


def areas(
    seed: int = SEED, count: int = AREAS
) -> list[tuple[float, float, float, float]]:
    rng = random.Random(seed)
    south, west, north, east = EXTENT
    result = []
    for _ in range(count):
        lat = round(rng.uniform(south, north - AREA_SIZE), 3)
        lon = round(rng.uniform(west, east - AREA_SIZE), 3)
        result.append((lat, lon, round(lat + AREA_SIZE, 3), round(lon + AREA_SIZE, 3)))
    return result


def search(
    name: str, area: tuple[float, float, float, float], **criteria
) -> list[Characteristics]:
    south, west, north, east = area
    body = {
        "area": {
            "boundingBox": {
                "lowerCorner": {"lat": south, "lon": west},
                "upperCorner": {"lat": north, "lon": east},
            }
        },
        **criteria,
    }
    data = json.dumps(body, sort_keys=True).encode()
    key = re.sub(r"[^0-9a-zA-Z.-]+", "_", json.dumps(body, sort_keys=True))
    url = f"{types()[name]['api']}/characteristics/searches"
    xml = download(url, CACHE / "bro-corpus" / name / "searches" / f"{key}.xml", data)
    return parse_characteristics(xml.decode("utf-8"))


def parse_characteristics(xml: str) -> list[Characteristics]:
    """Each object's summary as {field: text}; a field holding a nested value
    (`gml:pos`, `brocom:date`, `brocom:voidReason`) takes that value's text."""
    root = etree.fromstring(xml.encode("utf-8"))
    result = []
    for document in root.iter("{*}dispatchDocument"):
        for summary in document:
            fields = {}
            for child in summary:
                text = (child.text or "").strip()
                if not text:
                    text = next((t.strip() for t in child.itertext() if t.strip()), "")
                fields[etree.QName(child).localname] = text
            if "broId" in fields:
                result.append(Characteristics(fields["broId"], fields))
    return result


def number(value: str | None) -> float:
    try:
        return float(value) if value else float("-inf")
    except ValueError:
        return float("-inf")


def sample_cpt(seed: int = SEED) -> tuple[list[Pick], dict]:
    rng = random.Random(seed)
    pool: dict[str, Characteristics] = {}
    corrected: set[str] = set()
    searched = areas(seed)
    for area in searched:
        for c in search("cpt", area):
            pool[c.bro_id] = c
        for c in search("cpt", area, correctionPeriod=CORRECTION_PERIOD):
            pool.setdefault(c.bro_id, c)
            corrected.add(c.bro_id)
    picks: dict[str, Pick] = {}

    def pick(ids: Iterable[str], count: int, reason: str) -> None:
        ids = sorted(set(ids))
        chosen = rng.sample(ids, min(count, len(ids)))
        for bro_id in chosen:
            picks.setdefault(bro_id, Pick(bro_id)).reasons.append(reason)

    def where(test) -> list[str]:
        return [i for i, c in pool.items() if test(c.fields)]

    pick(where(lambda f: f.get("qualityRegime") == "IMBRO"), 35, "IMBRO")
    pick(where(lambda f: f.get("qualityRegime") == "IMBRO/A"), 35, "IMBRO/A")
    pick(
        where(lambda f: f.get("dissipationTestPerformed") == "ja"),
        10,
        "dissipation test",
    )
    pick(where(lambda f: "waterDepth" in f), 5, "offshore (water depth)")
    pick(corrected, 10, "corrected")
    deepest = sorted(pool, key=lambda i: -number(pool[i].fields.get("finalDepth")))
    for bro_id in deepest[:10]:
        picks.setdefault(bro_id, Pick(bro_id)).reasons.append("among the deepest")
    deregistered = deregistered_ids(
        "cpt",
        sorted(
            {c.fields.get("deliveryAccountableParty", "") for c in pool.values()} - {""}
        ),
        rng,
    )
    pick(deregistered, 5, "deregistered")
    summary = {
        "seed": seed,
        "areas": len(searched),
        "areaSize": AREA_SIZE,
        "extent": EXTENT,
        "correctionPeriod": CORRECTION_PERIOD,
        "pool": len(pool),
        "poolCorrected": len(corrected),
        "poolDeregistered": len(deregistered),
    }
    return sorted(picks.values(), key=lambda p: p.bro_id), summary


def deregistered_ids(
    name: str, parties: list[str], rng: random.Random, tries: int = 8
) -> list[str]:
    """Deregistered objects of a few accountable parties: the characteristics
    search leaves them out, the bro-ids listing does not."""
    result: list[str] = []
    for party in rng.sample(parties, min(tries, len(parties))):
        url = f"{types()[name]['api']}/bro-ids?bronhouder={party}&registered=nee"
        body = download(
            url, CACHE / "bro-corpus" / name / "bro-ids" / f"{party}-nee.json"
        )
        result += json.loads(body).get("broIds", [])
    return result


SAMPLERS = {"cpt": sample_cpt}


def fetch(name: str, bro_id: str) -> bytes:
    url = f"{types()[name]['api']}/objects/{bro_id}"
    return download(url, CACHE / "bro-corpus" / name / "objects" / f"{bro_id}.xml")


def write_corpus(name: str) -> None:
    picks, summary = SAMPLERS[name]()
    failed = []
    for p in picks:
        try:
            xml = fetch(name, p.bro_id)
        except OSError as error:
            failed.append(f"{p.bro_id}: {error}")
            continue
        p.reasons.append(f"{len(xml)} bytes")
    CORPUS.mkdir(parents=True, exist_ok=True)
    manifest = {
        "$comment": "Documents sampled from BRO's public REST API by bro_xml_tables.corpus. "
        "The documents are cached in .cache/bro-corpus/<type>/objects/.",
        "type": name,
        "sampled": date.today().isoformat(),
        "sampling": summary,
        "documents": [{"broId": p.bro_id, "reasons": p.reasons} for p in picks],
        "failed": failed,
    }
    target = CORPUS / f"{name}.json"
    target.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    fetched = [
        p.bro_id for p in picks if not any(f.startswith(p.bro_id) for f in failed)
    ]
    archive(name, [(bro_id, fetch(name, bro_id)) for bro_id in fetched])
    summaries = searched_characteristics(name)
    (CORPUS / f"{name}.characteristics.json").write_text(
        json.dumps(
            {bro_id: summaries[bro_id] for bro_id in fetched if bro_id in summaries},
            indent=1,
            sort_keys=True,
        )
        + "\n",
        encoding="utf-8",
    )
    print(
        f"{target}: {len(picks)} documents, {len(failed)} failed; pool {summary['pool']}"
    )


def searched_characteristics(name: str) -> dict[str, dict[str, str]]:
    """BRO's summaries of every object the sampling's searches returned, by BRO-ID:
    an independent account of each object to reconcile the tables with."""
    result: dict[str, dict[str, str]] = {}
    for path in sorted((CACHE / "bro-corpus" / name / "searches").glob("*.xml")):
        for c in parse_characteristics(path.read_text(encoding="utf-8")):
            result[c.bro_id] = c.fields
    return result


def archive(name: str, docs: list[tuple[str, bytes]]) -> None:
    """Write the documents as `<type>.tar.zst`, with fixed metadata so the same
    documents give the same bytes."""
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w", format=tarfile.PAX_FORMAT) as tar:
        for bro_id, xml in docs:
            info = tarfile.TarInfo(f"{bro_id}.xml")
            info.size, info.mtime, info.mode = len(xml), 0, 0o644
            tar.addfile(info, io.BytesIO(xml))
    compressed = zstandard.ZstdCompressor(level=19).compress(buffer.getvalue())
    (CORPUS / f"{name}.tar.zst").write_bytes(compressed)


def documents(name: str) -> list[tuple[str, bytes]]:
    """The corpus documents of a type, as (BRO-ID, XML), from `<type>.tar.zst`."""
    data = (
        zstandard.ZstdDecompressor()
        .decompressobj()
        .decompress((CORPUS / f"{name}.tar.zst").read_bytes())
    )
    with tarfile.open(fileobj=io.BytesIO(data)) as tar:
        return [
            (member.name.removesuffix(".xml"), tar.extractfile(member).read())
            for member in tar.getmembers()
        ]

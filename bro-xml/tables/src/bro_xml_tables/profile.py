"""What the corpus of a type actually holds, per field of its object schema.

Every document is parsed with the reader, and every value it produces is recorded
as (document, field path, occurrence, value), with list indices collapsed to `[]`.
DuckDB then summarises each path: in how many documents it occurs, how often it is
null, `onbekend` or another void reason, how long its lists are, its distinct
values and its range. These numbers decide what the tables hold; see LOADING.md.
"""

from __future__ import annotations

import json

import duckdb
import pyarrow as pa
from bro_xml_parser import NotTheRegistrationObject, Parser

from .corpus import documents
from .paths import PROFILES, object_schema


def values(produced, path: str = ""):
    """(path, value, list length) for every leaf of a parsed object; a list of
    objects or of scalars gives its length at its own path."""
    if isinstance(produced, dict):
        if set(produced) == {"voidReason"}:
            yield path, f"void:{produced['voidReason']}", None
            return
        if set(produced) >= {"x", "y"} and "epsg" in produced:
            yield path, f"point:{produced['epsg']}", None
            return
        if set(produced) == {"code", "codeSpace"}:
            yield path, produced["code"], None
            return
        for key, value in produced.items():
            yield from values(value, f"{path}.{key}" if path else key)
    elif isinstance(produced, list):
        yield path, None, len(produced)
        for item in produced:
            yield from values(item, f"{path}[]")
    else:
        yield path, produced, None


def observations(name: str) -> pa.Table:
    parser = Parser(object_schema(name))
    rows = {"bro_id": [], "path": [], "value": [], "length": [], "warnings": []}
    for bro_id, xml in documents(name):
        try:
            produced = parser.parse(xml)
        except NotTheRegistrationObject:
            continue
        warnings = produced.pop("warnings")
        for path, value, length in values(produced):
            rows["bro_id"].append(bro_id)
            rows["path"].append(path)
            rows["value"].append(None if value is None else str(value))
            rows["length"].append(length)
            rows["warnings"].append(len(warnings))
    return pa.table(rows)


SUMMARY = """
with o as (select * from observations),
docs as (select count(distinct bro_id) n from o)
select
  path,
  count(distinct bro_id) filter (where value is not null or length > 0) as documents,
  round(100.0 * count(distinct bro_id) filter (where value is not null or length > 0)
        / (select n from docs), 1) as pct_documents,
  count(*) filter (where length is null) as values,
  count(*) filter (where length is null and value is null) as nulls,
  count(*) filter (where value like 'void:%') as void,
  min(length) as min_length,
  max(length) as max_length,
  count(distinct value) as distinct_values,
  min(try_cast(value as double)) as min_number,
  max(try_cast(value as double)) as max_number,
  (list(distinct value order by value) filter (where value is not null))[1:8] as sample
from o
group by path
order by path
"""


def write_profile(name: str) -> None:
    table = observations(name)
    con = duckdb.connect()
    con.register("observations", table)
    summary = con.sql(SUMMARY).to_arrow_table().to_pylist()
    documents_count = con.sql(
        "select count(distinct bro_id) from observations"
    ).fetchall()[0][0]
    warned = con.sql(
        "select count(distinct bro_id) from observations where warnings > 0"
    ).fetchall()[0][0]
    PROFILES.mkdir(parents=True, exist_ok=True)
    target = PROFILES / f"{name}.profile.json"
    target.write_text(
        json.dumps(
            {
                "documents": documents_count,
                "documentsWithWarnings": warned,
                "paths": summary,
            },
            ensure_ascii=False,
            indent=1,
            default=str,
        )
        + "\n",
        encoding="utf-8",
    )
    print(
        f"{target}: {documents_count} documents, {len(summary)} paths, {warned} with warnings"
    )

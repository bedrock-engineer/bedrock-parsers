"""A BRO XML parser driven only by an object schema (bro-xml/schemas/<type>.schema.json).

It knows nothing about CPT, BHR-GT or any other BRO type: it interprets the JSON
Schema plus the `bro:` keywords, so everything type-specific is in the schema.
"""

from __future__ import annotations

import re
from typing import Any

from lxml import etree

SENTINEL = -999999
DECIMAL = re.compile(r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?")
INTEGER = re.compile(r"[+-]?\d+")
WHITESPACE = re.compile(r"\s+")
DATE_FORMATS = [
    re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})?"),
    re.compile(r"\d{4}-\d{2}-\d{2}"),
    re.compile(r"\d{4}-\d{2}"),
    re.compile(r"\d{4}"),
]


def to_float(text: str) -> float | None:
    """The text as a number, or None when it is not wholly one."""
    stripped = text.strip()
    return float(stripped) if DECIMAL.fullmatch(stripped) else None


def to_int(text: str) -> int | None:
    stripped = text.strip()
    return int(stripped) if INTEGER.fullmatch(stripped) else None


def is_missing_number(raw: str | None) -> bool:
    return (
        not raw
        or raw.strip() == ""
        or raw.strip() == str(SENTINEL)
        or raw.strip().lower() == "nan"
    )


def parse_boolean(raw: str | None) -> bool | None:
    value = (raw or "").strip().lower()
    if value in ("ja", "true", "1"):
        return True
    if value in ("nee", "false", "0"):
        return False
    return None


def parse_date(raw: str | None) -> str | None:
    stripped = (raw or "").strip()
    return (
        stripped
        if stripped and any(f.fullmatch(stripped) for f in DATE_FORMATS)
        else None
    )


CELLS = {
    "number": to_float,
    "integer": to_int,
    "string": lambda raw: raw.strip() or None,
    "boolean": parse_boolean,
}


def is_nil_cell(raw: str, column: dict) -> bool:
    """A cell is nil when its text is one of the column's nil values or, in a
    numeric column, a number equal to one."""
    nils = column.get("nil", [])
    text = raw.strip()
    if text in nils:
        return True
    if column.get("type", "number") not in ("number", "integer"):
        return False
    number = to_float(text)
    return number is not None and any(to_float(v) == number for v in nils)


def namespace_family(uri: str) -> str:
    """A namespace without its version: BRO publishes one schema under several."""
    return re.sub(r"/\d+(?:\.\d+)?$", "", re.sub(r"^https://", "http://", uri))


class Parser:
    """Parses BRO XML documents of one type with that type's object schema."""

    def __init__(self, schema: dict):
        self.schema = schema
        self.latitude_first = set(schema.get("bro:latitudeFirst", []))
        self.namespaces: dict[str, str] = dict(schema["bro:namespaces"])
        self.warnings: list[str] = []

    def parse(self, xml: bytes) -> dict:
        """The registration object in one dispatch document, plus `warnings`."""
        root = etree.fromstring(xml)
        declared = {namespace_family(uri): uri for uri in root.nsmap.values()}
        self.namespaces = {
            prefix: declared.get(namespace_family(uri), uri)
            for prefix, uri in self.schema["bro:namespaces"].items()
        }
        start = root.xpath("//*[local-name()='dispatchDocument']/*[1]")
        if not start:
            raise ValueError("Root element not found: dispatchDocument")
        self.warnings = []
        value, _ = self.object(start[0], self.schema, root=True)
        return {**value, "warnings": self.warnings}

    # XPath

    def all(self, node, query: str) -> list:
        return node.xpath(query, namespaces=self.namespaces)

    def first(self, node, query: str):
        found = self.all(node, query)
        return found[0] if found else None

    def text(self, node) -> str | None:
        """A node's string value, trimmed; None when empty. An attribute's value."""
        if node is None:
            return None
        value = str(node) if isinstance(node, str) else node.xpath("string()")
        return value.strip() or None

    def text_at(self, node, query: str) -> str | None:
        return self.text(self.first(node, query))

    # Schema nodes

    def run(self, node, schema: dict) -> tuple[Any, bool]:
        """One schema node against its enclosing node: (value, found)."""
        if "bro:decoder" in schema:
            return self.columns(node, schema["bro:decoder"]), True
        at = schema.get("bro:at")
        own = self.first(node, at) if at else node
        if own is None:
            return ([] if schema.get("type") == "array" else None), False
        if "bro:decode" in schema:
            return self.leaf(own, schema)
        if schema.get("type") == "array":
            return self.array(own, schema)
        return self.object(own, schema)

    def object(self, node, schema: dict, root: bool = False) -> tuple[Any, bool]:
        out = {}
        for key, field in schema["properties"].items():
            value, found = self.run(node, field)
            if found:
                out[key] = value
                continue
            presence = field.get("bro:presence", "optional")
            if presence == "required":
                if root:
                    raise ValueError(f"Required field missing or invalid: {key}")
                return None, False
            if presence == "omit":
                continue
            out[key] = value
        return out, True

    def array(self, node, schema: dict) -> tuple[list, bool]:
        items = self.all(node, schema["bro:each"])
        item = schema["items"]
        out = []
        for item_node in items:
            value, found = self.run(item_node, item)
            if not found:
                if "bro:decode" not in item or item["bro:decode"] == "gmlLocation":
                    self.warnings.append(
                        f'Dropped an item from array "{schema["bro:each"]}": required data was missing'
                    )
                continue
            out.append(value)
        return out, len(items) > 0

    def leaf(self, node, schema: dict) -> tuple[Any, bool]:
        decode = schema["bro:decode"]
        if decode == "gmlLocation":
            return self.location(node), True
        raw = self.text(node)
        found = raw is not None
        if decode == "text":
            return raw, found
        if decode == "date":
            if "bro:voidReason" in schema:
                reason = self.text_at(node, schema["bro:voidReason"])
                return (
                    {"voidReason": reason} if reason is not None else parse_date(raw)
                ), True
            return parse_date(raw), found
        if decode == "number":
            return self.number(raw, to_float, "float"), found
        if decode == "integer":
            return self.number(raw, to_int, "integer"), found
        if decode == "boolean":
            return parse_boolean(raw), found
        if decode == "code":
            if raw is None:
                return None, False
            code_space = self.text_at(node, "@codeSpace")
            if code_space is None:
                self.warnings.append(f'Coded value "{raw}" has no codeSpace attribute')
                return None, True
            return {"code": raw, "codeSpace": code_space}, True
        if decode in ("measure", "quantity"):
            value = self.number(raw, to_float, "float")
            uom = self.text_at(node, "@uom")
            if value is None:
                return None, found
            if decode == "measure":
                if uom is None:
                    self.warnings.append(f'Measured value "{raw}" has no uom attribute')
                    return None, found
                return {"value": value, "uom": uom}, found
            unit = schema["bro:unit"]
            if uom != unit:
                found_unit = "none" if uom is None else f'"{uom}"'
                self.warnings.append(
                    f'Expected unit "{unit}" but found {found_unit} for value "{raw}"'
                )
                return None, found
            return value, found
        raise ValueError(f"Unknown decode: {decode}")

    def number(self, raw: str | None, parse, kind: str):
        if is_missing_number(raw):
            return None
        value = parse(raw)
        if value is None:
            self.warnings.append(f'Failed to parse {kind} value: "{raw}"')
        return value

    def location(self, node) -> dict | None:
        """GML point → {x, y, epsg}; x is easting or longitude whatever the CRS's axis order."""
        srs = self.text_at(node, "./@srsName") or self.text_at(
            node, ".//gml:Point/@srsName"
        )
        if not srs:
            return None
        match = re.search(r"EPSG::?(\d+)", srs, re.IGNORECASE)
        epsg = f"EPSG:{match.group(1)}" if match else srs
        coordinates = [
            to_float(c)
            for c in WHITESPACE.split(self.text_at(node, ".//gml:pos") or "")
        ]
        if len(coordinates) < 2 or coordinates[0] is None or coordinates[1] is None:
            return None
        first, second = coordinates[0], coordinates[1]
        if epsg in self.latitude_first:
            return {"x": second, "y": first, "epsg": epsg}
        return {"x": first, "y": second, "epsg": epsg}

    # CSV blocks

    def separator(self, node, spec: dict | None):
        if spec is None:
            return None
        if "attr" in spec:
            value = self.text_at(node, spec["attr"])
            if value:
                return value
            if self.all(node, spec["attr"]):
                return WHITESPACE  # a whitespace separator reads back empty
        return spec["default"]

    def columns(self, node, spec: dict) -> list[dict]:
        record = spec["record"]
        declared = self.text_at(node, record["at"])
        if declared is not None and declared != record["name"]:
            self.warnings.append(
                f'CSV block declares record "{declared}", expected "{record["name"]}"'
            )
        columns: list[dict | None] = list(spec["columns"])
        if "flags" in spec:
            by_name = {c["name"]: c for c in spec["columns"]}
            flags = spec["flags"]
            columns = [
                by_name.get(etree.QName(flag).localname)
                if (self.text(flag) or "").lower() == flags["includeWhen"]
                else None
                for flag in self.all(node, flags["flags"])
            ]
        row_separator = self.separator(node, spec.get("rowSeparator"))
        column_separator = self.separator(node, spec.get("colSeparator"))
        decimal = self.separator(node, spec.get("decimalSeparator"))
        if isinstance(decimal, str) and decimal != ".":
            columns = [
                {**c, "decimal": decimal}
                if c and c["type"] in ("number", "integer")
                else c
                for c in columns
            ]
        rows = decode_rows(
            self.text_at(node, spec["values"]),
            columns,
            WHITESPACE if row_separator is None else row_separator,
            column_separator if isinstance(column_separator, str) else ",",
        )
        stated = self.text_at(node, spec["count"]) if "count" in spec else None
        if stated is not None and to_int(stated) != len(rows):
            self.warnings.append(f"CSV block states {stated} rows, decoded {len(rows)}")
        if "sortBy" in spec:
            key = spec["sortBy"]
            rows.sort(key=lambda r: r.get(key) or 0)
        return rows


def decode_rows(
    text: str | None, columns: list[dict | None], row_separator, column_separator: str
) -> list[dict]:
    """Split CSV text into rows and cells; read each column's cell by position."""
    if not text or text.strip() == "":
        return []
    required = sum(1 for c in columns if c)
    trimmed = text.strip()
    rows = (
        row_separator.split(trimmed)
        if isinstance(row_separator, re.Pattern)
        else trimmed.split(row_separator)
    )
    out = []
    for row in rows:
        if row.strip() == "":
            continue
        cells = row.split(column_separator)
        if len(cells) < required:
            continue
        record = {}
        for i, column in enumerate(columns):
            if column is None:
                continue
            cell = cells[i] if i < len(cells) else None
            if cell is not None and "decimal" in column:
                cell = cell.replace(column["decimal"], ".")
            record[column["name"]] = (
                None
                if cell is None or is_nil_cell(cell, column)
                else CELLS[column.get("type", "number")](cell)
            )
        out.append(record)
    return out

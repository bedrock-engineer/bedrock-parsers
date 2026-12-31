"""A BRO-XML parser driven only by an object schema (schemas/object-schemas/<type>-object.schema.json).

It knows nothing about CPT, BHR-GT or any other BRO registration type: it interprets the JSON
Schema plus the `bedrock:` and `bro:` keywords, so everything type-specific is in the schema.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime
from typing import NamedTuple
from urllib.parse import urlsplit

from lxml import etree

type Json = dict[str, Json] | list[Json] | str | int | float | bool | None
"""A parsed value, at any level of the object."""

FORMAT_MAJOR = 3
"""The major version of the object schema format (`bedrock:format`) this parser reads."""
DECIMAL = re.compile(r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?")
INTEGER = re.compile(r"[+-]?\d+")
WHITESPACE = re.compile(r"\s+")
DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
DATE_TIME = re.compile(
    r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(Z|[+-]\d{2}:\d{2})?"
)


def to_float(text: str) -> float | None:
    """The text as a number, or None when it is not wholly one."""
    stripped = text.strip()
    return float(stripped) if DECIMAL.fullmatch(stripped) else None


def to_int(text: str) -> int | None:
    stripped = text.strip()
    return int(stripped) if INTEGER.fullmatch(stripped) else None


def parse_boolean(raw: str | None) -> bool | None:
    value = (raw or "").strip().lower()
    if value in ("ja", "true", "1"):
        return True
    if value in ("nee", "false", "0"):
        return False
    return None


def is_date(text: str) -> bool:
    """Whether the text is a day that exists, such as `2020-05-15`."""
    return DATE.fullmatch(text) is not None and exists(date, text)


def is_partial_date(text: str) -> bool:
    """Whether the text is a day, a month (`2020-05`) or a year (`2020`)."""
    first_day = {4: "-01-01", 7: "-01"}.get(len(text), "")
    return is_date(text + first_day)


def is_date_time(text: str) -> bool:
    """Whether the text is a moment that exists, with or without an offset."""
    return DATE_TIME.fullmatch(text) is not None and exists(datetime, text)


def has_offset(date_time: str) -> bool:
    """Whether a valid moment says its offset from UTC."""
    match = DATE_TIME.fullmatch(date_time)
    return match is not None and match[1] is not None


def exists(kind: type[date], text: str) -> bool:
    try:
        kind.fromisoformat(text)
    except ValueError:
        return False
    return True


CELLS = {
    "number": to_float,
    "integer": to_int,
    "string": lambda raw: raw.strip() or None,
    "boolean": parse_boolean,
}


CRS_URN = "urn:ogc:def:crs:"
CRS_URL = ("www.opengis.net", "def", "crs")
EASTWARD = ("easting", "longitude")


def epsg(srs_name: str) -> str | None:
    """`EPSG:<code>` for an OGC identifier of an EPSG CRS, in its URN form
    (`urn:ogc:def:crs:EPSG:<version>:<code>`) or its URL form
    (`http://www.opengis.net/def/crs/EPSG/<version>/<code>`); None for anything else.
    The version may be empty."""
    name = srs_name.strip()
    if name.lower().startswith(CRS_URN):
        parts = name[len(CRS_URN) :].split(":")
    else:
        url = urlsplit(name)
        segments = url.path.strip("/").split("/")
        if (
            url.scheme not in ("http", "https")
            or (url.netloc, *segments[:2]) != CRS_URL
        ):
            return None
        parts = segments[2:]
    if len(parts) != 3:
        return None
    authority, _version, code = parts
    return f"EPSG:{code}" if authority.upper() == "EPSG" and code.isdigit() else None


XSI_NIL = "{http://www.w3.org/2001/XMLSchema-instance}nil"


def is_nil(node) -> bool:
    """An element marked `xsi:nil="true"`: it holds no value."""
    return not isinstance(node, str) and node.get(XSI_NIL) in ("true", "1")


class NilValues(NamedTuple):
    """A column's nil values: as texts, and, in a numeric column, as numbers."""

    texts: frozenset[str]
    numbers: frozenset[float]


def nil_values(column: dict) -> NilValues:
    texts = frozenset(column.get("nil", []))
    if column.get("type", "number") not in ("number", "integer"):
        return NilValues(texts, frozenset())
    numbers = (to_float(text) for text in texts)
    return NilValues(texts, frozenset(n for n in numbers if n is not None))


def is_nil_cell(raw: str, column: dict, nils: NilValues | None = None) -> bool:
    """A cell is nil when its text is one of the column's nil values or, in a
    numeric column, a number equal to one. `nils` are the column's `nil_values`,
    when they were read already."""
    nils = nil_values(column) if nils is None else nils
    text = raw.strip()
    if text in nils.texts:
        return True
    return bool(nils.numbers) and to_float(text) in nils.numbers


def namespace_family(uri: str) -> str:
    """A namespace without its version: BRO publishes one schema under several."""
    return re.sub(r"/\d+(?:\.\d+)?$", "", re.sub(r"^https://", "http://", uri))


def quoted(text: str) -> str:
    """The text for a warning: in quotes, on one line, and cut off after 60 characters."""
    text = " ".join(text.split())
    return f'"{text}"' if len(text) <= 60 else f'"{text[:60]}…"'


def is_attribute(node) -> bool:
    """An attribute comes out of an XPath as a string that knows its element."""
    return isinstance(node, str)


def local_name(node) -> str:
    """The name of an element without its namespace, or that of an attribute after an `@`."""
    if is_attribute(node):
        return f"@{etree.QName(node.attrname).localname}"
    return etree.QName(node).localname


def steps(node, start, *, positions: bool) -> str:
    """The path from `start` to an element or attribute, by local names. With
    `positions`, an element that occurs more than once in its parent has its number,
    from 1: `dissipationTest[2]/disResult`."""
    names = []
    if is_attribute(node):
        names.append(local_name(node))
        node = node.getparent()
    while node is not start:
        name = local_name(node)
        if positions:
            before = sum(1 for _ in node.itersiblings(node.tag, preceding=True))
            if before or next(node.itersiblings(node.tag), None) is not None:
                name += f"[{before + 1}]"
        names.append(name)
        node = node.getparent()
    return "/".join(reversed(names)) or etree.QName(start).localname


class UnreadableFile(ValueError):
    """The file is not a BRO-XML file with a BRO entry of the BRO registration type that the parser
    reads."""


class NotTheRegistrationObject(UnreadableFile):
    """The file holds none of the elements in the schema's `bro:registrationObjects`, but
    `BRO_DO` for a BRO entry that was taken out of registration, which holds only
    its BRO-ID and when it was deregistered."""

    def __init__(self, found: str, expected: list[str]):
        super().__init__(f"The document holds {found}, not {' or '.join(expected)}")
        self.found = found
        self.expected = expected


class RejectedRequest(UnreadableFile):
    """The file is BRO's response to a request that it rejected, such as one for a BRO-ID that
    does not exist. It holds no BRO entry, only BRO's `reason`, which is empty when BRO gives
    none, and, when the request itself was wrong, an error for each thing that was wrong with
    it, in order: `errors`."""

    def __init__(self, reason: str, errors: list[str]):
        details = f" {'; '.join(errors)}" if errors else ""
        super().__init__(
            f"BRO rejected the request: {reason or 'no reason given'}{details}"
        )
        self.reason = reason
        self.errors = errors


class RequiredValueMissing(UnreadableFile):
    """The file has no value for an object property that the object schema requires, or one that
    could not be read. `warnings` says what could not be read."""

    def __init__(self, missing: list[str], warnings: list[str]):
        super().__init__(f"Required value missing: {', '.join(missing)}")
        self.missing = missing
        self.warnings = warnings


def read_xml(xml: bytes):
    """The root element of a file, which is read once: the functions below take it."""
    try:
        return etree.fromstring(xml)
    except etree.XMLSyntaxError as error:
        raise UnreadableFile(f"The file is not XML: {error}") from error


def dispatch_document(root):
    """The element `dispatchDocument` of a BRO-XML file, which holds the BRO entry, from
    the root element of the file."""
    found = root.xpath("//*[local-name()='dispatchDocument']")
    if not found:
        if root.xpath("normalize-space(*[local-name()='responseType'])") == "rejection":
            reason = root.xpath("normalize-space(*[local-name()='rejectionReason'])")
            errors = root.xpath(
                "*[local-name()='criterionError']/*[local-name()='specification']"
            )
            raise RejectedRequest(
                reason, [error.xpath("normalize-space()") for error in errors]
            )
        raise UnreadableFile("Root element not found: dispatchDocument")
    return found[0]


@dataclass
class Parsed:
    """What a parser returns for one BRO-XML file: the object, which the object schema
    describes, and beside it the warnings: what in the file could not be read, or is
    not in the schema."""

    object: dict[str, Json]
    warnings: list[str]


class Parser:
    """Parses the BRO-XML files of one BRO registration type with that type's object
    schema. It keeps the entry that it reads, so it reads one at a time: give each thread a
    parser of its own."""

    def __init__(self, schema: dict):
        version = schema.get("bedrock:format", "")
        if version.split(".")[0] != str(FORMAT_MAJOR):
            raise ValueError(
                f"Object schema format {version or 'unknown'}: this parser reads {FORMAT_MAJOR}.x"
            )
        self.schema = schema
        self.crs: dict[str, dict] = schema.get("bedrock:crs", {})
        self.namespaces: dict[str, str] = dict(schema["bedrock:namespaces"])
        # The element that holds the BRO entry. Paths in warnings start below it.
        self.start: etree._Element | None = None
        # What could not be read: how often, and the text and node of the first one, by
        # problem and path without positions.
        self.problems: dict[tuple[str, str], list] = {}
        # The required object properties without a value: how often, and the path of the first one, by
        # path without positions.
        self.missing: dict[str, list] = {}
        # The elements of the file whose text was read, and those a schema node is at.
        self.read: set = set()
        self.reached: set = set()

    def parse(self, xml: bytes) -> Parsed:
        """The BRO entry in one BRO-XML file as an object, with the warnings. The object
        always follows the schema: a file without a required value is an error."""
        return self.parse_document(dispatch_document(read_xml(xml)))

    def parse_document(self, document) -> Parsed:
        """`parse` of a file whose element `dispatchDocument` is read already."""
        start = self.entries(document)
        if len(start) > 1:
            first = [
                f"The document holds {len(start)} BRO entries, only the first was read"
            ]
        else:
            first = []
        return self.entry(start[0], first)

    def entries(self, document) -> list:
        """The elements of the BRO entries in the file of `document`, its first
        `dispatchDocument`: one in each `dispatchDocument`. A file has one, and BRO's
        response to a search has one for each entry it found."""
        root = document.getroottree().getroot()
        declared = {namespace_family(uri): uri for uri in root.nsmap.values()}
        self.namespaces = {
            prefix: declared.get(namespace_family(uri), uri)
            for prefix, uri in self.schema["bedrock:namespaces"].items()
        }
        start = root.xpath("//*[local-name()='dispatchDocument']/*")
        if not start:
            raise UnreadableFile("dispatchDocument is empty")
        return start

    def entry(
        self, start, warnings_before: list[str] | None = None, required: bool = True
    ) -> Parsed:
        """One BRO entry of `entries` as an object, with the warnings, after those in
        `warnings_before`. With `required=False`, an entry without a required value is
        no error: the value is None, and a warning says that it is missing."""
        expected = self.schema.get("bro:registrationObjects")
        found = etree.QName(start).localname
        if expected and found not in expected:
            raise NotTheRegistrationObject(found, expected)
        self.start = start
        self.problems, self.missing = {}, {}
        self.read, self.reached = set(), set()
        value, _ = self.object(self.start, self.schema)
        self.find_unread(self.start)
        warnings = [*(warnings_before or []), *self.warnings()]
        if self.missing:
            missing = RequiredValueMissing(
                [
                    f"{path} ({times} times)" if times > 1 else path
                    for times, path in self.missing.values()
                ],
                warnings,
            )
            if required:
                raise missing
            warnings.append(str(missing))
        return Parsed(value, warnings)

    # Required values

    def require(self, value, schema: dict, node, name: str) -> None:
        """Record that an object property has no value although its schema requires one: it is null,
        or a list with too few items. `node` is the element that the object property is in."""
        if isinstance(value, list):
            if len(value) >= schema.get("minItems", 0):
                return
        elif value is not None or self.allows_null(schema):
            return
        inside, first = (
            ""
            if node is self.start
            else steps(node, self.start, positions=positions) + "/"
            for positions in (False, True)
        )
        self.missing.setdefault(inside + name, [0, first + name])[0] += 1

    def allows_null(self, schema: dict) -> bool:
        types = schema.get("type")
        if types == "null" or (isinstance(types, list) and "null" in types):
            return True
        return any(self.allows_null(one) for one in schema.get("anyOf", []))

    # Warnings

    def warn(self, problem: str, example: str, node) -> None:
        """Record that something at `node` could not be read. `example` is its text."""
        key = (problem, steps(node, self.start, positions=False))
        self.problems.setdefault(key, [0, example, node])[0] += 1

    def warnings(self) -> list[str]:
        """One warning for each problem at each path, with the place of the first one."""
        return [
            f"{problem}: {f'{times} times, the first is ' if times > 1 else ''}"
            f"{example} at {steps(node, self.start, positions=True)}"
            for (problem, _), (times, example, node) in self.problems.items()
        ]

    def find_unread(self, element) -> None:
        """Warn about each text in `element` that was not read: of an element that is
        not in the schema, or that occurs more often than the schema says. An element in
        which nothing was read counts once, with all the text inside it."""
        if element in self.read:
            return
        if text := (element.text or "").strip():
            self.warn("Text not read", quoted(text), element)
        for child in element.iterchildren("*"):
            if any(e in self.read or e in self.reached for e in child.iter("*")):
                self.find_unread(child)
            elif text := child.xpath("normalize-space()"):
                self.warn("Element not read", quoted(text), child)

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
        if isinstance(node, str):
            return str(node).strip() or None
        self.read.add(node)
        return node.xpath("string()").strip() or None

    def text_at(self, node, query: str) -> str | None:
        return self.text(self.first(node, query))

    # Schema nodes

    def run(self, node, schema: dict) -> tuple[Json, bool]:
        """One schema node against its enclosing node: (value, found)."""
        if "bedrock:decoder" in schema:
            return self.columns(node, schema["bedrock:decoder"], schema["items"]), True
        at = schema.get("bedrock:at")
        own = self.first(node, at) if at else node
        if own is None:
            return ([] if schema.get("type") == "array" else None), False
        if not isinstance(own, str):
            self.reached.add(own)
        if is_nil(own) and "properties" in schema:
            return None, True
        if "bedrock:decode" in schema:
            return self.leaf(own, schema)
        if schema.get("type") == "array":
            return self.array(own, schema)
        return self.object(own, schema)

    def object(self, node, schema: dict) -> tuple[dict[str, Json], bool]:
        """Every object property, read or not: one missing is null, or [] for an array."""
        out = {}
        for key, object_property_schema in schema["properties"].items():
            out[key], _ = self.run(node, object_property_schema)
            self.require(out[key], object_property_schema, node, key)
        return out, True

    def array(self, node, schema: dict) -> tuple[list[Json], bool]:
        items = self.all(node, schema["bedrock:each"])
        item = schema["items"]
        out = []
        for item_node in items:
            value, found = self.run(item_node, item)
            if found:
                self.require(value, item, node, local_name(item_node))
                out.append(value)
        return out, len(items) > 0

    def leaf(self, node, schema: dict) -> tuple[Json, bool]:
        decode = schema["bedrock:decode"]
        if decode == "gmlLocation":
            return self.location(node), True
        if decode == "elementName":
            return etree.QName(node).localname, True
        raw = self.text(node)
        found = raw is not None
        if decode == "text":
            return raw, found
        if decode == "date":
            return self.date(raw, is_date, "date", node), found
        if decode == "partialDate":
            reason = self.text_at(node, schema["bro:voidReason"])
            if reason is not None:
                return {"voidReason": reason}, True
            return self.date(raw, is_partial_date, "date", node), True
        if decode == "dateTime":
            moment = self.date(raw, is_date_time, "date-time", node)
            if moment is not None and not has_offset(moment):
                self.warn("Date-time without an offset from UTC", quoted(moment), node)
                return None, found
            return moment, found
        if decode == "number":
            return self.number(raw, to_float, "float", node), found
        if decode == "integer":
            return self.number(raw, to_int, "integer", node), found
        if decode == "boolean":
            truth = parse_boolean(raw)
            if raw is not None and truth is None:
                self.warn("Failed to parse boolean value", quoted(raw), node)
            return truth, found
        if decode == "code":
            if raw is None:
                return None, False
            code_space = self.text_at(node, "@codeSpace")
            if code_space is None:
                self.warn("Code without a codeSpace attribute", quoted(raw), node)
                return None, True
            return {"code": raw, "codeSpace": code_space}, True
        if decode in ("measure", "quantity"):
            value = self.number(raw, to_float, "float", node)
            uom = self.text_at(node, "@uom")
            if raw is None or value is None:
                return None, found
            if decode == "measure":
                if uom is None:
                    self.warn("Number without a uom attribute", quoted(raw), node)
                    return None, found
                return {"value": value, "uom": uom}, found
            unit = schema["bedrock:unit"]
            if uom != unit:
                found_unit = "no unit" if uom is None else f'unit "{uom}"'
                problem = f'Number with {found_unit} instead of "{unit}"'
                self.warn(problem, quoted(raw), node)
                return None, found
            return value, found
        raise ValueError(f"Unknown decode: {decode}")

    def number(self, raw: str | None, parse, kind: str, node):
        if raw is None:
            return None
        value = parse(raw)
        if value is None:
            self.warn(f"Failed to parse {kind} value", quoted(raw), node)
        return value

    def date(self, raw: str | None, is_valid, kind: str, node) -> str | None:
        """The text itself, when it is a date of the right kind."""
        if raw is None or is_valid(raw):
            return raw
        self.warn(f"Failed to parse {kind} value", quoted(raw), node)
        return None

    def location(self, node) -> dict | None:
        """GML point → {x, y, epsg}; x is the easting or longitude whatever the order
        of the CRS's axes."""
        srs = self.text_at(node, "./@srsName") or self.text_at(
            node, ".//gml:Point/@srsName"
        )
        position = self.text_at(node, ".//gml:pos")
        if not srs:
            if position is not None:
                self.warn("Location without a srsName", quoted(position), node)
            return None
        code = epsg(srs)
        if code not in self.crs:
            self.warn("Location in a CRS that BRO does not allow", quoted(srs), node)
            return None
        if position is None:
            return None
        coordinates = [to_float(c) for c in WHITESPACE.split(position)]
        # the number of coordinates, which BRO's response to a search gives. GML allows it
        # where srsName is, and on gml:pos
        dimension = (
            self.text_at(node, "./@srsDimension")
            or self.text_at(node, ".//gml:Point/@srsDimension")
            or self.text_at(node, ".//gml:pos/@srsDimension")
        )
        if dimension is not None and to_int(dimension) != len(coordinates):
            problem = f"Location with srsDimension {dimension}, but other coordinates"
            self.warn(problem, quoted(position), node)
        if len(coordinates) < 2 or None in coordinates[:2]:
            self.warn("Location that is not two coordinates", quoted(position), node)
            return None
        if len(coordinates) > 2:
            problem = "Location of which only the first two coordinates were read"
            self.warn(problem, quoted(position), node)
        first, second = coordinates[:2]
        if self.crs[code]["pos"][0] in EASTWARD:
            return {"x": first, "y": second, "epsg": code}
        return {"x": second, "y": first, "epsg": code}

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

    def resolve(self, schema: dict) -> dict:
        """A `$ref` to the schema's own `$defs`, followed."""
        ref = schema.get("$ref", "")
        return self.schema["$defs"][ref.rsplit("/", 1)[-1]] if ref else schema

    def columns(self, node, spec: dict, items: dict) -> list[Json]:
        record = spec["record"]
        values = self.first(node, spec["values"])
        block = node if values is None else values
        declared = self.text_at(node, record["at"])
        if declared is not None and declared != record["name"]:
            problem = f'CSV block with another record than "{record["name"]}"'
            self.warn(problem, quoted(declared), block)
        cells = self.resolve(items)["properties"]
        columns = [column(name, cells[name]) for name in spec["columns"]]
        row_separator = self.separator(node, spec.get("rowSeparator"))
        column_separator = self.separator(node, spec.get("colSeparator"))
        decimal = self.separator(node, spec.get("decimalSeparator"))
        if isinstance(decimal, str) and decimal != ".":
            columns = [
                {**c, "decimal": decimal} if c["type"] in ("number", "integer") else c
                for c in columns
            ]
        rows, problems = decode_rows(
            self.text(values),
            columns,
            WHITESPACE if row_separator is None else row_separator,
            column_separator if isinstance(column_separator, str) else ",",
        )
        for problem, example in problems:
            self.warn(problem, example, block)
        for name in spec["columns"]:
            if not self.allows_null(cells[name]):
                for row in rows:
                    self.require(row[name], cells[name], block, name)
        stated = self.text_at(node, spec["count"]) if "count" in spec else None
        if stated is not None and to_int(stated) != len(rows):
            example = f"{len(rows)} instead of {quoted(stated)}"
            self.warn("CSV block with another number of rows", example, block)
        return list(rows)


def column(name: str, cell: dict) -> dict:
    """A CSV column from its cell's schema: its name, type and nil texts."""
    types = cell["type"] if isinstance(cell["type"], list) else [cell["type"]]
    kind = next(t for t in types if t != "null")
    return {"name": name, "type": kind, "nil": cell.get("bedrock:nil", [])}


def decode_rows(
    text: str | None, columns: list[dict], row_separator, column_separator: str
) -> tuple[list[dict], list[tuple[str, str]]]:
    """Split CSV text into rows and cells, and read each column's cell by position:
    the rows, and each problem with a row or cell, as (problem, which one)."""
    if not text or text.strip() == "":
        return [], []
    trimmed = text.strip()
    rows = (
        row_separator.split(trimmed)
        if isinstance(row_separator, re.Pattern)
        else trimmed.split(row_separator)
    )
    out = []
    problems: list[tuple[str, str]] = []
    # each column's nil values, read once for the whole block
    prepared = [(c, c.get("type", "number"), nil_values(c)) for c in columns]
    for number, row in enumerate((r for r in rows if r.strip()), start=1):
        cells = row.split(column_separator)
        if len(cells) < len(columns):
            problem = f"CSV row with fewer than {len(columns)} cells, left out"
            problems.append((problem, f"row {number}"))
            continue
        if any(cell.strip() for cell in cells[len(columns) :]):
            problem = f"CSV row with more than {len(columns)} cells, the rest left out"
            problems.append((problem, f"row {number}"))
        record = {}
        for (column, kind, nils), raw in zip(prepared, cells):
            cell = raw.replace(column["decimal"], ".") if "decimal" in column else raw
            nil = is_nil_cell(cell, column, nils)
            value = None if nil else CELLS[kind](cell)
            if value is None and not nil and cell.strip():
                problem = f'Cell in CSV column "{column["name"]}" not of type {kind}'
                problems.append((problem, f"{quoted(raw.strip())} in row {number}"))
            record[column["name"]] = value
        out.append(record)
    return out, problems

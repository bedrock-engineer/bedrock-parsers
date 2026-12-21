"""The relational schema of a BRO type, read from its object schema alone.

- The registration object is a table, and so is each list of objects and each
  CSV block.
- An object held once (1..1) is part of the table it sits in: its fields are
  columns there. An object that can be absent (0..1) is a table of its own, so an
  absent object is told apart from one whose fields are all empty. The choices
  can turn either way round, with the reason.
- An object that only wraps one value (GML's `phenomenonTime/timePosition`) is
  that value: a column named after the object.
- A list of values (BHR-GT's `boringProcedure`: codes) is a table too, with a row
  per value, in document order: not every database has array columns. A code list
  the schema fixes leaves only the codes. Its index is named after its column
  (`removed_material_index`), not after the table, whose name can be long.
- A row is keyed by the `object_hash` of the object it comes from
  (`object_hash.py`) and its position in each list it lies in, counting from 1
  within its parent's row: an electrode is (object_hash, monitoring_tube_index,
  geo_ohm_cable_index, electrode_index). A table of an object held once per row of
  its parent has its parent's key. The key of the parent is the start of the key,
  and the foreign key. A BRO-ID is an ordinary column: it can be missing, and the
  versions of a BRO entry share it.
- An object that occurs in several places with the same name and XSD type
  (`bro:type`), and is a table in at least one of them, is one table for all of
  them (BHR-G's `soil`, in a layer, a layer component and a thin stratum). It is
  numbered in the document (`soil_index`), and each row points to the one row it
  lies in by that row's key, the other pointers null. The choices can keep such
  an object apart (`separate`).
- A table is named after its object, a column after its field, in snake_case,
  with any other character an underscore (BHR-G's `fraction0to0.2um` is
  `fraction0to0_2um`).
  Table names that clash, or that Postgres reserves, each get one more part of
  their path in front until none do (GMW's `survey` and `event_data_survey`).
  Columns of one table that would share a name, or whose name Postgres reserves,
  get the name of the object they sit in in front (`delivered_location`,
  `standardized_location`, `delivered_vertical_position_offset`).
- Its type follows the field's decode: text, codes and BRO's partial dates and
  times are `text` (so `onbekend` and `2004` keep their meaning), numbers are
  `float` or `integer`. The types are no database's: `postgres/ddl.py` maps them.
- A location is three columns, `_x`, `_y` and `_epsg`, as in the object schema:
  every database can hold those, and the table names them a point (`points`), so
  a database with geometry can make one. Each keeps the CRS its document gives.
  The key's types are stated too: `object_hash` is `char(64)`, a fixed length
  that every database can key on, and each index is an `integer`.
- A choice (`bro:choice`: GMW's survey is a CPT or a borehole research) holds one
  value with alternatives: exactly one of its columns is set, or at most one when
  it can be absent. So a choice that can be absent is part of its table (an
  operator: a KvK or a European company number), not a table of its own.
- A field whose schema does not allow null is `not null`, unless it sits in an
  optional object that is part of its table; an absent object with a table of
  its own has no row, so its table needs no exception.
  The schema's description and unit become the column's comment.

The choices (`tables/input/choices/<type>.json`) are ours, what the schema cannot
decide: the root table, objects that are part of their table (`inline`) or a
table of their own (`table`) against the rule, objects kept apart (`separate`),
tables and columns to rename, and fields to leave out with the reason.

A path names a field in the object: the names of the fields from the object
down, joined by `/` (`conePenetrometerSurvey/trajectory/finalDepth`). Not by
`.`, which an XML name can hold (`fraction0to0.2um`) and `/` cannot.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from dataclasses import asdict, dataclass, field

from .paths import CHOICES, object_schema

OBJECT_HASH = "object_hash"
"""The first column of every key."""
OBJECT_HASH_TYPE = "char(64)"
"""SHA-256 as 64 hexadecimal digits. A fixed length, because some databases
(MySQL, Oracle) cannot key on text of any length."""
INDEX_TYPE = "integer"
LEAF_DEFS = {"Coded", "Location", "VoidReason", "Measure"}
TYPES = {
    "text": "text",
    "code": "text",
    "elementName": "text",
    "date": "text",
    "boolean": "boolean",
    "quantity": "float",
    "number": "float",
    "integer": "integer",
}
CSV_TYPES = {"number": "float", "integer": "integer"}
NAME = re.compile(r"[a-z][a-z0-9_]*")
"""A table or column name that every database takes without quotes."""


def join(*parts: str) -> str:
    """The path of the fields `parts`, leaving out empty ones (the root)."""
    return "/".join(p for p in parts if p)


@dataclass
class Column:
    name: str
    type: str
    field: str
    description: str = ""
    unit: str = ""
    """The unit the schema fixes for every value (`bro:unit`)."""
    code_list: str = ""
    """The code list the schema fixes for every code (its `codeSpace`)."""
    nullable: bool = True


@dataclass
class OneOf:
    """Columns that hold alternatives of one value, such as a date or the reason
    it is missing: at most one is set, or exactly one when the value is required."""

    columns: list[str]
    required: bool


@dataclass
class Point:
    """Columns that together are one location: a database with geometry can make
    a point `name` of them, in the CRS of its `epsg` (`EPSG:28992`)."""

    name: str
    x: str
    y: str
    epsg: str


@dataclass
class Place:
    """Where the object of a table occurs: at `at` below the object of a row of
    `parent` (the root table: at "" with no parent). `parent_key` are the table's
    columns that point to that row."""

    at: str
    parent: str | None = None
    parent_key: list[str] = field(default_factory=list)


@dataclass
class Table:
    name: str
    places: list[Place]
    key: list[str]
    """`object_hash`, then the index of each list the table lies in, outermost first:
    a row of an electrode is (object_hash, monitoring_tube_index, geo_ohm_cable_index,
    electrode_index). A table of an object held once per row of its parent has
    its parent's key."""
    index: str | None = None
    """The table's own index: its position in the list it is, counting from 1 in
    each row of its parent; for a shared table, in the document. None for an
    object held once per row of its parent."""
    description: str = ""
    columns: list[Column] = field(default_factory=list)
    one_of: list[OneOf] = field(default_factory=list)
    points: list[Point] = field(default_factory=list)

    @property
    def shared(self) -> bool:
        """The same object in several places: each row points to one of them."""
        return len(self.places) > 1

    @property
    def parent_columns(self) -> list[str]:
        """The columns of a shared table that point to its parents' rows, each
        once; null where they do not apply."""
        return list(
            dict.fromkeys(
                n
                for place in self.places
                for n in place.parent_key
                if n not in self.key
            )
        )

    def place_condition(self, place: Place) -> str:
        """SQL that holds when a row of a shared table lies in `place`: its own
        pointer columns are set and the others are null."""
        own = [n for n in place.parent_key if n not in self.key]
        others = [n for n in self.parent_columns if n not in own]
        return " and ".join(
            [f"{n} is not null" for n in own] + [f"{n} is null" for n in others]
        )


@dataclass
class RelationalSchema:
    type: str
    object_hash_type: str
    """The type of `object_hash`, the first column of every key."""
    index_type: str
    """The type of every index in a key, and of a shared table's pointers."""
    source: dict
    tables: list[Table]
    omitted: dict[str, str]

    def to_json(self) -> dict:
        return asdict(self)

    def table(self, name: str) -> Table:
        return next(t for t in self.tables if t.name == name)

    def paths(self, table: Table) -> list[str]:
        """Every path in the document where the object of a table occurs."""
        return [
            join(above, place.at)
            for place in table.places
            for above in (
                self.paths(self.table(place.parent)) if place.parent else [""]
            )
        ]

    def cells(self) -> dict[str, tuple[str, str]]:
        """The (table, column) that holds each value path of the document."""
        return {
            join(path, column.field): (table.name, column.name)
            for table in self.tables
            for path in self.paths(table)
            for column in table.columns
        }


# Words Postgres does not take as a bare column or table name (pg_get_keywords(),
# categories R and T, PostgreSQL 18).
RESERVED = {
    "all",
    "analyse",
    "analyze",
    "and",
    "any",
    "array",
    "as",
    "asc",
    "asymmetric",
    "authorization",
    "binary",
    "both",
    "case",
    "cast",
    "check",
    "collate",
    "collation",
    "column",
    "concurrently",
    "constraint",
    "create",
    "cross",
    "current_catalog",
    "current_date",
    "current_role",
    "current_schema",
    "current_time",
    "current_timestamp",
    "current_user",
    "default",
    "deferrable",
    "desc",
    "distinct",
    "do",
    "else",
    "end",
    "except",
    "false",
    "fetch",
    "for",
    "foreign",
    "freeze",
    "from",
    "full",
    "grant",
    "group",
    "having",
    "ilike",
    "in",
    "initially",
    "inner",
    "intersect",
    "into",
    "is",
    "isnull",
    "join",
    "lateral",
    "leading",
    "left",
    "like",
    "limit",
    "localtime",
    "localtimestamp",
    "natural",
    "not",
    "notnull",
    "null",
    "offset",
    "on",
    "only",
    "or",
    "order",
    "outer",
    "overlaps",
    "placing",
    "primary",
    "references",
    "returning",
    "right",
    "select",
    "session_user",
    "similar",
    "some",
    "symmetric",
    "system_user",
    "table",
    "tablesample",
    "then",
    "to",
    "trailing",
    "true",
    "union",
    "unique",
    "user",
    "using",
    "variadic",
    "verbose",
    "when",
    "where",
    "window",
    "with",
}
MAX_NAME = 63


def snake(name: str) -> str:
    """`porePressureU1Before` → `pore_pressure_u1_before`, `inclinationEW` →
    `inclination_ew`: split before a capital, never before a digit. Any other
    character is an underscore: `fraction0to0.2um` → `fraction0to0_2um`."""
    name = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", name)
    name = re.sub(r"(?<=[A-Z])(?=[A-Z][a-z])", "_", name).lower()
    return re.sub(r"[^a-z0-9_]", "_", name)


def check_name(name: str, where: str) -> None:
    if not NAME.fullmatch(name):
        raise ValueError(
            f"{where}: {name} is not a name every database takes; rename it in "
            "the choices (lower case letters, digits and _, starting with a letter)"
        )
    if name in RESERVED:
        raise ValueError(
            f"{where}: {name} is reserved in Postgres; rename it in the choices"
        )
    if len(name) > MAX_NAME:
        raise ValueError(
            f"{where}: {name} is longer than {MAX_NAME} characters, the most every database takes; rename it in the choices"
        )


class Walk:
    """The object schema walked into tables."""

    def __init__(self, name: str, schema: dict, choices: dict):
        self.name = name
        self.defs = schema.get("$defs", {})
        self.choices = choices
        self.omit: dict[str, str] = choices.get("omit", {})
        self.inline: dict[str, str] = choices.get("inline", {})
        self.own_table: dict[str, str] = choices.get("table", {})
        self.separate: dict[str, str] = choices.get("separate", {})
        self.tables: list[Table] = []
        self.omitted: dict[str, str] = {}
        # per column: the path of its field, and the object it sits in within
        # its table (None at the table's own level), for naming it at the end
        self.sources: dict[int, tuple[str, str | None]] = {}
        self.objects: set[str] = set()
        # per table: the path of its object where it was first met, which its
        # columns' fields and its places below it are relative to
        self.base: dict[int, str] = {}
        self.many: dict[int, bool] = {}
        self.listed: dict[int, bool] = {}
        self.placements: dict[int, list[tuple[str, Table | None]]] = {}
        self.repeated = self.repeated_objects(schema)
        self.shared: dict[tuple, Table] = {}
        # (table, its columns, required) of each value with alternatives
        self.alternatives: list[tuple[Table, list[Column], bool]] = []
        # the columns of a choice's alternatives, by id
        self.chosen: set[int] = set()
        # the columns that are a location, until `locate` makes each three
        self.locations: list[Column] = []
        # the tables of a list of values, by id
        self.values: set[int] = set()

    def resolve(self, node: dict) -> dict:
        while "$ref" in node:
            ref = node["$ref"].rsplit("/", 1)[-1]
            if ref in LEAF_DEFS:
                return {"leaf": ref}
            node = self.defs[ref]
        for alternative in node.get("anyOf", []):
            resolved = self.resolve(alternative)
            if "properties" in resolved or "items" in resolved:
                return resolved
        return node

    def kind(self, raw: dict) -> tuple[str, dict]:
        """`csv`, `list` (of objects), `values` (a list of values), `object` or
        `leaf`, with the resolved schema."""
        if "bro:decoder" in raw:
            return "csv", raw
        resolved = self.resolve(raw)
        if isinstance(resolved.get("items"), dict):
            item = self.resolve(resolved["items"])
            return ("list", item) if "properties" in item else ("values", item)
        if "properties" in resolved:
            return "object", resolved
        return "leaf", raw

    def wrapped(self, node: dict) -> tuple[str, dict] | None:
        """The one value an object wraps, if that is all it holds."""
        properties = list(node["properties"].items())
        if len(properties) == 1 and self.kind(properties[0][1])[0] == "leaf":
            return properties[0]
        return None

    def shape(self, raw: dict) -> tuple:
        """What a field holds, whatever its own name and how often it occurs: two
        objects with the same shape hold the same fields, alike."""
        kind, resolved = self.kind(raw)
        if kind == "csv":
            return ("csv", tuple(raw["bro:decoder"]["columns"]))
        if kind in ("list", "object"):
            return (
                kind,
                tuple(
                    (name, nullable(field), self.shape(field))
                    for name, field in resolved["properties"].items()
                ),
            )
        if kind == "values":
            return ("values", self.shape(self.resolve(raw)["items"]))
        code_space = raw.get("properties", {}).get("codeSpace", {}).get("const")
        return ("leaf", raw.get("bro:decode"), code_space)

    def same(self, name: str, raw: dict) -> tuple:
        """What makes objects in different places the same object: the same name
        and XSD type (`bro:type`), or for a CSV block the same SWE record. For an
        anonymous type, the same name and shape."""
        kind, resolved = self.kind(raw)
        if kind == "csv":
            return (name, raw["bro:decoder"]["record"]["href"])
        if "bro:type" in resolved:
            return (name, resolved["bro:type"])
        return (name, self.shape(raw))

    def repeated_objects(self, schema: dict) -> set[tuple]:
        """Every object (see `same`) that occurs in several places and is a table in
        at least one: it gets one table for all of them."""
        places: dict[tuple, list[tuple[str, bool]]] = {}

        def visit(node: dict, at: str) -> None:
            for name, raw in node["properties"].items():
                path = join(at, name)
                if path in self.omit:
                    continue
                kind, resolved = self.kind(raw)
                if kind == "object" and self.wrapped(resolved):
                    continue
                if kind in ("csv", "list", "object"):
                    gets_table = kind != "object" or self.has_own_table(path, raw)
                    places.setdefault(self.same(name, raw), []).append(
                        (path, gets_table)
                    )
                if kind in ("list", "object"):
                    visit(resolved, path)

        visit(schema, "")
        kept_apart = {
            same
            for same, found in places.items()
            for path, _ in found
            if path in self.separate
        }
        self.separable = {path for found in places.values() for path, _ in found}
        return {
            same
            for same, found in places.items()
            if len(found) > 1
            and any(gets_table for _, gets_table in found)
            and same not in kept_apart
        }

    def table(
        self,
        path: str,
        many: bool,
        parent: Table | None,
        description: str,
        listed: bool = False,
        shared: bool = False,
    ) -> Table:
        """A new table for the object at `path`, named and keyed after the walk.
        `many`: it can have several rows per document; `listed`: it is a list or a
        CSV block, so it has an index of its own; a shared table has one too, once
        it has met its several places."""
        table = Table(name="", places=[], key=[], description=description)
        self.base[id(table)] = path
        self.many[id(table)] = many
        self.listed[id(table)] = listed
        self.placements[id(table)] = []
        self.tables.append(table)
        self.place(table, path, parent, shared)
        return table

    def place(
        self, table: Table, path: str, parent: Table | None, shared: bool
    ) -> None:
        """One more place of a table's object: in a row of `parent`."""
        if parent is None:
            self.placements[id(table)].append(("", None))
            return
        if shared and not self.many[id(parent)]:
            raise ValueError(
                f"{self.name}: {path} occurs in several places, one of them in "
                f"{self.base[id(parent)] or 'the root'}, which has one row per "
                "document and no index to point to; keep it apart with "
                "`separate` in the choices"
            )
        if any(p is parent for _, p in self.placements[id(table)]):
            raise ValueError(
                f"{self.name}: {path} occurs twice in one table; keep it apart "
                "with `separate` in the choices"
            )
        at = path.removeprefix(self.base[id(parent)]).strip("/")
        self.placements[id(table)].append((at, parent))

    def name_tables(self) -> None:
        """Each table is named after its object. Names that clash, or that Postgres
        reserves, get one more part of their path in front, again until none do:
        GMW's `survey` and `event_data_survey`. The choices name a table outright."""
        renames = self.choices.get("tables", {})
        fixed = {}
        for table in self.tables:
            path = self.base[id(table)]
            if not path:
                fixed[id(table)] = self.choices["root"]
            elif path in renames:
                fixed[id(table)] = renames[path]
        parts = {
            id(t): self.base[id(t)].split("/")
            for t in self.tables
            if id(t) not in fixed
        }
        used = dict.fromkeys(parts, 1)
        while True:
            names = {
                **fixed,
                **{i: "_".join(snake(p) for p in parts[i][-used[i] :]) for i in parts},
            }
            uses = Counter(names.values())
            clashing = [i for i in parts if uses[names[i]] > 1 or names[i] in RESERVED]
            growing = [i for i in clashing if used[i] < len(parts[i])]
            if not growing:
                break
            for i in growing:
                used[i] += 1
        for table in self.tables:
            table.name = names[id(table)]
            check_name(table.name, self.name)
        repeated = [n for n, count in Counter(names.values()).items() if count > 1]
        if repeated:
            raise ValueError(
                f"{self.name}: two tables named {repeated[0]}; rename one in the choices"
            )

    def key_tables(self) -> None:
        """Places with their parents' names, and the keys (see `Table.key`). A
        shared table points to each parent by the parent's key; where two parents
        have the same key, its last column gets the parent's name in front, unless
        it is that parent's own index (BHR-G's `shell_fraction_soil_index`)."""
        for table in self.tables:
            placements = self.placements[id(table)]
            parents = [parent for _, parent in placements]
            if parents == [None]:
                table.key = [OBJECT_HASH]
                table.places = [Place(at="")]
                continue
            if len(placements) == 1:
                ((at, parent),) = placements
                # a list of values: after its one column, as its table's name
                # can be long (`water_content_determination_removed_material`)
                own = table.columns[0].name if id(table) in self.values else table.name
                table.index = f"{own}_index" if self.listed[id(table)] else None
                table.key = parent.key + ([table.index] if table.index else [])
                table.places = [Place(at, parent.name, list(parent.key))]
                continue
            table.index = f"{table.name}_index"
            table.key = [OBJECT_HASH, table.index]
            keys = [tuple(parent.key) for parent in parents]
            table.places = []
            for at, parent in placements:
                *outer, last = parent.key
                if keys.count(tuple(parent.key)) > 1 and last != parent.index:
                    last = f"{parent.name}_{last}"
                table.places.append(Place(at, parent.name, [*outer, last]))
        for table in self.tables:
            for name in table.key + table.parent_columns:
                check_name(name, f"{self.name}: {table.name}")
            values = {c.name for c in table.columns}
            if clash := values & set(table.key + table.parent_columns):
                raise ValueError(
                    f"{self.name}: {table.name}.{min(clash)} is both a key "
                    "and a value; rename the value in the choices"
                )

    def column(
        self,
        table: Table,
        path: str,
        name: str,
        leaf: dict,
        required: bool,
        inside: str | None = None,
    ) -> None:
        """The columns of one value. Most values are one column. A measure is its
        number and `_uom`, a code whose code list the schema leaves open its code
        and `_code_space`, and a date that can be void its date and
        `_void_reason`: what the schema fixes is the column's metadata instead."""
        field_of = path.removeprefix(self.base[id(table)]).strip("/")

        def add(name, kind, field_, nullable, **metadata) -> Column:
            column = Column(name=name, type=kind, field=field_, nullable=nullable)
            for key, value in metadata.items():
                setattr(column, key, value)
            table.columns.append(column)
            self.sources[id(column)] = (path, inside)
            return column

        if "csv" in leaf:
            cell = leaf["csv"]
            types = cell["type"] if isinstance(cell["type"], list) else [cell["type"]]
            kind = CSV_TYPES.get(next(t for t in types if t != "null"), "text")
            add(
                name,
                kind,
                field_of,
                not required,
                unit=cell.get("bro:unit", ""),
                description=cell.get("description", ""),
            )
            return
        decode = leaf.get("bro:decode", "text")
        description = leaf.get("description", "")
        if decode == "measure":
            add(
                name,
                "float",
                join(field_of, "value"),
                not required,
                description=description,
            )
            add(f"{name}_uom", "text", join(field_of, "uom"), not required)
            return
        if decode == "code":
            code_list = fixed_code_list(leaf)
            add(
                name,
                "text",
                field_of,
                not required,
                code_list=code_list,
                description=description,
            )
            if not code_list:
                add(
                    f"{name}_code_space",
                    "text",
                    join(field_of, "codeSpace"),
                    not required,
                )
            return
        if decode == "date" and "bro:voidReason" in leaf:
            date = add(name, "text", field_of, True, description=description)
            reason = add(
                f"{name}_void_reason", "text", join(field_of, "voidReason"), True
            )
            self.alternatives.append((table, [date, reason], required))
            return
        if decode == "gmlLocation":
            # one column while the columns are named, three after (`locate`)
            self.locations.append(
                add(name, "location", field_of, not required, description=description)
            )
            return
        add(
            name,
            TYPES[decode],
            field_of,
            not required,
            unit=leaf.get("bro:unit", ""),
            description=description,
        )

    def name_columns(self, table: Table) -> None:
        """Columns that would share a name, that are an alternative of a choice
        part of the table, whose name Postgres reserves, or that are a BRO-ID other
        than the document's own, get the name of their object in front; then the
        choices rename."""
        uses = Counter(c.name for c in table.columns)
        renames = self.choices.get("columns", {})
        for column in table.columns:
            path, inside = self.sources[id(column)]
            # a choice's alternatives say what they are only with the choice's
            # name: `analysis_operator_chamber_of_commerce_number`
            chosen = id(column) in self.chosen
            if (uses[column.name] > 1 or chosen) and inside is not None:
                column.name = in_front(snake(inside), column.name)
            # a name Postgres reserves: the object it sits in in front
            # (`delivered_vertical_position_offset`)
            owner = inside or self.base[id(table)].rsplit(".", 1)[-1]
            if column.name in RESERVED and owner:
                column.name = in_front(snake(owner), column.name)
            column.name = renames.get(path, column.name)
            check_name(column.name, f"{self.name}: {table.name}")
        repeated = [
            n
            for n, count in Counter(c.name for c in table.columns).items()
            if count > 1
        ]
        if repeated:
            raise ValueError(
                f"{self.name}: two columns {table.name}.{repeated[0]}; rename one in the choices"
            )

    def has_own_table(self, path: str, raw: dict) -> bool:
        """An object that can be absent is a table; one held once is part of its
        table, and so is a choice that can be absent: it is there when one of its
        alternatives is. The choices turn that round, never to what the rule
        already says."""
        rule = nullable(raw) and not self.resolve(raw).get("bro:choice")
        if path in self.inline:
            if not rule:
                raise ValueError(f"{self.name}: {path} is part of its table already")
            return False
        if path in self.own_table:
            if rule:
                raise ValueError(f"{self.name}: {path} is a table already")
            return True
        return rule

    def choose(
        self, node: dict, path: str, table: Table, start: int, required: bool
    ) -> None:
        """A choice (`bro:choice`): the columns its alternatives became, from
        `start` in `table`, hold one value with alternatives."""
        if not node.get("bro:choice"):
            return
        columns = []
        for name in node["properties"]:
            at = join(path, name)
            if at in self.omit:
                continue
            found = [
                c
                for c in table.columns[start:]
                if (source := self.sources[id(c)][0]) == at
                or source.startswith(f"{at}/")
            ]
            if len(found) != 1:
                raise ValueError(
                    f"{self.name}: the alternative {at} is {len(found)} columns, not one"
                )
            columns += found
        self.chosen |= {id(c) for c in columns}
        if len(columns) > 1:
            self.alternatives.append((table, columns, required))

    def table_for(
        self, name: str, raw: dict, path: str, parent: Table, listed: bool
    ) -> Table | None:
        """The table for a list, a CSV block or an object with a table of its own;
        None when a shared table already holds it, from an earlier place."""
        same = self.same(name, raw)
        description = raw.get("description", "")
        if same not in self.repeated:
            many = listed or self.many[id(parent)]
            return self.table(path, many, parent, description, listed)
        if same in self.shared:
            self.place(self.shared[same], path, parent, shared=True)
            return None
        table = self.table(path, True, parent, description, listed, shared=True)
        self.shared[same] = table
        return table

    def walk(
        self,
        node: dict,
        at: str,
        table: Table,
        optional: bool = False,
        inside: str | None = None,
    ) -> None:
        """The fields of `node` into `table`. `optional`: `node` is an object that
        can be absent and is part of `table`; `inside`: the name of that object."""
        for name, raw in node["properties"].items():
            path = join(at, name)
            if path in self.omit:
                self.omitted[path] = self.omit[path]
                continue
            kind, resolved = self.kind(raw)
            if kind == "csv":
                rows = self.table_for(name, raw, path, table, True)
                if rows is None:
                    continue
                cells = self.resolve(raw["items"])["properties"]
                for column in raw["bro:decoder"]["columns"]:
                    self.column(
                        rows,
                        join(path, column),
                        snake(column),
                        {"csv": cells[column]},
                        required=not nullable(cells[column]),
                    )
            elif kind == "list":
                if items := self.table_for(name, raw, path, table, True):
                    start = len(items.columns)
                    self.walk(resolved, path, items)
                    self.choose(resolved, path, items, start, True)
            elif kind == "values":
                # a table of the values, one per row: its codes, or its values. A
                # value that is not there is no item, so the column is not null.
                if values := self.table_for(name, raw, path, table, True):
                    self.values.add(id(values))
                    self.column(
                        values, path, snake(name), self.resolve(raw)["items"], True
                    )
            elif kind == "object" and (inner := self.wrapped(resolved)):
                leaf_name, leaf = inner
                self.column(
                    table,
                    join(path, leaf_name),
                    snake(name),
                    leaf,
                    not optional and not nullable(raw) and not nullable(leaf),
                    inside,
                )
            elif kind == "object":
                self.objects.add(path)
                if self.same(name, raw) in self.repeated or self.has_own_table(
                    path, raw
                ):
                    if child := self.table_for(name, raw, path, table, False):
                        start = len(child.columns)
                        self.walk(resolved, path, child)
                        self.choose(resolved, path, child, start, True)
                else:
                    start = len(table.columns)
                    self.walk(resolved, path, table, optional or nullable(raw), name)
                    required = not optional and not nullable(raw)
                    self.choose(resolved, path, table, start, required)
            else:
                self.column(
                    table,
                    path,
                    snake(name),
                    raw,
                    not optional and not nullable(raw),
                    inside,
                )

    def locate(self, table: Table) -> None:
        """Each location column, named now, as its three columns: `_x`, `_y` and
        `_epsg`, which the table names a point. The column itself becomes `_x`, so
        a choice of alternatives that holds it holds the location's `_x`."""
        for column in [c for c in table.columns if c.type == "location"]:
            name, location = column.name, column.field
            at = table.columns.index(column)
            column.name, column.type = f"{name}_x", "float"
            column.field = join(location, "x")
            rest = [
                Column(
                    name=f"{name}_{part}",
                    type=kind,
                    field=join(location, part),
                    nullable=column.nullable,
                )
                for part, kind in (("y", "float"), ("epsg", "text"))
            ]
            table.columns[at + 1 : at + 1] = rest
            table.points.append(Point(name, *(c.name for c in [column, *rest])))
            where = f"{self.name}: {table.name}"
            for new in [column, *rest]:
                check_name(new.name, where)
        names = Counter(c.name for c in table.columns)
        names.update(p.name for p in table.points)
        if repeated := [n for n, count in names.items() if count > 1]:
            raise ValueError(
                f"{self.name}: {table.name}.{repeated[0]} is both a column and a "
                "point, or two of them; rename one in the choices"
            )


def in_front(prefix: str, name: str) -> str:
    """`name` with `prefix` in front, unless the prefix ends with it already:
    `delivered_location`, not `delivered_location_location`."""
    return prefix if prefix.endswith(name) else f"{prefix}_{name}"


def fixed_code_list(raw: dict) -> str:
    """The code list the schema fixes for a code (its const codeSpace), or ""."""
    for node in [raw, *raw.get("anyOf", [])]:
        code_space = node.get("properties", {}).get("codeSpace", {})
        if "const" in code_space:
            return code_space["const"]
    return ""


def nullable(raw: dict) -> bool:
    """The field's schema allows null."""
    types = raw.get("type")
    if types == "null" or (isinstance(types, list) and "null" in types):
        return True
    return any(nullable(alternative) for alternative in raw.get("anyOf", []))


def relational_schema_of(name: str, schema: dict, choices: dict) -> RelationalSchema:
    """The relational schema of a BRO type from its object schema and our choices."""
    walk = Walk(name, schema, choices)
    root = walk.table("", False, None, schema.get("description", ""))
    walk.walk(schema, "", root)
    walk.name_tables()
    for table in walk.tables:
        walk.name_columns(table)
        walk.locate(table)
    for table, columns, required in walk.alternatives:
        table.one_of.append(OneOf([c.name for c in columns], required))
    walk.tables = parents_first(walk)
    walk.key_tables()
    stale = set(walk.omit) - set(walk.omitted)
    known = set(walk.base.values()) | {path for path, _ in walk.sources.values()}
    stale |= {
        p
        for p in [
            *choices.get("tables", {}),
            *choices.get("columns", {}),
        ]
        if p not in known
    }
    stale |= {p for p in [*walk.inline, *walk.own_table] if p not in walk.objects}
    stale |= {p for p in walk.separate if p not in walk.separable}
    if stale:
        raise ValueError(f"{name}: a choice matches no field: {sorted(stale)}")
    return RelationalSchema(
        type=name,
        object_hash_type=OBJECT_HASH_TYPE,
        index_type=INDEX_TYPE,
        source={"objectSchema": schema.get("bro:source", {})},
        tables=walk.tables,
        omitted=walk.omitted,
    )


def parents_first(walk: Walk) -> list[Table]:
    """The tables in walk order, except that each comes after every table it lies
    in: a shared table can be met before one of its later parents, and its key
    needs theirs."""
    ordered: list[Table] = []
    waiting = list(walk.tables)
    while waiting:
        ready = next(
            t
            for t in waiting
            if all(
                parent is None or any(parent is o for o in ordered)
                for _, parent in walk.placements[id(t)]
            )
        )
        waiting.remove(ready)
        ordered.append(ready)
    return ordered


def build(name: str) -> RelationalSchema:
    choices = json.loads((CHOICES / f"{name}.json").read_text(encoding="utf-8"))
    return relational_schema_of(name, object_schema(name), choices)

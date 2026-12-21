"""The relational schema of a BRO type, read from its object schema alone.

- The registration object is a table, and so is each list of objects and each
  CSV block.
- An object held once (1..1) is part of the table it sits in: its fields are
  columns there. An object that can be absent (0..1) is a table of its own, so an
  absent object is told apart from one whose fields are all empty. The choices
  can turn either way round, with the reason.
- An object that only wraps one value (GML's `phenomenonTime/timePosition`) is
  that value: a column named after the object.
- A list of values (BHR-GT's `boringProcedure`: codes) is one column with a list, in
  document order. It is empty when the document has none.
- A row is keyed by the `object_hash` of the object it comes from
  (`bro_xml_parser/object_hash.py`) and its position in each list it lies in, counting from 1
  within its parent's row: an electrode is (object_hash, monitoring_tube_index,
  geo_ohm_cable_index, electrode_index). A table of an object held once per row of
  its parent has its parent's key. The key of the parent is the start of the key,
  and the foreign key. A BRO-ID is an ordinary column: it can be missing, and the
  versions of a BRO entry share it.
- An object that occurs in several places with the same name and XSD type
  (`bedrock:type`), and is a table in at least one of them, is one table for all of
  them (BHR-G's `soil`, in a layer, a layer component and a thin stratum). It is
  numbered in the document (`soil_index`), and each row points to the one row it
  lies in by that row's key, the other pointers null. The choices can keep such
  an object apart (`separate`).
- A table is named after its object, a column after its field, in snake_case,
  with any other character an underscore (BHR-G's `fraction0to0.2um` is
  `fraction0to0_2um`). Table names that clash each get one more part of
  their path in front until none do (GMW's `survey` and `event_data_survey`).
  Then each gets the BRO type in front, as types share names: `cpt_dissipation_test`. The
  table of the registration object is the type itself: `cpt`. An index leaves the
  type out: `dissipation_test_index`.
  Columns of one table that would share a name, or whose name a database reserves (`reserved.py`),
  get the name of the object they sit in in front (`delivered_location`,
  `standardized_location`, `delivered_vertical_position_offset`).
- Its type follows the field's decode: text, codes and BRO's partial dates and
  times are `string` (so `onbekend` and `2004` keep their meaning), numbers are
  `float64` or `int32`. The types are Arrow's: `sql/generator.py` has
  the type of each database.
- A location is three columns, `_x`, `_y` and `_epsg`, as in the object schema:
  every database can hold those, and the table names them a point (`points`), so
  a database with geometry can make one. Each keeps the CRS its document gives. When
  the object schema fixes the CRS (`standardizedLocation`), the point has it too.
- The columns of the keys come first: `object_hash` is a `string` of 64
  characters, and each index is an `int32`.
- The tables that all BRO types share (`shared_tables.py`) take the location and the registration
  history. The main table points to them.
- A choice (`bedrock:choice`: GMW's survey is a CPT or a borehole research) holds one
  value with alternatives: exactly one of its columns is set, or at most one when
  it can be absent. So a choice that can be absent is part of its table (an
  operator: a KvK or a European company number), not a table of its own.
- A field whose schema does not allow null is `not null`, unless it sits in an
  optional object that is part of its table; an absent object with a table of
  its own has no row, so its table needs no exception.
  The schema's description and unit become the column's comment.

The choices (`schemagen/input/<type>-table-choices.json`) are ours, what the schema cannot
decide: objects that are part of their table (`inline`) or a
table of their own (`table`) against the rule, objects kept apart (`separate`),
tables and columns to rename, fields to leave out with the reason, and the fields that
fill a shared table when they are not the usual ones (`shared`).
A path in the choices names a field by the names of the fields from the object down,
joined by `/` (`conePenetrometerSurvey/trajectory/finalDepth`). Not by `.`, which an
XML name can hold (`fraction0to0.2um`) and `/` cannot.
"""

from __future__ import annotations

import json
import re
from collections import Counter

from ..paths import INPUT, OBJECT_SCHEMA_SUFFIX, SCHEMAS, TABLE_CHOICES_SUFFIX
from .model import (
    OBJECT_HASH,
    Choice,
    Column,
    ForeignKey,
    Point,
    References,
    RelationalSchema,
    Table,
)
from .reserved import RESERVED
from .shared_tables import SharedTables

LEAF_DEFS = {"Coded", "Location", "VoidReason", "Measure"}
TYPES = {
    "text": "string",
    "code": "string",
    "elementName": "string",
    "date": "string",
    "boolean": "bool",
    "quantity": "float64",
    "number": "float64",
    "integer": "int32",
}
CSV_TYPES = {"number": "float64", "integer": "int32"}
NAME = re.compile(r"[a-z][a-z0-9_]*")
"""A table or column name that every database takes without quotes."""


MAX_NAME = 63


def join(*parts: str) -> str:
    """The path of the fields `parts`, leaving out empty ones (the root)."""
    return "/".join(p for p in parts if p)


def object_path(path: str) -> str:
    """A path as the relational schema writes it: with a `/` in front."""
    return f"/{path}" if path else ""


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
            f"{where}: {name} is reserved in a database; rename it in the choices"
        )
    if len(name) > MAX_NAME:
        raise ValueError(
            f"{where}: {name} is longer than {MAX_NAME} characters, the most every database takes; rename it in the choices"
        )


class Walk:
    """The object schema walked into tables."""

    def __init__(self, name: str, schema: dict, choices: dict):
        self.name = name
        self.for_shared_tables = SharedTables(name, choices.get("shared", {}))
        # their values, as one table until they are divided over the shared tables
        self.shared_values = Table(name="shared")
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
        self.base: dict[int, str] = {id(self.shared_values): ""}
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
        # the CRS of a location, by the column's id, if the schema fixes it
        self.crs: dict[int, str] = {}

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
        if "bedrock:decoder" in raw:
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
            return ("csv", tuple(raw["bedrock:decoder"]["columns"]))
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
        return ("leaf", raw.get("bedrock:decode"), code_space)

    def same(self, name: str, raw: dict) -> tuple:
        """What makes objects in different places the same object: the same name
        and XSD type (`bedrock:type`), or for a CSV block the same SWE record. For an
        anonymous type, the same name and shape."""
        kind, resolved = self.kind(raw)
        if kind == "csv":
            return (name, raw["bedrock:decoder"]["record"]["href"])
        if "bedrock:type" in resolved:
            return (name, resolved["bedrock:type"])
        return (name, self.shape(raw))

    def repeated_objects(self, schema: dict) -> set[tuple]:
        """Every object (see `same`) that occurs in several places and is a table in
        at least one: it gets one table for all of them."""
        places: dict[tuple, list[tuple[str, bool]]] = {}

        def visit(node: dict, at: str) -> None:
            for name, raw in node["properties"].items():
                path = join(at, name)
                if path in self.omit or self.all_shared(path, raw):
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
        table = Table(name="", description=description)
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
        """Each table is named after its object. Names that clash get one more part of
        their path in front, again until none do: GMW's `survey` and
        `event_data_survey`. The choices name a table outright. The BRO type comes in
        front later (`put_type_in_front`)."""
        renames = self.choices.get("tables", {})
        fixed = {}
        for table in self.tables:
            path = self.base[id(table)]
            if not path:
                fixed[id(table)] = self.name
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
            clashing = [i for i in parts if uses[names[i]] > 1]
            growing = [i for i in clashing if used[i] < len(parts[i])]
            if not growing:
                break
            for i in growing:
                used[i] += 1
        for table in self.tables:
            table.name = names[id(table)]
        repeated = [n for n, count in Counter(names.values()).items() if count > 1]
        if repeated:
            raise ValueError(
                f"{self.name}: two tables named {repeated[0]}; rename one in the choices"
            )

    def put_type_in_front(self) -> None:
        """The BRO type in front of each table's name: `cpt_dissipation_test`."""
        names = {
            table.name: f"{self.name}_{table.name}" if table.foreign_keys else self.name
            for table in self.tables
        }
        for table in self.tables:
            table.name = names[table.name]
            check_name(table.name, self.name)
            for foreign_key in table.foreign_keys:
                foreign_key.references.table = names[foreign_key.references.table]

    def key_tables(self) -> None:
        """The keys (see `Table.primary_key`), and the columns of the keys. A shared table points to each parent by the parent's key; where two parents
        have the same key, its last column gets the parent's name in front, unless
        it is that parent's own index (BHR-G's `shell_fraction_soil_index`)."""
        for table in self.tables:
            placements = self.placements[id(table)]
            parents = [parent for _, parent in placements]
            if parents == [None]:
                table.primary_key = [OBJECT_HASH]
                continue
            if len(placements) == 1:
                ((at, parent),) = placements
                index = [f"{table.name}_index"] if self.listed[id(table)] else []
                table.primary_key = parent.primary_key + index
                table.object_path = object_path(at)
                table.foreign_keys = [foreign_key(parent.primary_key, parent)]
                continue
            table.primary_key = [OBJECT_HASH, f"{table.name}_index"]
            keys = [tuple(parent.primary_key) for parent in parents]
            for at, parent in placements:
                *outer, last = parent.primary_key
                if keys.count((*outer, last)) > 1 and last != parent.index:
                    last = f"{parent.name}_{last}"
                table.foreign_keys.append(
                    foreign_key([*outer, last], parent, object_path(at))
                )
        for table in self.tables:
            for name in table.primary_key + table.parent_columns:
                check_name(name, f"{self.name}: {table.name}")
            values = {c.name for c in table.columns}
            if clash := values & set(table.primary_key + table.parent_columns):
                raise ValueError(
                    f"{self.name}: {table.name}.{min(clash)} is both a key "
                    "and a value; rename the value in the choices"
                )
        for table in self.tables:
            table.columns = key_columns(table) + table.columns

    def column(
        self,
        table: Table,
        path: str,
        name: str,
        leaf: dict,
        required: bool,
        inside: str | None = None,
        listed: bool = False,
    ) -> None:
        """The columns of one value, or of a list of them (`listed`). Most values are one column. A measure is its
        number and `_uom`, a code whose code list the schema leaves open its code
        and `_code_space`, and a date that can be void its date and
        `_void_reason`: what the schema fixes is the column's metadata instead."""
        field_of = path.removeprefix(self.base[id(table)]).strip("/")

        def add(name, kind, field_, nullable, **metadata) -> Column:
            column = Column(name, kind, nullable, object_path=object_path(field_))
            for key, value in metadata.items():
                setattr(column, key, value)
            table.columns.append(column)
            self.sources[id(column)] = (path, inside)
            return column

        if "csv" in leaf:
            cell = leaf["csv"]
            types = cell["type"] if isinstance(cell["type"], list) else [cell["type"]]
            kind = CSV_TYPES.get(next(t for t in types if t != "null"), "string")
            add(
                name,
                kind,
                field_of,
                not required,
                unit=cell.get("bedrock:unit", ""),
                description=cell.get("description", ""),
            )
            return
        decode = leaf.get("bedrock:decode", "text")
        description = leaf.get("description", "")
        if listed and TYPES.get(decode) != "string":
            raise ValueError(f"{self.name}: {path} is a list of {decode} values")
        text = "list<string>" if listed else "string"
        if decode == "measure":
            add(
                name,
                "float64",
                join(field_of, "value"),
                not required,
                description=description,
            )
            add(f"{name}_uom", "string", join(field_of, "uom"), not required)
            return
        if decode == "code":
            code_list = fixed(leaf, "codeSpace")
            add(
                name,
                text,
                field_of,
                not required,
                code_list=code_list,
                description=description,
            )
            if not code_list:
                add(
                    f"{name}_code_space",
                    text,
                    join(field_of, "codeSpace"),
                    not required,
                )
            return
        if decode == "date" and "bro:voidReason" in leaf:
            date = add(name, "string", field_of, True, description=description)
            reason = add(
                f"{name}_void_reason", "string", join(field_of, "voidReason"), True
            )
            self.alternatives.append((table, [date, reason], required))
            return
        if decode == "gmlLocation":
            # one column while the columns are named, three after (`locate`)
            location = add(
                name, "location", field_of, not required, description=description
            )
            self.locations.append(location)
            self.crs[id(location)] = fixed(leaf, "epsg")
            return
        add(
            name,
            text if listed else TYPES[decode],
            field_of,
            not required,
            unit=leaf.get("bedrock:unit", ""),
            description=description,
        )

    def name_columns(self, table: Table) -> None:
        """Columns that would share a name, that are an alternative of a choice
        part of the table, whose name a database reserves, or that are a BRO-ID other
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
            # a name a database reserves: the object it sits in in front
            # (`delivered_vertical_position_offset`)
            owner = inside or self.base[id(table)].rsplit("/", 1)[-1]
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
        rule = nullable(raw) and not self.resolve(raw).get("bedrock:choice")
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
        """A choice (`bedrock:choice`): the columns its alternatives became, from
        `start` in `table`, hold one value with alternatives."""
        if not node.get("bedrock:choice"):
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
            if found[0].type == "list<string>":
                raise ValueError(
                    f"{self.name}: the alternative {at} is a list, which is never null"
                )
            columns += found
        self.chosen |= {id(c) for c in columns}
        if len(columns) > 1:
            self.alternatives.append((table, columns, required))

    def all_shared(self, path: str, raw: dict) -> bool:
        """A value that a shared table holds, or an object with only such values."""
        kind, resolved = self.kind(raw)
        if kind == "leaf":
            return self.for_shared_tables.holds(object_path(path))
        return kind == "object" and all(
            self.all_shared(join(path, name), field)
            for name, field in resolved["properties"].items()
        )

    def share(self, path: str, name: str, raw: dict) -> None:
        """The values at `path` into the shared tables."""
        kind, resolved = self.kind(raw)
        if kind == "leaf":
            self.column(self.shared_values, path, snake(name), raw, not nullable(raw))
            return
        for field_name, field in resolved["properties"].items():
            self.share(join(path, field_name), field_name, field)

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
            if self.all_shared(path, raw):
                self.share(path, name, raw)
                continue
            kind, resolved = self.kind(raw)
            if kind == "csv":
                rows = self.table_for(name, raw, path, table, True)
                if rows is None:
                    continue
                cells = self.resolve(raw["items"])["properties"]
                for column in raw["bedrock:decoder"]["columns"]:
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
                # a list without values is empty, not null
                items = self.resolve(raw)["items"]
                self.column(
                    table,
                    path,
                    snake(name),
                    {**items, "description": raw.get("description", "")},
                    not optional,
                    inside,
                    listed=True,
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
            name, location = column.name, column.object_path
            at = table.columns.index(column)
            column.name, column.type = f"{name}_x", "float64"
            column.object_path = f"{location}/x"
            rest = [
                Column(
                    name=f"{name}_{part}",
                    type=kind,
                    nullable=column.nullable,
                    object_path=f"{location}/{part}",
                )
                for part, kind in (("y", "float64"), ("epsg", "string"))
            ]
            table.columns[at + 1 : at + 1] = rest
            x, y, epsg = (c.name for c in [column, *rest])
            table.points.append(Point(name, x, y, epsg, self.crs[id(column)]))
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


def foreign_key(
    columns: list[str], parent: Table, object_path: str | None = None
) -> ForeignKey:
    references = References(parent.name, list(parent.primary_key))
    return ForeignKey(list(columns), references, object_path)


def key_columns(table: Table) -> list[Column]:
    """The columns that are only part of a key: those of the primary key and, for a
    shared table, those that point to its parents, which may be null."""
    _, *indexes = table.primary_key
    return [
        # a SHA-256 hash in hexadecimal digits
        Column(OBJECT_HASH, "string", nullable=False, min_length=64, max_length=64),
        *(Column(name, "int32", nullable=False) for name in indexes),
        *(Column(name, "int32") for name in table.parent_columns),
    ]


def in_front(prefix: str, name: str) -> str:
    """`name` with `prefix` in front, unless the prefix ends with it already:
    `delivered_location`, not `delivered_location_location`."""
    return prefix if prefix.endswith(name) else f"{prefix}_{name}"


def fixed(raw: dict, name: str) -> str:
    """What the schema fixes for the field `name` of a value, or "": the `codeSpace` of
    a code (its code list), or the `epsg` of a location."""
    for node in [raw, *raw.get("anyOf", [])]:
        field = node.get("properties", {}).get(name, {})
        if "const" in field:
            return field["const"]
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
        table.choice.append(Choice([c.name for c in columns], nullable=not required))
    walk.tables = parents_first(walk)
    walk.key_tables()
    walk.put_type_in_front()
    tables = shared_tables_of(walk, root) + walk.tables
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
        name=name,
        source=schema.get("bedrock:source", {}),
        tables=tables,
        omitted={object_path(p): reason for p, reason in walk.omitted.items()},
    )


def shared_tables_of(walk: Walk, root: Table) -> list[Table]:
    """The tables that all BRO types share, as this BRO type fills them. The main table
    points to them, so that each object has a row in them."""
    # the shared tables have names of their own, so any that differ will do here
    for number, column in enumerate(walk.shared_values.columns):
        column.name = f"value_{number}"
    walk.locate(walk.shared_values)
    tables = walk.for_shared_tables.filled(walk.shared_values, root)
    root.foreign_keys = [foreign_key(t.primary_key, t) for t in tables]
    return tables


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
    """The relational schema of a BRO type, from its object schema and choices."""
    path = INPUT / f"{name}{TABLE_CHOICES_SUFFIX}"
    choices = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    schema = json.loads(
        (SCHEMAS / f"{name}{OBJECT_SCHEMA_SUFFIX}").read_text(encoding="utf-8")
    )
    return relational_schema_of(name, schema, choices)

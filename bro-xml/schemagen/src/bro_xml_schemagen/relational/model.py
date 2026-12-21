"""The relational schema as data: what `generator.py` writes to
`schemagen/output/relational_schemas/<type>-relational-schema.json`, and what a
loader reads from there (`RelationalSchema.from_json`). Its format is
`schemagen/relational-schema.schema.json`.

A path names a field in the object: the names of the fields from the object
down, joined by `/` (`conePenetrometerSurvey/trajectory/finalDepth`). Not by
`.`, which an XML name can hold (`fraction0to0.2um`) and `/` cannot.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field

OBJECT_HASH = "object_hash"
"""The first column of every key."""
OBJECT_HASH_TYPE = "char(64)"
"""SHA-256 as 64 hexadecimal digits. A fixed length, because some databases
(MySQL, Oracle) cannot key on text of any length."""
INDEX_TYPE = "integer"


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
    """The unit the schema fixes for every value (`bedrock:unit`)."""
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

    @classmethod
    def from_json(cls, data: dict) -> RelationalSchema:
        """The relational schema that `to_json` gave `data`."""
        tables = [
            Table(
                **{
                    **table,
                    "places": [Place(**p) for p in table["places"]],
                    "columns": [Column(**c) for c in table["columns"]],
                    "one_of": [OneOf(**o) for o in table["one_of"]],
                    "points": [Point(**p) for p in table["points"]],
                }
            )
            for table in data["tables"]
        ]
        return cls(**{**data, "tables": tables})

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

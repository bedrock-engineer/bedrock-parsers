"""What makes a SQLite file of the tables a GeoPackage (OGC 1.4): its tables of
CRSs and layers, a geometry of each point, and a layer of each point per CRS.

A layer has one geometry column in one CRS, and an integer id. The tables have
neither: a table can hold two points (a delivered and a standardized location),
a point's CRS is whichever its file gives, and a row's key is its `object_hash` and
indexes. So each point is also a `POINT` column of its table, written by the loader
from its x, y and CRS, and each CRS that a point is in gets a view of the table
that is a layer: `<table>_<point>_<crs>`, its rows in that CRS, with the table's
rowid as the id (`fid`). Writing a GeoPackage needs no extension; its layers have
no spatial index (GDAL adds one: `ogrinfo x.gpkg -sql "select CreateSpatialIndex(…)"`).
"""

from __future__ import annotations

import struct

from bro_xml_schemagen.relational_schemas.model import Point, RelationalSchema
from sqlalchemy import (
    Column,
    Connection,
    DateTime,
    Double,
    ForeignKey,
    Integer,
    MetaData,
    PrimaryKeyConstraint,
    Table,
    Text,
    UniqueConstraint,
    insert,
    literal_column,
    select,
    text,
)
from sqlalchemy.schema import CreateView, DropView
from sqlalchemy.types import UserDefinedType

APPLICATION_ID = 0x47504B47
"""`GPKG`."""
USER_VERSION = 10400
"""GeoPackage 1.4."""

WKT = {
    4326: 'GEOGCS["WGS 84",DATUM["WGS_1984",SPHEROID["WGS 84",6378137,298.257223563,AUTHORITY["EPSG","7030"]],AUTHORITY["EPSG","6326"]],PRIMEM["Greenwich",0,AUTHORITY["EPSG","8901"]],UNIT["degree",0.0174532925199433,AUTHORITY["EPSG","9122"]],AUTHORITY["EPSG","4326"]]',
    4258: 'GEOGCS["ETRS89",DATUM["European_Terrestrial_Reference_System_1989",SPHEROID["GRS 1980",6378137,298.257222101,AUTHORITY["EPSG","7019"]],AUTHORITY["EPSG","6258"]],PRIMEM["Greenwich",0,AUTHORITY["EPSG","8901"]],UNIT["degree",0.0174532925199433,AUTHORITY["EPSG","9122"]],AUTHORITY["EPSG","4258"]]',
    28992: 'PROJCS["Amersfoort / RD New",GEOGCS["Amersfoort",DATUM["Amersfoort",SPHEROID["Bessel 1841",6377397.155,299.1528128,AUTHORITY["EPSG","7004"]],AUTHORITY["EPSG","6289"]],PRIMEM["Greenwich",0,AUTHORITY["EPSG","8901"]],UNIT["degree",0.0174532925199433,AUTHORITY["EPSG","9122"]],AUTHORITY["EPSG","4289"]],PROJECTION["Oblique_Stereographic"],PARAMETER["latitude_of_origin",52.1561605555556],PARAMETER["central_meridian",5.38763888888889],PARAMETER["scale_factor",0.9999079],PARAMETER["false_easting",155000],PARAMETER["false_northing",463000],UNIT["metre",1,AUTHORITY["EPSG","9001"]],AXIS["Easting",EAST],AXIS["Northing",NORTH],AUTHORITY["EPSG","28992"]]',
}  # fmt: skip
"""The definition of each CRS a BRO location can be in (`crs.json`), as PROJ gives
it (`projinfo EPSG:28992 -o WKT1_GDAL`)."""


class Geometry(UserDefinedType):
    """A GeoPackage point: its own CRS, and x, y as WKB."""

    cache_ok = True

    def get_col_spec(self, **kw) -> str:
        return "POINT"


class Tinyint(UserDefinedType):
    cache_ok = True

    def get_col_spec(self, **kw) -> str:
        return "TINYINT"


meta = MetaData()
SPATIAL_REF_SYS = Table(
    "gpkg_spatial_ref_sys",
    meta,
    Column("srs_name", Text, nullable=False),
    Column("srs_id", Integer, primary_key=True),
    Column("organization", Text, nullable=False),
    Column("organization_coordsys_id", Integer, nullable=False),
    Column("definition", Text, nullable=False),
    Column("description", Text),
)
CONTENTS = Table(
    "gpkg_contents",
    meta,
    Column("table_name", Text, primary_key=True),
    Column("data_type", Text, nullable=False),
    Column("identifier", Text, unique=True),
    Column("description", Text, server_default=""),
    Column(
        "last_change",
        DateTime,
        nullable=False,
        server_default=text("(strftime('%Y-%m-%dT%H:%M:%fZ','now'))"),
    ),
    Column("min_x", Double),
    Column("min_y", Double),
    Column("max_x", Double),
    Column("max_y", Double),
    Column("srs_id", Integer, ForeignKey(SPATIAL_REF_SYS.c.srs_id)),
)
GEOMETRY_COLUMNS = Table(
    "gpkg_geometry_columns",
    meta,
    Column("table_name", Text, ForeignKey(CONTENTS.c.table_name), nullable=False),
    Column("column_name", Text, nullable=False),
    Column("geometry_type_name", Text, nullable=False),
    Column("srs_id", Integer, ForeignKey(SPATIAL_REF_SYS.c.srs_id), nullable=False),
    Column("z", Tinyint(), nullable=False),
    Column("m", Tinyint(), nullable=False),
    PrimaryKeyConstraint("table_name", "column_name"),
    UniqueConstraint("table_name"),
)
TABLES = [SPATIAL_REF_SYS, CONTENTS, GEOMETRY_COLUMNS]


def srs_id(epsg: str) -> int:
    """`EPSG:28992` → 28992."""
    return int(epsg.removeprefix("EPSG:"))


def geometry(x: float | None, y: float | None, epsg: str | None) -> bytes | None:
    """A point as a GeoPackage geometry: the header (`GP`, version 0, little-endian,
    no envelope, the CRS) and the point as WKB."""
    if x is None or y is None or epsg is None:
        return None
    return b"GP\x00\x01" + struct.pack("<iBIdd", srs_id(epsg), 1, 1, x, y)


def initialize(connection: Connection, crs: dict[str, dict]) -> None:
    """Make the file a GeoPackage, with the CRSs a location can be in."""
    connection.exec_driver_sql(f"pragma application_id = {APPLICATION_ID}")
    connection.exec_driver_sql(f"pragma user_version = {USER_VERSION}")
    meta.create_all(connection)
    if connection.execute(select(SPATIAL_REF_SYS.c.srs_id)).first() is not None:
        return
    rows = [
        {"srs_name": "Undefined cartesian SRS", "srs_id": -1, "organization": "NONE", "organization_coordsys_id": -1, "definition": "undefined"},
        {"srs_name": "Undefined geographic SRS", "srs_id": 0, "organization": "NONE", "organization_coordsys_id": 0, "definition": "undefined"},
    ]  # fmt: skip
    for epsg, spec in {"EPSG:4326": {"name": "WGS84"}, **crs}.items():
        code = srs_id(epsg)
        rows.append(
            {
                "srs_name": spec["name"],
                "srs_id": code,
                "organization": "EPSG",
                "organization_coordsys_id": code,
                "definition": WKT[code],
            }
        )
    connection.execute(insert(SPATIAL_REF_SYS), rows)


def layer(table: str, point: Point, crs_name: str) -> str:
    return f"{table}_{point.name}_{crs_name.lower()}"


def layers(connection: Connection) -> list[str]:
    return list(connection.execute(select(GEOMETRY_COLUMNS.c.table_name)).scalars())


def drop_layers(connection: Connection) -> None:
    for name in layers(connection):
        connection.execute(DropView(Table(name, MetaData()), if_exists=True))
    connection.execute(GEOMETRY_COLUMNS.delete())
    connection.execute(CONTENTS.delete())


def add_layers(
    connection: Connection,
    relational_schema: RelationalSchema,
    tables: MetaData,
    crs: dict[str, dict],
) -> None:
    """A layer of each point in each CRS that one of its rows is in, if there is
    none yet: the table's columns, with that point as its only geometry."""
    known = set(layers(connection))
    for table in relational_schema.tables:
        sql_table = tables.tables[table.name]
        points = {p.name for p in table.points}
        for point in table.points:
            epsg_column = sql_table.c[point.epsg]
            found = connection.execute(
                select(epsg_column).distinct().where(epsg_column.is_not(None))
            ).scalars()
            for epsg in sorted(found):
                name = layer(table.name, point, crs[epsg]["name"])
                if name in known:
                    continue
                columns = [
                    c
                    for c in sql_table.c
                    if c.name not in points or c.name == point.name
                ]
                view = select(literal_column("rowid").label("fid"), *columns).where(
                    epsg_column == epsg
                )
                connection.execute(CreateView(view, name))
                connection.execute(
                    insert(CONTENTS).values(
                        table_name=name,
                        data_type="features",
                        identifier=name,
                        description=f"The rows of {table.name} with {point.name} in {crs[epsg]['name']} ({epsg}).",
                        srs_id=srs_id(epsg),
                    )
                )
                connection.execute(
                    insert(GEOMETRY_COLUMNS).values(
                        table_name=name,
                        column_name=point.name,
                        geometry_type_name="POINT",
                        srs_id=srs_id(epsg),
                        z=0,
                        m=0,
                    )
                )

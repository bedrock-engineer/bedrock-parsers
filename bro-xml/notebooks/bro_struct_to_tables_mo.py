# /// script
# requires-python = ">=3.12"
# dependencies = [
#     "marimo[sql]>=0.26.1",
#     "duckdb>=2.0",
#     "polars[pyarrow]>=1.30",
#     "rfc8785==0.1.4",
# ]
# ///

# marimo shows a cell's last expression
# ruff: noqa: B018

import marimo

__generated_with = "0.26.1"
app = marimo.App(width="full", app_title="BRO STRUCT to tables")

with app.setup:
    import hashlib
    import json
    import re
    from collections import Counter

    import duckdb
    import marimo as mo
    import polars as pl
    import rfc8785


@app.cell(hide_code=True)
def _():
    mo.md("""
    # From BRO-XML to tables

    A BRO-XML file holds one BRO entry, such as a CPT, as values nested inside each other. This notebook works out how to turn that into tables, in the same way for every BRO type.

    **In short**

    - The JSON schema of a BRO type decides its tables, not the data. Every CPT gives the same tables.
    - What is always there becomes columns. Lists of objects, and most objects that can be absent, get their own table.
    - What every BRO type shares goes into one table for all of them: `bro.location` and `bro.registration_history`.
    - Every value in the test documents ends up in a table, except the `offset` of a GMW, which is always 0.
    """)


@app.cell(hide_code=True)
def _(BRO_TYPES, bro_documents):
    mo.vstack(
        [
            mo.md(
                "## 1. What goes in\n\nThe test documents. The parser turns each BRO-XML file into one nested object, and DuckDB holds it as one `STRUCT`, with its `object_hash`: a hash of the object that says which rows belong to it."
            ),
            pl.DataFrame(
                [
                    {
                        "BRO type": bro_type,
                        "what it is": BRO_TYPES[bro_type],
                        "documents": len(bro_documents[bro_type]),
                    }
                    for bro_type in BRO_TYPES
                ]
            ),
        ]
    )


@app.cell(hide_code=True, expand_output=True)
def _(bro_documents, document_tree_text):
    def first_items(value, count=3):
        """The value with only the first items of each list."""
        if isinstance(value, dict):
            return {name: first_items(field, count) for name, field in value.items()}
        if isinstance(value, list):
            return [first_items(item, count) for item in value[:count]]
        return value

    _shown = bro_documents["cpt"][0]
    mo.vstack(
        [
            mo.md(
                "### Where the parts of a CPT go\n\nLeft: every object and list inside a CPT, and how often it occurs. Right: the table that gets its values."
            ),
            mo.plain_text(document_tree_text("cpt")),
            mo.accordion(
                {
                    f"One of them: {_shown['broId']}, with the first 3 items of each list": mo.json(
                        first_items(_shown)
                    )
                }
            ),
        ]
    )


@app.cell(hide_code=True)
def _():
    mo.md("""
    ## 2. The rules

    The examples are in the CPT above, unless they name another BRO type.

    ### Which objects get a table

    | how often it occurs | what it becomes | example |
    |:---|:---|:---|
    | `1..1`: always there | columns in the table it sits in | `trajectory` → two columns in `cpt` |
    | `0..1`: can be absent | its own table | `additionalInvestigation` → `additional_investigation` |
    | `0..1`, with one value inside | one column in the table it sits in | `sedimentSump` in GMW → `sediment_sump_length` in `monitoring_tube` |
    | `0..1`, with two values inside | two columns in the table it sits in | `boringOperator` in BHR-GT → two columns in `bhrgt` |
    | `0..*`, `2..*`, `1..3`: a list of objects | its own table, with one row per item | `dissipationTest` → `dissipation_test` |
    | a list of single values | one list column in the table it sits in | `boringProcedure` in BHR-GT → `boring_procedure VARCHAR[]` in `bhrgt` |
    | the same object in several places | one table, shared by all those places | `soil` in BHR-G → `soil` |

    **The primary key** of a table is `object_hash`, plus the position in every list it sits in. The `bro_id` is an ordinary column, because there can be several versions of one BRO entry. **A foreign key** points to the table it sits in, its parent. The primary key of `dis_result`, one measurement of a dissipation test, is `object_hash`, `dissipation_test_index`, `dis_result_index`.

    **An object that occurs in several places** has the same name and the same fields in each of them. If it is always there in every place (`1..1`), it stays columns, as usual. Otherwise its table has:

    - its own number as primary key: `object_hash`, `soil_index`;
    - a foreign key for each possible parent: `layer`, `layer_component` and `thin_stratum`. Only the ones that apply are filled in. A soil in a thin stratum also points to the layer around it.

    **The exceptions:**

    - The three location objects go to `bro.location`, for every BRO type together. See section 4.
    - `registrationHistory` goes to `bro.registration_history`, also for every BRO type together. See section 5.
    - `parameters` is always there, but gets its own table. It only says which of 25 parameters were determined.
    - Four lists get no table: `sampledFeature`, `relatedObservation`, `relatedSamplingFeature` and `parameter`. They come from the general standard for observations, and are empty in every test document.

    ### Names

    | | in the document | in the tables |
    |:---|:---|:---|
    | A table is named after its object or list | `dissipationTest` | `dissipation_test` |
    | Is that name taken? Then its parent goes in front | `eventData.survey` in GMW | `event_data_survey` |
    | A column is named after its field | `trajectory.finalDepth` | `final_depth` |
    | Is that name taken? Then its object goes in front | `monitoringPoint.broId` in GLD | `monitoring_point_bro_id` |
    | Can a column point to two parents with the same key? Then the parent goes in front | `soil_index` of a `shellFraction` in BHR-G | `shell_fraction_soil_index` |
    | An optional object with two values always goes in front | `boringOperator.chamberOfCommerceNumber` in BHR-GT | `boring_operator_chamber_of_commerce_number` |
    | A point is named after its object, and keeps its CRS | `deliveredLocation.location` | `delivered_location`, `delivered_location_epsg` |
    | A time is named after its object, as its field is always `timePosition` | `resultTime.timePosition` in GLD | `result_time` |
    | A date can have a reason why it is missing | `researchReportDate` | `research_report_date`, `research_report_date_void_reason` |
    | A code drops its code list if the schema allows only one | `cptMethod` | `cpt_method` |
    | Otherwise it keeps it | `parameter.value` in GLD | `value`, `value_code_space` |
    """)


@app.cell(hide_code=True, expand_output=True)
def _(BRO_TYPES, bro_schemas, plan_tables):
    def small_objects_as_columns():
        """Every optional object with two values, with the table it sits in and the columns it becomes there."""
        return pl.DataFrame(
            [
                {
                    "BRO type": bro_type,
                    "object": inside[-1],
                    "parent table": table["name"],
                    "columns in the parent table": ", ".join(
                        name
                        for name, _, path_in_table, _ in table["named_values"]
                        if path_in_table[:-1] == inside
                    ),
                }
                for bro_type in BRO_TYPES
                for table in plan_tables(bro_type, bro_schemas[bro_type])
                for inside in table["objects_as_columns"]
            ]
        )

    def objects_in_several_places():
        """Every object that shares one table between several places, with the parents it can have."""
        return pl.DataFrame(
            [
                {
                    "BRO type": bro_type,
                    "table": table["name"],
                    "possible parents": ", ".join(table["links"]),
                    "columns that point to them": ", ".join(table["link_columns"]),
                }
                for bro_type in BRO_TYPES
                for table in plan_tables(bro_type, bro_schemas[bro_type])
                if len(table["places"]) > 1
            ]
        )

    _small_objects = small_objects_as_columns()
    _repeated_objects = objects_in_several_places()
    mo.accordion(
        {
            f"The {_small_objects.height} optional objects with two values": mo.ui.table(
                _small_objects,
                selection=None,
                page_size=15,
                wrapped_columns=["columns in the parent table"],
            ),
            f"The {_repeated_objects.height} objects that occur in several places": mo.ui.table(
                _repeated_objects,
                selection=None,
                wrapped_columns=["columns that point to them"],
            ),
        }
    )


@app.cell(hide_code=True)
def _(bro_documents, bro_tables, tables_with_rows):
    overview = pl.DataFrame(
        [
            {
                "BRO type": bro_type,
                "tables": len(tables),
                "tables with rows": len(tables_with_rows(bro_type)),
                "columns": sum(len(table["types"]) for table in tables.values()),
                "columns in the widest table": max(
                    len(table["types"]) for table in tables.values()
                ),
                "rows": sum(table["row_count"] for table in tables.values()),
                "longest table name": max(tables, key=len),
                "characters": max(map(len, tables)),
            }
            for bro_type, tables in bro_tables.items()
        ]
    )
    mo.vstack(
        [
            mo.md(
                "## 3. The tables of each BRO type\n\nWithout the two tables that all BRO types share, `bro.location` and `bro.registration_history`. Boreholes have by far the most tables, because the lab tests are part of them. "
                f"In BHR-G only {len(tables_with_rows('bhrg'))} of the {len(bro_tables['bhrg'])} tables have rows, because there are only {len(bro_documents['bhrg'])} test documents. PostgreSQL cuts off a table name after 63 characters, and none is longer than {overview['characters'].max()}."
            ),
            overview,
        ]
    )


@app.cell(hide_code=True)
def _(BRO_TYPES):
    selected_bro_type = mo.ui.dropdown(list(BRO_TYPES), value="cpt", label="BRO type")
    only_tables_with_rows = mo.ui.switch(
        value=True, label="only tables with rows in the test documents"
    )
    mo.vstack(
        [
            mo.md("### Look at one BRO type"),
            mo.hstack(
                [selected_bro_type, only_tables_with_rows], justify="start", gap=2
            ),
        ]
    )
    return only_tables_with_rows, selected_bro_type


@app.cell(hide_code=True, expand_output=True)
def _(
    bro_tables,
    document_tree_text,
    only_tables_with_rows,
    selected_bro_type,
    tree_lines,
):
    def table_tree_text(bro_type):
        tables = bro_tables[bro_type]
        shown_in = {}  # table: the parent under which it is drawn in full

        def tables_below(part):
            if part["drawn in"]:
                return []
            parts = []
            for name, table in tables.items():
                if part["table"] in table["parents"] and (
                    table["row_count"] or not only_tables_with_rows.value
                ):
                    below = {
                        "table": name,
                        "occurs": table["parents"][part["table"]],
                        "drawn in": shown_in.get(name),
                    }
                    parts.append((name, below))
                    shown_in.setdefault(name, part["table"])
            return parts

        main_part = {"table": bro_type, "occurs": "1..1", "drawn in": None}
        lines = [(bro_type, main_part), *tree_lines(main_part, tables_below)]
        width = max(len(label) for label, _ in lines)
        return "\n".join(
            f"{label:<{width}}  {part['occurs']:<8}  "
            + (
                f"the same table as in {part['drawn in']}"
                if part["drawn in"]
                else f"{len(tables[part['table']]['types']):>3} columns  {tables[part['table']]['row_count']:>7,} rows"
            )
            for label, part in lines
        )

    mo.vstack(
        [
            mo.md(
                "Its tables, with how often the BRO allows the object inside the one above it: `5..20` is at least 5 and at most 20, `*` is no maximum. The columns include the key."
            ),
            mo.plain_text(table_tree_text(selected_bro_type.value)),
            mo.accordion(
                {
                    "Where every part of the document goes": mo.plain_text(
                        document_tree_text(selected_bro_type.value)
                    )
                }
            ),
        ]
    )


@app.cell(hide_code=True)
def _(bro_tables, selected_bro_type):
    selected_table = mo.ui.dropdown(
        {
            f"{name} ({table['row_count']:,} rows)": name
            for name, table in bro_tables[selected_bro_type.value].items()
        },
        value=next(
            f"{name} ({table['row_count']:,} rows)"
            for name, table in bro_tables[selected_bro_type.value].items()
        ),
        label="table",
        searchable=True,
    )
    mo.vstack([mo.md("### Look at one of its tables"), selected_table])
    return (selected_table,)


@app.cell(hide_code=True)
def _(bro_tables, geometry_as_text, selected_bro_type, selected_table):
    shown_table = bro_tables[selected_bro_type.value][selected_table.value]
    shown_rows = geometry_as_text(
        duckdb.sql(f'FROM {selected_bro_type.value}."{selected_table.value}"')
    )
    shown_rows
    return shown_rows, shown_table


@app.cell(hide_code=True, expand_output=True)
def _(shown_rows, shown_table):
    first_shown_row = next(shown_rows.iter_rows(named=True), {})
    mo.vstack(
        [
            mo.md(
                f"**Where its columns come from.** The table holds `{'`, `'.join(shown_table['paths']) or 'the document itself'}`, and its primary key is `{', '.join(['object_hash', *shown_table['index_columns']])}`."
                + (
                    f" It points to its parent `{'` or `'.join(shown_table['parents'])}`"
                    if shown_table["parents"]
                    else ""
                )
                + (
                    f", with `{'`, `'.join(shown_table['link_columns'])}`."
                    if shown_table["link_columns"]
                    else "."
                    if shown_table["parents"]
                    else ""
                )
            ),
            mo.ui.table(
                pl.DataFrame(
                    [
                        {
                            "in the document": column["from"],
                            "column": column["column"],
                            "type": shown_table["types"][column["column"]],
                            "in the first row": None
                            if first_shown_row.get(column["column"]) is None
                            else str(first_shown_row[column["column"]]),
                            "named after": column["rule"],
                        }
                        for column in shown_table["columns"]
                    ],
                    infer_schema_length=None,
                ),
                selection=None,
                page_size=25,
            ),
            mo.accordion(
                {"The SQL": mo.md(f"```sql\n{';\n\n'.join(shown_table['sql'])};\n```")}
            ),
        ]
    )


@app.cell(hide_code=True, expand_output=True)
def _(BRO_TYPES, bro_tables):
    columns_by_table_name = {}
    for _bro_type in BRO_TYPES:
        for _name, _table in bro_tables[_bro_type].items():
            columns_by_table_name.setdefault(_name, {})[_bro_type] = [
                column["column"] for column in _table["columns"]
            ]

    def shared_table_row(name, columns_by_type):
        in_every_type = set.intersection(*map(set, columns_by_type.values()))
        return {
            "table": name,
            "BRO types": ", ".join(columns_by_type),
            "same columns": all(
                set(columns) == in_every_type for columns in columns_by_type.values()
            ),
            "shared columns": len(in_every_type),
            **{
                f"only in {bro_type}": ", ".join(
                    column for column in columns if column not in in_every_type
                )
                for bro_type, columns in columns_by_type.items()
            },
        }

    shared_tables = pl.DataFrame(
        [
            shared_table_row(name, columns_by_type)
            for name, columns_by_type in columns_by_table_name.items()
            if len(columns_by_type) > 1
        ],
        infer_schema_length=None,
    )
    mo.vstack(
        [
            mo.md(
                f"### What the BRO types have in common\n\nApart from the two shared tables, {shared_tables.height} table names occur in two BRO types, nearly always in BHR-GT and BHR-G. {shared_tables['same columns'].sum()} of them have the same columns in both."
            ),
            mo.ui.table(shared_tables, selection=None, page_size=15),
        ]
    )


@app.cell(hide_code=True)
def _():
    mo.md("""
    ## 4. One location table for all BRO types

    Every BRO type that has a location describes it with nearly the same fields. With one row per object in one table, "what is near this spot?" is one query for all BRO types.

    - `object_hash` is the key. The tables of a BRO type point to it with their own `object_hash`. DuckDB doesn't allow a foreign key to another schema, so it doesn't check this.
    - `ground_level_position` is the height where the ground starts, on land (`maaiveld`) or under water (`waterbodem`).
    - A GLD has no row. It names its well, so its location is that of the GMW.
    - The operators who measured the position stay in the tables of their BRO type, because CPT and the boreholes describe them differently.

    ### Its columns
    """)


@app.cell(hide_code=True)
def _(BRO_TYPES, LOCATION_OBJECTS, bro_schemas, column_parts, snake_case):
    TYPES_WITH_LOCATION = [
        bro_type
        for bro_type in BRO_TYPES
        if "deliveredLocation" in bro_schemas[bro_type]["properties"]
    ]
    # GMW has these names already, the other BRO types get them
    GROUND_LEVEL_NAMES = {
        "offset": "ground_level_position",
        "vertical_positioning_date": "ground_level_positioning_date",
        "vertical_positioning_date_void_reason": "ground_level_positioning_date_void_reason",
        "vertical_positioning_method": "ground_level_positioning_method",
    }
    # column: type, what it is
    LOCATION_TABLE = {
        "object_hash": ("VARCHAR", "The object. The key"),
        "bro_id": ("VARCHAR", "The BRO entry, such as CPT000000099543"),
        "bro_type": ("VARCHAR", "cpt, bhrgt, bhrg or gmw"),
        "standardized_location": (
            "GEOMETRY('EPSG:4258')",
            "The point in ETRS89, calculated by the BRO. The same CRS for every entry, so use it for a map",
        ),
        "coordinate_transformation": (
            "VARCHAR",
            "How the BRO calculated that point from the delivered one",
        ),
        "delivered_location": (
            "GEOMETRY",
            "The point as delivered, mostly in RD. Use it for distances in meters",
        ),
        "delivered_location_epsg": ("VARCHAR", "The CRS of the delivered point"),
        "horizontal_positioning_date": (
            "VARCHAR",
            "When the point was measured. Can be only a year",
        ),
        "horizontal_positioning_date_void_reason": (
            "VARCHAR",
            "Why that date is missing",
        ),
        "horizontal_positioning_method": ("VARCHAR", "How the point was measured"),
        "local_vertical_reference_point": (
            "VARCHAR",
            "Where depth 0 is: maaiveld or waterbodem. NAP for a GMW",
        ),
        "ground_level_position": (
            "DOUBLE",
            "Height where the ground starts, in m above the vertical datum",
        ),
        "vertical_datum": (
            "VARCHAR",
            "What that height is relative to: NAP, MSL or LAT",
        ),
        "ground_level_positioning_date": ("VARCHAR", "When the height was measured"),
        "ground_level_positioning_date_void_reason": (
            "VARCHAR",
            "Why that date is missing",
        ),
        "ground_level_positioning_method": ("VARCHAR", "How the height was measured"),
        "water_depth": ("DOUBLE", "Depth of the water in m, only under water"),
    }

    def location_columns(bro_type):
        """The columns of bro.location that a BRO type fills, with the SQL that fills them."""
        columns = []
        for object_name in LOCATION_OBJECTS:
            fields = bro_schemas[bro_type]["properties"][object_name]["properties"]
            for field_name, field in fields.items():
                if field_name.endswith("Operator"):
                    continue
                # a GMW has both, and its offset is always 0
                if field_name == "offset" and "groundLevelPosition" in fields:
                    continue
                for column, sql in column_parts(
                    snake_case(object_name if field_name == "location" else field_name),
                    field,
                    f"registration_object.{object_name}.{field_name}",
                    object_name,
                ):
                    if field_name == "groundLevelPosition":
                        offset = f"registration_object.{object_name}.offset"
                        sql = f"CASE WHEN {offset} <> 0 THEN error('a GMW with an offset') ELSE {sql} END"
                    columns.append(
                        {
                            "from": f"{object_name}.{field_name}",
                            "column": GROUND_LEVEL_NAMES.get(column, column),
                            "sql": sql,
                        }
                    )
        return columns

    def location_source(bro_types, column):
        """Where the BRO types have the value of a column in the XML."""
        sources = {
            row["from"]
            for bro_type in bro_types
            for row in location_columns(bro_type)
            if row["column"] == column
        }
        return ", ".join(sorted(sources)) or None

    mo.ui.table(
        pl.DataFrame(
            [
                {
                    "column": column,
                    "type": column_type,
                    "what it is": description,
                    "in a CPT, BHR-GT or BHR-G": location_source(
                        ["cpt", "bhrgt", "bhrg"], column
                    ),
                    "in a GMW": location_source(["gmw"], column),
                }
                for column, (column_type, description) in LOCATION_TABLE.items()
            ]
        ),
        selection=None,
        page_size=20,
        wrapped_columns=["what it is"],
    )
    return LOCATION_TABLE, TYPES_WITH_LOCATION, location_columns


@app.cell(hide_code=True)
def _():
    mo.md("""
    ### Its rows, from the test documents

    The table refuses a CPT or borehole without a location, as the BRO does. A GMW may come without one. The SQL shows which columns are required.
    """)


@app.cell(hide_code=True, expand_output=True)
def _(
    BRO_TYPES,
    LOCATION_TABLE,
    TYPES_WITH_LOCATION,
    documents_are_stored,
    geometry_as_text,
    location_columns,
):
    # the BRO requires these, except in a GMW
    REQUIRED_LOCATION_COLUMNS = [
        "standardized_location",
        "coordinate_transformation",
        "delivered_location",
        "delivered_location_epsg",
        "horizontal_positioning_method",
        "local_vertical_reference_point",
        "vertical_datum",
        "ground_level_positioning_method",
    ]

    def create_location_table(table_name, key="object_hash"):
        columns = ",\n    ".join(
            f"{column} {column_type}"
            for column, (column_type, _) in LOCATION_TABLE.items()
        )
        required = "\n        AND ".join(
            f"{column} IS NOT NULL" for column in REQUIRED_LOCATION_COLUMNS
        )
        return f"""CREATE OR REPLACE TABLE {table_name} (
        {columns},
        PRIMARY KEY ({key}),
        CHECK (bro_type IS NOT NULL),
        CHECK (bro_type = 'gmw' OR (
            {required}
        ))
    )"""

    def insert_locations(bro_type):
        selected = [
            "object_hash",
            "registration_object.broId AS bro_id",
            f"'{bro_type}' AS bro_type",
            *(f"{row['sql']} AS {row['column']}" for row in location_columns(bro_type)),
        ]
        return (
            "INSERT INTO bro.location BY NAME\nSELECT\n    "
            + ",\n    ".join(selected)
            + f"\nFROM {bro_type}_documents"
        )

    assert documents_are_stored
    location_sql = [
        create_location_table("bro.location"),
        *(insert_locations(bro_type) for bro_type in TYPES_WITH_LOCATION),
    ]
    duckdb.execute("CREATE SCHEMA IF NOT EXISTS bro")
    for _statement in location_sql:
        duckdb.execute(_statement)
    location_rows = geometry_as_text(
        duckdb.sql("FROM bro.location ORDER BY bro_type, bro_id")
    )
    location_value_counts = dict.fromkeys(BRO_TYPES, 0) | dict(
        duckdb.sql(
            f"SELECT bro_type, {' + '.join(f'count({column})' for column in LOCATION_TABLE if column not in ('object_hash', 'bro_id', 'bro_type'))} "
            "FROM bro.location GROUP BY bro_type"
        ).fetchall()
    )
    mo.vstack(
        [
            mo.ui.table(location_rows, selection=None, page_size=30),
            mo.accordion(
                {
                    "The SQL": mo.md(
                        "\n\n".join(f"```sql\n{sql}\n```" for sql in location_sql)
                    )
                }
            ),
        ]
    )
    return create_location_table, location_sql, location_value_counts


@app.cell(hide_code=True)
def _():
    from pathlib import Path

    # BRO type: file, main table
    FULL_SETS = {
        "cpt": ("brocptvolledigeset_v2_0", "geotechnical_cpt_survey"),
        "bhrgt": ("brobhrgtvolledigeset", "borehole_research"),
        "bhrg": ("brobhrgvolledigeset", "borehole_research"),
        "bhrp": ("brobhrpvolledigeset", "borehole_research"),
        "sfr": ("brosfrvolledigeset", "soil_face_research"),
        "gmw": ("brogmwvolledigeset_v2_0", "groundwater_monitoring_well"),
    }
    full_sets_dir = Path.home() / "Bedrock.engineer/bedrock-cloud/Data/BRO"
    missing_files = [
        f"{file}.duckdb"
        for file, _ in FULL_SETS.values()
        if not (full_sets_dir / f"{file}.duckdb").exists()
    ]
    _title = mo.md("""
    ### The same table for every entry of six BRO types

    Does this also work outside the test documents? Here the table is filled from the full sets that PDOK publishes. They add two BRO types: soil boreholes (`bhrp`) and soil profiles (`sfr`). They leave out the reason why a date is missing.
    """)
    mo.stop(
        bool(missing_files),
        mo.vstack(
            [
                _title,
                mo.md(
                    f"**Not on this computer**, in `{full_sets_dir}`: {', '.join(missing_files)}. Without them the rest of this section stays empty, and so does the comparison with the GeoPackage in section 6."
                ),
            ]
        ),
    )
    _title
    return FULL_SETS, full_sets_dir


@app.cell(hide_code=True)
def _(FULL_SETS, create_location_table, full_sets_dir, location_sql):
    def insert_full_set(bro_type, main_table):
        if bro_type == "gmw":
            own_columns = [
                "CASE WHEN vertical.\"offset\" <> 0 THEN error('a GMW with an offset') ELSE vertical.ground_level_position END AS ground_level_position",
                "vertical.ground_level_positioning_method",
            ]
        else:
            own_columns = [
                'vertical."offset" AS ground_level_position',
                "vertical.vertical_positioning_method AS ground_level_positioning_method",
                "vertical.vertical_positioning_date AS ground_level_positioning_date",
                "horizontal.horizontal_positioning_date",
            ]
            if bro_type != "sfr":  # a soil profile is never under water
                own_columns.append("vertical.water_depth")
        return f"""INSERT INTO bro.location_full_sets BY NAME
    SELECT
        main.bro_id,
        '{bro_type}' AS bro_type,
        main.standardized_location,
        main.applied_transformation AS coordinate_transformation,
        ST_Point(point.x_or_lon::DOUBLE, point.y_or_lat::DOUBLE) AS delivered_location,
        CASE delivered.crs WHEN 'RD' THEN '28992' WHEN 'ETRS89' THEN '4258' WHEN 'WGS84' THEN '4326' END AS delivered_location_epsg,
        horizontal.horizontal_positioning_method,
        vertical.local_vertical_reference_point,
        vertical.vertical_datum,
        {", ".join(own_columns)}
    FROM {bro_type}_set.{main_table} AS main
    LEFT JOIN {bro_type}_set.delivered_location AS horizontal ON horizontal.{main_table}_fk = main.{main_table}_pk
    LEFT JOIN {bro_type}_set.bro_location AS delivered ON delivered.delivered_location_fk = horizontal.delivered_location_pk
    LEFT JOIN {bro_type}_set.bro_point AS point ON point.bro_location_fk = delivered.bro_location_pk
    LEFT JOIN {bro_type}_set.delivered_vertical_position AS vertical ON vertical.{main_table}_fk = main.{main_table}_pk"""

    assert location_sql  # the schema bro exists
    # the GeoPackages hold each entry once, and no objects to make a hash of
    duckdb.execute(create_location_table("bro.location_full_sets", key="bro_id"))
    for _bro_type, (_file, _main_table) in FULL_SETS.items():
        _full_set_path = (full_sets_dir / f"{_file}.duckdb").as_posix()
        _attach_sql = (
            f"ATTACH IF NOT EXISTS '{_full_set_path}' AS {_bro_type}_set (READ_ONLY)"
        )
        duckdb.execute(_attach_sql)
        duckdb.execute(insert_full_set(_bro_type, _main_table))
    full_set_counts = duckdb.sql("""
        SELECT
            bro_type,
            count(*) AS entries,
            count(*) FILTER (local_vertical_reference_point = 'waterbodem') AS under_water,
            count(*) FILTER (vertical_datum <> 'NAP') AS height_not_in_nap,
            count(*) - count(ground_level_position) AS no_ground_level,
            count(*) FILTER (delivered_location_epsg <> '28992') AS not_delivered_in_rd
        FROM bro.location_full_sets
        GROUP BY bro_type
        ORDER BY entries DESC
    """).pl()
    _total = full_set_counts.select(pl.exclude("bro_type").sum()).row(0, named=True)
    mo.vstack(
        [
            mo.md(
                f"**It does: all {_total['entries']:,} entries fit.** The exceptions are why the table keeps the delivered CRS, the vertical datum and the reference point: {_total['under_water']:,} entries start under water, {_total['height_not_in_nap']:,} have a height that is not in NAP, and {_total['not_delivered_in_rd']:,} were not delivered in RD."
            ),
            full_set_counts,
        ]
    )
    return (full_set_counts,)


@app.cell(hide_code=True, expand_output=True)
def _(bro_tables, full_set_counts, geometry_as_text):
    assert bro_tables and len(full_set_counts)  # the tables below exist
    nearby_entries = duckdb.sql("""
        SELECT
            nearby.bro_type,
            nearby.bro_id,
            round(ST_Distance(cpt.delivered_location, nearby.delivered_location)) AS distance_m,
            nearby.ground_level_position,
            nearby.vertical_datum
        FROM bro.location_full_sets AS cpt
        JOIN bro.location_full_sets AS nearby
            ON nearby.bro_id <> cpt.bro_id
            AND nearby.delivered_location_epsg = cpt.delivered_location_epsg
            AND ST_DWithin(cpt.delivered_location, nearby.delivered_location, 500)
        WHERE cpt.bro_id = 'CPT000000099543'
        ORDER BY distance_m, nearby.bro_id
    """).pl()
    gld_locations = geometry_as_text(
        duckdb.sql("""
        SELECT
            gld.bro_id,
            gld.monitoring_point_bro_id,
            gld.tube_number,
            location.standardized_location,
            location.ground_level_position
        FROM gld.gld AS gld
        LEFT JOIN bro.location_full_sets AS location
            ON location.bro_id = gld.monitoring_point_bro_id
        ORDER BY gld.bro_id
    """)
    )
    mo.vstack(
        [
            mo.md(
                "### What it makes easy\n\n**Everything within 500 m of CPT000000099543**, whatever its BRO type:"
            ),
            mo.ui.table(nearby_entries, selection=None, page_size=10),
            mo.md("**The location of a GLD**, through its well:"),
            gld_locations,
        ]
    )


@app.cell(hide_code=True)
def _():
    mo.md("""
    ## 5. One registration history for all BRO types

    When was an entry registered, and was it corrected or removed since? Every entry has this, with the same 12 fields in every BRO type. So `bro.registration_history` is one table too, with `object_hash` as its key. A GLD does have a row here.
    """)


@app.cell(hide_code=True, expand_output=True)
def _(
    BRO_TYPES,
    bro_schemas,
    column_parts,
    location_sql,
    occurs,
    snake_case,
    value_kind,
):
    REGISTRATION_HISTORY_TYPES = {
        "date": "VARCHAR",
        "code": "VARCHAR",
        "boolean": "BOOLEAN",
    }

    def registration_history_columns(bro_type):
        """The columns of bro.registration_history, with their type and the SQL that fills them."""
        fields = bro_schemas[bro_type]["properties"]["registrationHistory"][
            "properties"
        ]
        return [
            {
                "from": f"registrationHistory.{field_name}",
                "column": column,
                "type": REGISTRATION_HISTORY_TYPES[value_kind(field)],
                "required": occurs(field) == "1..1",
                "sql": sql,
            }
            for field_name, field in fields.items()
            for column, sql in column_parts(
                snake_case(field_name),
                field,
                f"registration_object.registrationHistory.{field_name}",
                "registrationHistory",
            )
        ]

    # one table only works while every BRO type has the same fields
    assert all(
        registration_history_columns(bro_type) == registration_history_columns("cpt")
        for bro_type in BRO_TYPES
    )

    def create_registration_history():
        columns = [
            "object_hash VARCHAR PRIMARY KEY",
            "bro_id VARCHAR",
            "bro_type VARCHAR NOT NULL",
            *(
                f"{row['column']} {row['type']}{' NOT NULL' if row['required'] else ''}"
                for row in registration_history_columns("cpt")
            ),
        ]
        return (
            "CREATE OR REPLACE TABLE bro.registration_history (\n    "
            + ",\n    ".join(columns)
            + "\n)"
        )

    def insert_registration_history(bro_type):
        selected = [
            "object_hash",
            "registration_object.broId AS bro_id",
            f"'{bro_type}' AS bro_type",
            *(
                f"{row['sql']} AS {row['column']}"
                for row in registration_history_columns(bro_type)
            ),
        ]
        return (
            "INSERT INTO bro.registration_history BY NAME\nSELECT\n    "
            + ",\n    ".join(selected)
            + f"\nFROM {bro_type}_documents"
        )

    assert location_sql  # the schema bro exists
    registration_history_sql = [
        create_registration_history(),
        *(insert_registration_history(bro_type) for bro_type in BRO_TYPES),
    ]
    for _statement in registration_history_sql:
        duckdb.execute(_statement)
    _value_columns = [row["column"] for row in registration_history_columns("cpt")]
    _count_sql = f"SELECT bro_type, {' + '.join(f'count({column})' for column in _value_columns)} FROM bro.registration_history GROUP BY bro_type"
    registration_history_value_counts = dict(duckdb.sql(_count_sql).fetchall())
    mo.vstack(
        [
            mo.ui.table(
                duckdb.sql(
                    "FROM bro.registration_history ORDER BY bro_type, bro_id"
                ).pl(),
                selection=None,
                page_size=10,
            ),
            mo.accordion(
                {
                    "The SQL": mo.md(
                        "\n\n".join(
                            f"```sql\n{sql}\n```" for sql in registration_history_sql
                        )
                    )
                }
            ),
        ]
    )
    return registration_history_columns, registration_history_value_counts


@app.cell(hide_code=True)
def _(
    BRO_TYPES,
    bro_documents,
    bro_schemas,
    bro_tables,
    count_values,
    location_value_counts,
    registration_history_value_counts,
):
    value_check = pl.DataFrame(
        [
            {
                "BRO type": bro_type,
                "values in the documents": sum(
                    count_values(bro_schemas[bro_type], document)
                    for document in bro_documents[bro_type]
                ),
                "in its own tables": sum(
                    table["value_count"] for table in bro_tables[bro_type].values()
                ),
                "in bro.location": location_value_counts[bro_type],
                "in bro.registration_history": registration_history_value_counts[
                    bro_type
                ],
                "offset left out": sum(
                    "groundLevelPosition"
                    in (document.get("deliveredVerticalPosition") or {})
                    for document in bro_documents[bro_type]
                ),
            }
            for bro_type in BRO_TYPES
        ]
    ).with_columns(
        (
            pl.col("values in the documents")
            - pl.sum_horizontal(
                "in its own tables",
                "in bro.location",
                "in bro.registration_history",
                "offset left out",
            )
        ).alias("lost")
    )
    mo.vstack(
        [
            mo.md(
                "## 6. Is everything there?\n\n### Every value of the test documents\n\n"
                + (
                    "**Nothing is lost.**"
                    if (value_check["lost"] == 0).all()
                    else "**Values are lost**, see the last column."
                )
                + " Only the `offset` of a GMW is left out on purpose: it is always 0, because a GMW has its height in `groundLevelPosition`. Building the tables stops if it ever isn't 0."
            ),
            value_check,
        ]
    )


@app.cell(hide_code=True)
def _():
    mo.md("""
    ### Every column of the BRO's own GeoPackages

    PDOK publishes a GeoPackage with every entry of a BRO type, in tables that the BRO designed. Do ours miss anything that those have? Both sides are read here, not typed in: the parent of a GeoPackage table is in its `_fk` columns, and a column is matched on its name and its place in the document. There is no such GeoPackage for GLD.
    """)


@app.cell(hide_code=True)
def _(
    BRO_TYPES,
    FULL_SETS,
    LOCATION_TABLE,
    TYPES_WITH_LOCATION,
    bro_schemas,
    bro_tables,
    full_set_counts,
    is_list,
    location_columns,
    registration_history_columns,
    value_kind,
):
    assert len(full_set_counts)  # the full sets are attached
    COMPARED_BRO_TYPES = [bro_type for bro_type in BRO_TYPES if bro_type in FULL_SETS]
    # the same value under a name that can't be derived: GeoPackage column, our column
    OUR_NAME_OF_GPKG_COLUMN = {
        "x_or_lon": "delivered_location",
        "y_or_lat": "delivered_location",
        "crs": "delivered_location_epsg",
        "applied_transformation": "coordinate_transformation",
        "standardized_location": "standardized_location",
        "start_time": "phenomenon_time",
    }

    def without_separators(name):
        """`inclinationEWBefore` and `inclination_ewbefore` both give `inclinationewbefore`."""
        return re.sub(r"[\W_]", "", name).lower()

    def gpkg_tables_of(bro_type):
        """The tables of a GeoPackage, each with its columns and their types."""
        _columns_sql = f"""
            SELECT table_name, column_name, data_type
            FROM duckdb_columns()
            SEMI JOIN duckdb_tables() USING (database_name, table_name)
            WHERE database_name = '{bro_type}_set' AND table_name <> 'nga_properties'
            ORDER BY table_name, column_index
        """
        tables = {}
        for table, column, column_type in duckdb.sql(_columns_sql).fetchall():
            tables.setdefault(table, {})[column] = column_type
        return tables

    def our_values_of(bro_type):
        """Every column of our tables, with the path of its value in the document."""
        values = [
            {
                "path": path,
                "table": name,
                "column": column["column"],
                "type": table["types"][column["column"]],
            }
            for name, table in bro_tables[bro_type].items()
            for column in table["columns"]
            for path in column["paths"]
        ]
        shared_columns = [
            ("bro.registration_history", column, column["type"])
            for column in registration_history_columns(bro_type)
        ]
        if bro_type in TYPES_WITH_LOCATION:
            shared_columns += [
                ("bro.location", column, LOCATION_TABLE[column["column"]][0])
                for column in location_columns(bro_type)
            ]
        return values + [
            {
                "path": tuple(column["from"].split(".")),
                "table": table,
                "column": column["column"],
                "type": column_type,
            }
            for table, column, column_type in shared_columns
        ]

    def fields_of(bro_type):
        """The path of every object and every value that the schema of a BRO type has."""

        def fields_below(node, path):
            for name, field in node.get("properties", {}).items():
                contents = field["items"] if is_list(field) else field
                is_value = bool(value_kind(contents))
                yield (*path, name), is_value
                if not is_value:
                    yield from fields_below(contents, (*path, name))

        return list(fields_below(bro_schemas[bro_type], ()))

    return (
        COMPARED_BRO_TYPES,
        OUR_NAME_OF_GPKG_COLUMN,
        fields_of,
        gpkg_tables_of,
        our_values_of,
        without_separators,
    )


@app.cell(hide_code=True, expand_output=True)
def _(
    COMPARED_BRO_TYPES,
    FULL_SETS,
    OUR_NAME_OF_GPKG_COLUMN,
    bro_tables,
    fields_of,
    gpkg_tables_of,
    our_values_of,
    tree_lines,
    without_separators,
):
    def compare_with_gpkg(bro_type):
        """The tree of a GeoPackage with our tables next to it, and the columns side by side."""
        gpkg_tables = gpkg_tables_of(bro_type)
        our_values = our_values_of(bro_type)
        fields = fields_of(bro_type)
        object_paths = [path for path, is_value in fields if not is_value]
        matches = {}  # our (table, column): the GeoPackage columns
        matched, not_matched = set(), {}

        def shallowest_below(object_path, paths):
            below = [path for path in paths if path[: len(object_path)] == object_path]
            return min(below, key=len, default=None)

        def our_column_for(object_path, column):
            """Our column with the value of a GeoPackage column, as near to the object as possible."""
            if column in OUR_NAME_OF_GPKG_COLUMN:
                candidates = [
                    value
                    for value in our_values
                    if value["column"] == OUR_NAME_OF_GPKG_COLUMN[column]
                ]
            else:
                candidates = [
                    value
                    for value in our_values
                    if without_separators(value["path"][-1])
                    == without_separators(column)
                ]
            path = shallowest_below(
                object_path, [value["path"] for value in candidates]
            )
            return next((value for value in candidates if value["path"] == path), None)

        def gpkg_part(table, parent_path, tables_above=()):
            """One GeoPackage table at one place in the tree: the object it holds, and our tables."""
            same_name = [
                path
                for path in object_paths
                if len(path) > len(parent_path)
                and without_separators(path[-1]) == without_separators(table)
            ]
            # no such object in the document: the GeoPackage has an extra level here
            object_path = shallowest_below(parent_path, same_name) or parent_path
            columns = [
                column
                for column in gpkg_tables[table]
                if not column.endswith(("_pk", "_fk"))
            ]
            goes_to = []
            for column in columns:
                ours = our_column_for(object_path, column)
                if ours is None:
                    not_matched[table, column] = object_path
                    continue
                matched.add((table, column))
                gpkg_columns = matches.setdefault((ours["table"], ours["column"]), [])
                if (table, column) not in gpkg_columns:
                    gpkg_columns.append((table, column))
                if ours["table"] not in goes_to:
                    goes_to.append(ours["table"])
            return {
                "table": table,
                "chain": [*tables_above, table],
                "object_path": object_path,
                "columns": len(columns),
                "goes_to": goes_to or [our_table_around(object_path)],
            }

        def our_table_around(object_path):
            """Our table that holds an object, or else the object around it."""
            table_of_path = {
                path: name
                for name, table in bro_tables[bro_type].items()
                for path in table["paths"]
            }
            while ".".join(object_path) not in table_of_path:
                object_path = object_path[:-1]
            return table_of_path[".".join(object_path)]

        def parent_names(table):
            return [
                column.removesuffix("_fk")
                for column in gpkg_tables[table]
                if column.endswith("_fk")
            ]

        def parts_below(part):
            return [
                (table, gpkg_part(table, part["object_path"], part["chain"]))
                for table in gpkg_tables
                if part["table"] in parent_names(table)
            ]

        main_table = FULL_SETS[bro_type][1]
        main_part = gpkg_part(main_table, ())
        lines = [(main_table, main_part), *tree_lines(main_part, parts_below)]
        width = max(len(label) for label, _ in lines)

        columns = pl.DataFrame(
            [
                {
                    "our table": value["table"],
                    "our column": value["column"],
                    "our type": value["type"],
                    "comparison": "only ours"
                    if not gpkg_columns
                    else "same name"
                    if [column for _, column in gpkg_columns] == [value["column"]]
                    else "other name",
                    "GeoPackage column": ", ".join(column for _, column in gpkg_columns)
                    or None,
                    "GeoPackage type": ", ".join(
                        gpkg_tables[table][column] for table, column in gpkg_columns
                    )
                    or None,
                    "GeoPackage table": gpkg_columns[0][0] if gpkg_columns else None,
                }
                for value in {
                    # an object in several places has one column for all of them
                    (value["table"], value["column"]): value
                    for value in our_values
                }.values()
                for gpkg_columns in [matches.get((value["table"], value["column"]), [])]
            ],
            infer_schema_length=None,
        )
        only_in_gpkg = {
            (table, column): any(
                without_separators(path[-1]) == without_separators(column)
                and path[: len(object_path)] == object_path
                for path, is_value in fields
                if is_value
            )
            for (table, column), object_path in not_matched.items()
            if (table, column) not in matched
        }
        return {
            "tables": len(gpkg_tables),
            "parts": [part for _, part in lines],
            "tree": "\n".join(
                f"{label:<{width}}  {part['columns']:>3} columns  → {' and '.join(part['goes_to'])}"
                for label, part in lines
            ),
            "columns": columns,
            "counts": Counter(columns["comparison"]),
            # in the schema, but not in our tables
            "left_out": [
                f"{table}.{column}"
                for (table, column), in_schema in only_in_gpkg.items()
                if in_schema
            ],
            # the XML doesn't have these at all
            "not_in_xml": [
                f"{table}.{column}"
                for (table, column), in_schema in only_in_gpkg.items()
                if not in_schema
            ],
        }

    gpkg_comparisons = {
        bro_type: compare_with_gpkg(bro_type) for bro_type in COMPARED_BRO_TYPES
    }
    compared_bro_type = mo.ui.dropdown(
        COMPARED_BRO_TYPES, value="cpt", label="BRO type"
    )
    mo.vstack(
        [
            mo.md(
                "**Only one column of the GeoPackages is not in our tables, although the XML has it:** the `offset` of a GMW, which is always 0."
                if [
                    (bro_type, column)
                    for bro_type, compared in gpkg_comparisons.items()
                    for column in compared["left_out"]
                ]
                == [("gmw", "delivered_vertical_position.offset")]
                else "**Our tables miss columns that the XML has**, see `left out by us`."
            ),
            mo.ui.table(
                pl.DataFrame(
                    [
                        {
                            "BRO type": bro_type,
                            "GeoPackage tables": compared["tables"],
                            "our tables": len(bro_tables[bro_type]) + 2,
                            "same column name": compared["counts"]["same name"],
                            "other column name": compared["counts"]["other name"],
                            "only in ours": compared["counts"]["only ours"],
                            "left out by us": ", ".join(compared["left_out"]) or None,
                            "not in the XML": ", ".join(compared["not_in_xml"]) or None,
                        }
                        for bro_type, compared in gpkg_comparisons.items()
                    ],
                    infer_schema_length=None,
                ),
                selection=None,
                wrapped_columns=["left out by us", "not in the XML"],
            ),
            mo.md(
                "Our tables include the two shared ones. The GeoPackages have columns that the XML does not have, so those can't come from a parser."
            ),
            compared_bro_type,
        ]
    )
    return compared_bro_type, gpkg_comparisons


@app.cell(hide_code=True, expand_output=True)
def _(compared_bro_type, gpkg_comparisons):
    _compared = gpkg_comparisons[compared_bro_type.value]
    mo.vstack(
        [
            mo.md(
                "The tables of the GeoPackage, and our tables that hold the same data. The `_pk` and `_fk` keys are not counted."
            ),
            mo.plain_text(_compared["tree"]),
            mo.md("The columns that differ:"),
            mo.ui.table(
                _compared["columns"].filter(pl.col("comparison") != "same name"),
                selection=None,
                page_size=15,
            ),
            mo.accordion(
                {
                    "All columns": mo.ui.table(
                        _compared["columns"], selection=None, page_size=25
                    )
                }
            ),
        ]
    )


@app.cell(hide_code=True)
def _():
    mo.md("""
    ## Appendix: how the tables are made

    1. `plan_tables` reads only the JSON schema, and decides on tables, names and columns.
    2. `create_tables` writes the SQL for that plan, with the primary and foreign keys, and runs it. It unnests each list once, into `<bro_type>_lists`, and every table below that list reads from there. An object that occurs in several places is put together there too.

    `unnest` is in the `SELECT` on purpose. In the `FROM` clause DuckDB turns it into a join on the whole STRUCT, which takes minutes for BHR-G.
    """)


@app.cell(hide_code=True)
def _():
    BRO_TYPES = {
        "cpt": "Cone penetration test",
        "gmw": "Groundwater monitoring well",
        "gld": "Groundwater level measurements in a GMW",
        "bhrgt": "Geotechnical borehole",
        "bhrg": "Geological borehole",
    }
    bro_xml_dir = mo.notebook_dir().parent

    def inline_references(node, root):
        """The schema with every $ref replaced by what it points to."""
        if isinstance(node, list):
            return [inline_references(item, root) for item in node]
        if not isinstance(node, dict):
            return node
        if "$ref" in node:
            target = root
            for part in node["$ref"].removeprefix("#/").split("/"):
                target = target[part]
            node = {
                **target,
                **{key: value for key, value in node.items() if key != "$ref"},
            }
        return {
            key: inline_references(value, root)
            for key, value in node.items()
            if key != "$defs"
        }

    def read_json(path):
        return json.loads(path.read_text("utf-8"))

    bro_schemas = {}
    bro_documents = {}
    for _bro_type in BRO_TYPES:
        _schema = read_json(
            bro_xml_dir
            / f"schemagen/output/object-schemas/{_bro_type}-object.schema.json"
        )
        bro_schemas[_bro_type] = inline_references(_schema, _schema)
        bro_documents[_bro_type] = [
            read_json(path)
            for path in sorted(
                (bro_xml_dir / "testdata" / _bro_type).glob("*.expected.json")
            )
        ]
    return BRO_TYPES, bro_documents, bro_schemas


@app.cell(hide_code=True)
def _():
    VALUE_TYPES = {
        "text": "VARCHAR",
        "elementName": "VARCHAR",
        "string": "VARCHAR",
        "date": "VARCHAR",  # a date can be partial: "2019"
        "quantity": "DOUBLE",
        "number": "DOUBLE",
        "integer": "BIGINT",
        "boolean": "BOOLEAN",
        "code": "STRUCT(code VARCHAR, codeSpace VARCHAR)",
        "measure": 'STRUCT("value" DOUBLE, uom VARCHAR)',
        "gmlLocation": "STRUCT(x DOUBLE, y DOUBLE, epsg VARCHAR)",
        "date or voidReason": "STRUCT(date VARCHAR, voidReason VARCHAR)",
    }

    def is_list(schema_node):
        return schema_node.get("type") == "array"

    def json_types(schema_node):
        """The JSON types a node allows: `"type": ["number", "null"]` gives both."""
        types = schema_node.get("type", [])
        return [types] if isinstance(types, str) else types

    def value_kind(schema_node):
        """How a single value is decoded, or None for an object or a list."""
        decode = schema_node.get("bedrock:decode")
        if decode == "date" and "bro:voidReason" in schema_node:
            return "date or voidReason"
        if decode or is_list(schema_node) or "properties" in schema_node:
            return decode
        # a column of a CSV block only has a JSON type
        return next(name for name in json_types(schema_node) if name != "null")

    def occurs(schema_node):
        """How often an object or a list can be there, such as "0..1" or "1..*"."""
        if is_list(schema_node):
            return (
                f"{schema_node.get('minItems', 0)}..{schema_node.get('maxItems', '*')}"
            )
        return "0..1" if "null" in json_types(schema_node) else "1..1"

    def has_fixed_code_space(code_node):
        # a code that can be absent is written as anyOf: the code, or null
        code_object = code_node.get("anyOf", [code_node])[0]
        return "const" in code_object["properties"]["codeSpace"]

    def shape_of(schema_node):
        """Everything inside an object: two objects with the same fields have the same shape."""
        if is_list(schema_node):
            return ("list", shape_of(schema_node["items"]))
        if kind := value_kind(schema_node):
            if kind != "code":
                return kind
            code_object = schema_node.get("anyOf", [schema_node])[0]
            return (kind, code_object["properties"]["codeSpace"].get("const"))
        return tuple(
            (name, shape_of(field)) for name, field in schema_node["properties"].items()
        )

    def duckdb_type(schema_node):
        if is_list(schema_node):
            return f"{duckdb_type(schema_node['items'])}[]"
        if kind := value_kind(schema_node):
            return VALUE_TYPES[kind]
        fields = [
            f'"{name}" {duckdb_type(field)}'
            for name, field in schema_node["properties"].items()
        ]
        return f"STRUCT({', '.join(fields)})"

    def fit_to_struct(schema_node, value):
        """Keep only the schema's fields, and give a date that can be void both its fields."""
        if value is None:
            return None
        if is_list(schema_node):
            return [fit_to_struct(schema_node["items"], item) for item in value]
        if kind := value_kind(schema_node):
            if kind != "date or voidReason":
                return value
            if isinstance(value, str):
                return {"date": value, "voidReason": None}
            return {"date": None, "voidReason": value["voidReason"]}
        return {
            name: fit_to_struct(field, value.get(name))
            for name, field in schema_node["properties"].items()
        }

    def count_values(schema_node, value, object_name=""):
        """How many filled cells a value should give in the tables, not counting keys."""
        if value is None:
            return 0
        if is_list(schema_node):
            return sum(count_values(schema_node["items"], item) for item in value)
        if kind := value_kind(schema_node):
            if kind == "code":
                return 1 if has_fixed_code_space(schema_node) else 2
            if kind == "gmlLocation":
                return 1 if object_name == "standardizedLocation" else 2
            if kind == "measure":
                return sum(part is not None for part in value.values())
            return 1
        return sum(
            count_values(
                field,
                value.get(name),
                object_name=name if value_kind(field) is None else object_name,
            )
            for name, field in schema_node["properties"].items()
        )

    return (
        count_values,
        duckdb_type,
        fit_to_struct,
        has_fixed_code_space,
        is_list,
        occurs,
        shape_of,
        value_kind,
    )


@app.cell(hide_code=True)
def _(is_list, occurs, shape_of, value_kind):
    # always there (1..1), but still a table of their own
    ALWAYS_PRESENT_TABLE_PATHS = {
        "conePenetrometerSurvey.parameters",
    }
    # general Observations & Measurements lists, not CPT data
    LISTS_WITHOUT_TABLE = {
        "conePenetrometerSurvey.sampledFeature",
        "conePenetrometerSurvey.relatedObservation",
        "conePenetrometerSurvey.relatedSamplingFeature",
        "conePenetrometerSurvey.parameter",
    }

    # in every BRO type that has a location; their values go to bro.location
    LOCATION_OBJECTS = [
        "standardizedLocation",
        "deliveredLocation",
        "deliveredVerticalPosition",
    ]

    def is_in_shared_table(path, schema_node):
        """Whether a table in the schema bro holds this field, or everything inside this object."""
        if path[0] == "registrationHistory":
            return True
        if path[0] not in LOCATION_OBJECTS:
            return False
        if len(path) == 1:
            return all(
                is_in_shared_table((*path, name), field)
                for name, field in schema_node["properties"].items()
            )
        return not path[1].endswith("Operator")

    def snake_case(name):
        return re.sub(
            r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])", "_", name
        ).lower()

    def becomes_table(path, object_node):
        fields = object_node["properties"].values()
        if path in ALWAYS_PRESENT_TABLE_PATHS:
            return True
        if occurs(object_node) != "0..1" or len(fields) == 1:
            return False
        is_small = len(fields) == 2 and all(value_kind(field) for field in fields)
        return not is_small

    def repeated_objects(schema):
        """The objects that occur in several places, and get a table in at least one of them."""
        gets_table = {}  # (name, shape): for each place, whether it gets a table there

        def visit(object_node, object_path):
            for name, field in object_node["properties"].items():
                path = (*object_path, name)
                contents = field["items"] if is_list(field) else field
                if (
                    value_kind(contents)
                    or is_in_shared_table(path, field)
                    or ".".join(path) in LISTS_WITHOUT_TABLE
                ):
                    continue
                gets_table.setdefault((name, shape_of(contents)), []).append(
                    is_list(field) or becomes_table(".".join(path), field)
                )
                visit(contents, path)

        visit(schema, ())
        return {
            same_object
            for same_object, places in gets_table.items()
            if len(places) > 1 and any(places)
        }

    def collect_tables(schema):
        """Every object or list that becomes a table, with the places where it occurs and the values that become its columns."""
        repeated = repeated_objects(schema)
        tables = []
        table_of_object = {}

        def add_table(path, schema_node, parent, occurs_in_parent, from_list):
            place = {
                "path": path,
                "parent_table": parent,
                "occurs": occurs_in_parent,
                "from_list": from_list,
            }
            same_object = (path[-1:], shape_of(schema_node))
            if same_object in table_of_object:
                table_of_object[same_object]["places"].append(place)
                return
            table = {"places": [place], "values": [], "objects_as_columns": []}
            tables.append(table)
            if path and (path[-1], same_object[1]) in repeated:
                table_of_object[same_object] = table
            collect_fields(schema_node, path, (), table)

        def collect_fields(object_node, object_path, path_in_table, table):
            for name, field in object_node["properties"].items():
                path = (*object_path, name)
                inside = (*path_in_table, name)
                if is_in_shared_table(path, field):
                    continue
                if is_list(field):
                    if ".".join(path) in LISTS_WITHOUT_TABLE:
                        continue
                    if value_kind(field["items"]):
                        table["values"].append((inside, field))
                    else:
                        add_table(
                            path, field["items"], table, occurs(field), from_list=True
                        )
                elif value_kind(field):
                    table["values"].append((inside, field))
                elif (
                    becomes_table(".".join(path), field)
                    or (name, shape_of(field)) in repeated
                ):
                    add_table(path, field, table, occurs(field), from_list=False)
                else:
                    if occurs(field) == "0..1" and len(field["properties"]) > 1:
                        table["objects_as_columns"].append(inside)
                    collect_fields(field, path, inside, table)

        add_table((), schema, None, "1..1", from_list=False)
        return tables

    def document_paths(table):
        """Every place in the document where the object of a table occurs."""
        paths = []
        for place in table["places"]:
            parent = place["parent_table"]
            if parent is None:
                return [()]
            inside_parent = place["path"][len(parent["places"][0]["path"]) :]
            paths += [(*path, *inside_parent) for path in document_paths(parent)]
        return paths

    def add_table_names(bro_type, tables):
        """The last part of the path, with parent names in front until every name is unique."""
        parts_used = [1] * len(tables)
        while True:
            names = [
                "_".join(map(snake_case, table["places"][0]["path"][-parts:]))
                or bro_type
                for table, parts in zip(tables, parts_used)
            ]
            uses = Counter(names)
            if max(uses.values()) == 1:
                break
            parts_used = [
                parts + (uses[name] > 1) for name, parts in zip(names, parts_used)
            ]
        for table, name in zip(tables, names):
            table["name"] = name

    def column_name(table, path_in_table, value_node):
        if value_kind(value_node) == "gmlLocation" and len(path_in_table) > 1:
            return snake_case(path_in_table[-2]), "location"
        if path_in_table[-1] == "timePosition" and len(path_in_table) > 1:
            return snake_case(path_in_table[-2]), "time"
        if path_in_table[:-1] in table["objects_as_columns"]:
            # whose number is it: boring_operator_chamber_of_commerce_number
            return "_".join(map(snake_case, path_in_table[-2:])), "object and field"
        return snake_case(path_in_table[-1]), "field"

    def parents_first(tables):
        """The tables in an order in which each comes after the tables that it points to."""
        ordered, names = [], {None}
        waiting = list(tables)
        while waiting:
            position = next(
                position
                for position, table in enumerate(waiting)
                if all(
                    (place["parent_table"] or {"name": None})["name"] in names
                    for place in table["places"]
                )
            )
            ordered.append(waiting.pop(position))
            names.add(ordered[-1]["name"])
        return ordered

    def is_inside(table, outer_table):
        return any(
            place["parent_table"] is outer_table
            or (place["parent_table"] and is_inside(place["parent_table"], outer_table))
            for place in table["places"]
        )

    def link_to_parent(parent, parents):
        """The columns that point to one of the parents: {our column: column in the key of the parent}."""
        key = parent["index_columns"]
        same_key = [
            other
            for other in parents
            if other is not parent and other["index_columns"] == key
        ]
        if all(is_inside(other, parent) for other in same_key):
            return {column: column for column in key}
        # two parents with the key soil_index: shell_fraction_soil_index says which one it is
        *outer_columns, last_column = key
        return {
            **{column: column for column in outer_columns},
            f"{parent['name']}_{last_column}": last_column,
        }

    def add_keys(table):
        """The primary key, and the columns that point to each parent."""
        places = table["places"]
        parents = [place["parent_table"] for place in places if place["parent_table"]]
        # a parent before the parents inside it: layer, then layer_component
        parents = sorted(
            parents,
            key=lambda parent: sum(is_inside(parent, other) for other in parents),
        )
        table["links"] = {
            parent["name"]: link_to_parent(parent, parents) for parent in parents
        }
        own_index = f"{table['name']}_index"
        if len(places) == 1:
            table["index_columns"] = [
                *(parents[0]["index_columns"] if parents else []),
                *([own_index] if places[0]["from_list"] else []),
            ]
            table["link_columns"] = []
            return
        assert len(table["links"]) == len(places), "two places in the same parent"
        table["index_columns"] = [own_index]
        table["link_columns"] = list(
            dict.fromkeys(column for link in table["links"].values() for column in link)
        )
        for place in places:
            # a soil in a thin stratum points to the thin stratum, and to the layer around it
            place["link"] = {
                column: key_column
                for parent in parents
                if parent is place["parent_table"]
                or is_inside(place["parent_table"], parent)
                for column, key_column in table["links"][parent["name"]].items()
            }

    def add_column_names(table):
        named_values = [
            (*column_name(table, inside, node), inside, node)
            for inside, node in table["values"]
        ]
        uses = Counter(name for name, *_ in named_values)
        uses.update(
            ["object_hash", "bro_id", *table["index_columns"], *table["link_columns"]]
        )
        # begin_position says too little next to valid_time_begin_position
        uses.update(
            snake_case(inside[-1])
            for inside, _ in table["values"]
            if inside[:-1] in table["objects_as_columns"]
        )
        table["named_values"] = []
        for name, rule, inside, node in named_values:
            # bro_id is always the ID of the entry itself, so any other one gets its object in front
            path = (*table["places"][0]["path"], *inside)
            if uses[name] > 1 and path != ("broId",):
                object_name = (table["name"], *path)[-2]
                name, rule = f"{snake_case(object_name)}_{name}", "name in use: prefix"
            table["named_values"].append((name, rule, inside, node))

    def plan_tables(bro_type, schema):
        tables = collect_tables(schema)
        add_table_names(bro_type, tables)
        tables = parents_first(tables)
        for table in tables:
            add_keys(table)
            add_column_names(table)
            table["paths"] = document_paths(table)
        return tables

    return LISTS_WITHOUT_TABLE, LOCATION_OBJECTS, plan_tables, snake_case


@app.cell(hide_code=True)
def _(has_fixed_code_space, is_list, value_kind):
    def sql_path(struct, *names):
        """A path into a STRUCT, with quotes where a name needs them: "fraction0to0.2um"."""
        quoted_names = [
            name if re.fullmatch(r"[A-Za-z_]\w*", name) else f'"{name}"'
            for name in names
        ]
        return ".".join([struct, *quoted_names])

    def column_parts(column, value_node, source, object_name):
        """The columns that one value becomes, each with the SQL that fills it."""
        if is_list(value_node):
            item = value_node["items"]
            if value_kind(item) == "code" and has_fixed_code_space(item):
                source = f"list_transform({source}, lambda item: item.code)"
            return [(column, source)]
        kind = value_kind(value_node)
        if kind == "gmlLocation":
            point = f"ST_Point({source}.x, {source}.y)"
            if object_name == "standardizedLocation":
                return [(column, f"{point}::GEOMETRY('EPSG:4258')")]
            return [(column, point), (f"{column}_epsg", f"{source}.epsg")]
        if kind == "code":
            code_space = (f"{column}_code_space", f"{source}.codeSpace")
            return [
                (column, f"{source}.code"),
                *([] if has_fixed_code_space(value_node) else [code_space]),
            ]
        if kind == "measure":
            return [(column, f'{source}."value"'), (f"{column}_uom", f"{source}.uom")]
        if kind == "date or voidReason":
            return [
                (column, f"{source}.date"),
                (f"{column}_void_reason", f"{source}.voidReason"),
            ]
        return [(column, source)]

    def source_of(place):
        """Where the object or list at one place is, in what its parent table reads from."""
        parent = place["parent_table"]
        inside_parent = place["path"][len(parent["places"][0]["path"]) :]
        return sql_path(parent["row"], *inside_parent)

    def select_place(table, place):
        """The objects at one of the places of a table, with the columns that point to its parents."""
        parent, source = place["parent_table"], source_of(place)
        selected = [
            "object_hash",
            *(
                column if column == key_column else f"{key_column} AS {column}"
                for column, key_column in place["link"].items()
            ),
            f"{f'generate_subscripts({source}, 1)' if place['from_list'] else 1} AS place_in_list",
            f"{f'unnest({source})' if place['from_list'] else source} AS {table['name']}",
        ]
        return (
            "SELECT "
            + ", ".join(selected)
            + f"\n    FROM {parent['read_from']}"
            + ("" if place["from_list"] else f"\n    WHERE {source} IS NOT NULL")
        )

    def rows_from_list(table):
        """One row per item of a list."""
        (place,) = table["places"]
        parent, source = place["parent_table"], source_of(place)
        *parent_indexes, index_column = table["index_columns"]
        selected = [
            "object_hash",
            *parent_indexes,
            f"generate_subscripts({source}, 1) AS {index_column}",
            f"unnest({source}) AS {table['name']}",
        ]
        return (
            "SELECT\n    " + ",\n    ".join(selected) + f"\nFROM {parent['read_from']}"
        )

    def rows_from_places(table):
        """One row per object, from every place where it occurs, numbered within the document."""
        order = ", ".join(
            [
                *(f"{column} NULLS FIRST" for column in table["link_columns"]),
                "place_in_list",
            ]
        )
        places = "\n    UNION ALL BY NAME\n    ".join(
            select_place(table, place) for place in table["places"]
        )
        return f"""SELECT
        row_number() OVER (PARTITION BY object_hash ORDER BY {order}) AS {table["index_columns"][0]},
        * EXCLUDE (place_in_list)
    FROM (
        {places}
    )"""

    def add_sql(bro_type, table):
        """The SQL that puts the objects of a table in rows, if it needs that, and the SQL that fills the table."""
        places = table["places"]
        parents = [place["parent_table"] for place in places if place["parent_table"]]
        # the SQL of the tables above it, each statement once
        table["rows_sql"] = list(
            dict.fromkeys(sql for parent in parents for sql in parent["rows_sql"])
        )
        table["has_own_rows"] = len(places) > 1 or places[0]["from_list"]
        if not parents:
            table["row"] = "registration_object"
            table["read_from"] = f"{bro_type}_documents"
        elif table["has_own_rows"]:
            rows = rows_from_places(table) if len(places) > 1 else rows_from_list(table)
            table["row"] = table["name"]
            table["read_from"] = f"{bro_type}_lists.{table['name']}"
            table["rows_sql"].append(f"CREATE TABLE {table['read_from']} AS\n{rows}")
        else:
            table["row"], table["read_from"] = (
                source_of(places[0]),
                parents[0]["read_from"],
            )

        table["columns"] = [
            {
                "from": ".".join(inside),
                "paths": [(*path, *inside) for path in table["paths"]],
                "column": part,
                "rule": rule,
                "sql": sql,
            }
            for column, rule, inside, node in table["named_values"]
            for part, sql in column_parts(
                column,
                node,
                sql_path(table["row"], *inside),
                object_name=(None, *places[0]["path"], *inside)[-2],
            )
        ]
        selected = [
            "object_hash",
            *table["index_columns"],
            *table["link_columns"],
            *(
                f'{column["sql"]} AS "{column["column"]}"'
                for column in table["columns"]
            ),
        ]
        is_optional_object = parents and not table["has_own_rows"]
        table["select_sql"] = (
            "SELECT\n    "
            + ",\n    ".join(selected)
            + f"\nFROM {table['read_from']}"
            + (f"\nWHERE {table['row']} IS NOT NULL" if is_optional_object else "")
        )

    def create_table_sql(bro_type, table, types):
        """The CREATE TABLE, with its primary key and a foreign key for each parent."""

        def key(columns):
            return ", ".join(["object_hash", *columns])

        parts = [
            *(f'"{name}" {column_type}' for name, column_type in types.items()),
            f"PRIMARY KEY ({key(table['index_columns'])})",
            *(
                f"FOREIGN KEY ({key(link)}) REFERENCES {bro_type}.{parent} ({key(link.values())})"
                for parent, link in table["links"].items()
            ),
        ]
        return (
            f"CREATE TABLE {bro_type}.{table['name']} (\n    "
            + ",\n    ".join(parts)
            + "\n)"
        )

    def create_tables(bro_type, planned_tables):
        """Create and fill the tables of one BRO type, and describe each of them."""
        for schema_name in (bro_type, f"{bro_type}_lists"):
            duckdb.execute(f"DROP SCHEMA IF EXISTS {schema_name} CASCADE")
            duckdb.execute(f"CREATE SCHEMA {schema_name}")
        created_tables = {}
        for table in planned_tables:
            add_sql(bro_type, table)
            if table["has_own_rows"]:
                duckdb.execute(table["rows_sql"][-1])
            relation = duckdb.sql(table["select_sql"])
            types = dict(zip(relation.columns, map(str, relation.types)))
            table["table_sql"] = [
                create_table_sql(bro_type, table, types),
                f"INSERT INTO {bro_type}.{table['name']}\n{table['select_sql']}",
            ]
            for statement in table["table_sql"]:
                duckdb.execute(statement)
            filled_cells = [
                f'coalesce(sum(len("{column["column"]}")), 0)'
                if types[column["column"]].endswith("[]")
                else f'count("{column["column"]}")'
                for column in table["columns"]
            ]
            ((row_count, value_count),) = duckdb.sql(
                f"SELECT count(*), {' + '.join(filled_cells) or 0} FROM {bro_type}.{table['name']}"
            ).fetchall()
            created_tables[table["name"]] = {
                "paths": [".".join(path) for path in table["paths"]],
                # how often the object occurs in each of its parents
                "parents": {
                    place["parent_table"]["name"]: place["occurs"]
                    for place in table["places"]
                    if place["parent_table"]
                },
                "index_columns": table["index_columns"],
                "link_columns": table["link_columns"],
                "columns": table["columns"],
                "types": types,
                "sql": [*table["rows_sql"], *table["table_sql"]],
                "row_count": row_count,
                "value_count": value_count,
            }
        return created_tables

    def geometry_as_text(relation):
        """The rows as a dataframe, with geometries as text so they can be read."""
        columns = [
            f'"{name}"::VARCHAR AS "{name}"'
            if str(column_type).startswith("GEOMETRY")
            else f'"{name}"'
            for name, column_type in zip(relation.columns, relation.types)
        ]
        return relation.project(", ".join(columns)).pl()

    return column_parts, create_tables, geometry_as_text


@app.cell(hide_code=True)
def _(
    LISTS_WITHOUT_TABLE,
    LOCATION_OBJECTS,
    bro_schemas,
    bro_tables,
    is_list,
    occurs,
    value_kind,
):
    def tree_lines(node, children_of, indent=""):
        """(label, node) for everything below a node, drawn as a tree. `children_of` gives (name, node)."""
        children = children_of(node)
        lines = []
        for position, (name, child) in enumerate(children, start=1):
            is_last = position == len(children)
            lines.append((indent + ("└── " if is_last else "├── ") + name, child))
            lines += tree_lines(
                child, children_of, indent + ("    " if is_last else "│   ")
            )
        return lines

    def document_tree_text(bro_type):
        """Every object and list in a BRO type, with the table that gets its values."""
        table_of_path = {
            path: f"{bro_type}.{name}"
            for name, table in bro_tables[bro_type].items()
            for path in table["paths"]
        }
        main_table = f"{bro_type}.{bro_type}"

        def parts_inside(part):
            parts = []
            for name, field in part["contents"].get("properties", {}).items():
                if value_kind(field) and not is_list(field):
                    continue
                path = f"{part['path']}.{name}".lstrip(".")
                contents = field["items"] if is_list(field) else field
                if value_kind(contents):  # a list of single values has no parts
                    contents = {}
                table = table_of_path.get(path, part["table"])
                goes_to = table
                if path in LOCATION_OBJECTS:
                    table, goes_to = main_table, "bro.location"
                elif path == "registrationHistory":
                    goes_to = "bro.registration_history"
                elif path in LISTS_WITHOUT_TABLE:
                    contents, goes_to = {}, "no table"
                parts.append(
                    (
                        name,
                        {
                            "path": path,
                            "contents": contents,
                            "occurs": occurs(field),
                            "table": table,
                            "goes_to": goes_to,
                        },
                    )
                )
            return parts

        document = {
            "path": "",
            "contents": bro_schemas[bro_type],
            "occurs": "",
            "table": main_table,
            "goes_to": main_table,
        }
        lines = [(bro_type.upper(), document), *tree_lines(document, parts_inside)]
        width = max(len(label) for label, _ in lines)
        return "\n".join(
            f"{label:<{width}}  {part['occurs']:<8}  → {part['goes_to']}"
            for label, part in lines
        )

    return document_tree_text, tree_lines


@app.cell(hide_code=True)
def _(BRO_TYPES, bro_documents, bro_schemas, duckdb_type, fit_to_struct):
    duckdb.execute("INSTALL spatial; LOAD spatial;")

    def without_empty_fields(value):
        if isinstance(value, dict):
            return {
                name: without_empty_fields(field)
                for name, field in value.items()
                if field is not None and field != []
            }
        if isinstance(value, list):
            return [without_empty_fields(item) for item in value]
        return value

    def object_hash(document):
        """The key of an object. docs/relational-schema.md says how it is made."""
        values = {name: field for name, field in document.items() if name != "warnings"}
        return hashlib.sha256(rfc8785.dumps(without_empty_fields(values))).hexdigest()

    # one row per object: <bro_type>_documents(object_hash, registration_object <bro_type>_struct)
    for _bro_type in BRO_TYPES:
        duckdb.execute(f"DROP TABLE IF EXISTS {_bro_type}_documents")
        duckdb.execute(
            f"CREATE OR REPLACE TYPE {_bro_type}_struct AS {duckdb_type(bro_schemas[_bro_type])}"
        )
        duckdb.execute(
            f"CREATE TABLE {_bro_type}_documents (object_hash VARCHAR PRIMARY KEY, registration_object {_bro_type}_struct)"
        )
        for _document in bro_documents[_bro_type]:
            duckdb.execute(
                f"INSERT INTO {_bro_type}_documents SELECT $object_hash, $document::JSON::{_bro_type}_struct",
                {
                    "object_hash": object_hash(_document),
                    "document": json.dumps(
                        fit_to_struct(bro_schemas[_bro_type], _document)
                    ),
                },
            )
    documents_are_stored = True
    return (documents_are_stored,)


@app.cell(hide_code=True)
def _(
    BRO_TYPES,
    bro_schemas,
    create_tables,
    documents_are_stored,
    plan_tables,
):
    assert documents_are_stored
    bro_tables = {
        bro_type: create_tables(
            bro_type,
            plan_tables(
                bro_type,
                bro_schemas[bro_type],
            ),
        )
        for bro_type in BRO_TYPES
    }

    def tables_with_rows(bro_type):
        return [
            name for name, table in bro_tables[bro_type].items() if table["row_count"]
        ]

    return bro_tables, tables_with_rows


if __name__ == "__main__":
    app.run()

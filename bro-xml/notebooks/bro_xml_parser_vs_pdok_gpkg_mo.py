# /// script
# requires-python = ">=3.12"
# dependencies = [
#     "marimo>=0.26.1",
#     "bro-xml-parser",
#     "duckdb>=2.0",
#     "polars[pyarrow]>=1.30",
#     "numpy==2.5.5",
# ]
#
# [tool.uv.sources]
# bro-xml-parser = { path = "../python-parser", editable = true }
# ///

import marimo

__generated_with = "0.26.1"
app = marimo.App(width="medium")

with app.setup:
    import re
    from collections import Counter
    from pathlib import Path

    import bro_xml_parser
    import duckdb
    import marimo as mo
    import polars as pl


@app.cell(hide_code=True)
def _():
    mo.md("""
    # `bro_xml_parser`'s tables compared to PDOK's GeoPackage tables

    PDOK publishes a GeoPackage with every entry of a BRO registration type. This notebook looks for every column of those GeoPackages in the tables of `bro_xml_parser`, and then shows how the tables differ.

    It compares names, without capitals and underscores, for each BRO registration type. It doesn't compare the values.
    """)


@app.cell
def _():
    # DuckDB copies of PDOK's GeoPackages. PDOK has none for GLD and FRD.
    PDOK_FILES = {
        "cpt": "brocptvolledigeset_v2_0",
        "bhrgt": "brobhrgtvolledigeset",
        "bhrg": "brobhrgvolledigeset",
        "gmw": "brogmwvolledigeset_v2_0",
        "gmn": "brogmn",
        "gar": "brogarvolledigeset",
    }
    PDOK_DIR = Path.home() / "Bedrock.engineer/bedrock-cloud/Data/BRO"

    # the same value under another name: PDOK's column, our column
    OTHER_NAMES = {
        "applied_transformation": "coordinate_transformation",
        "crs": "delivered_location_epsg",
        "standardized_location": "standardized_location_x",
        "start_time": "phenomenon_time",
        "x_or_lon": "delivered_location_x",
        "y_or_lat": "delivered_location_y",
    }
    return OTHER_NAMES, PDOK_DIR, PDOK_FILES


@app.cell
def _(PDOK_DIR, PDOK_FILES):
    def pdok_columns(bro_registration_type, keys=False):
        """The table and name of every column in PDOK's GeoPackage: the keys, or the others."""
        file = PDOK_DIR / f"{PDOK_FILES[bro_registration_type]}.duckdb"
        with duckdb.connect(file, read_only=True) as connection:
            columns = connection.execute("""
                select table_name, column_name
                from duckdb_columns()
                semi join duckdb_tables() using (database_name, table_name)
                where table_name <> 'nga_properties'
                order by table_name, column_index
            """).fetchall()
        return [
            (table, column)
            for table, column in columns
            if column.endswith(("_pk", "_fk")) == keys
        ]

    def our_names(bro_registration_type):
        """The name of every column in our tables, and of the object property it comes from."""
        for table in bro_xml_parser.relational_schema(bro_registration_type)["tables"]:
            for column in table["columns"]:
                yield column["name"]
                yield column.get("objectPath", "").rpartition("/")[2]

    def object_properties(node):
        """The name of every object property in an object schema."""
        if isinstance(node, dict):
            yield from node.get("properties", {})
            node = list(node.values())
        if isinstance(node, list):
            for item in node:
                yield from object_properties(item)

    def comparable(name):
        """`inclinationEWBefore` and `inclination_ewbefore` are the same name."""
        return re.sub(r"[\W_]", "", name).lower()

    return comparable, object_properties, our_names, pdok_columns


@app.cell
def _(
    OTHER_NAMES,
    PDOK_DIR,
    PDOK_FILES,
    comparable,
    object_properties,
    our_names,
    pdok_columns,
):
    _missing_files = [
        f"{file}.duckdb"
        for file in PDOK_FILES.values()
        if not (PDOK_DIR / f"{file}.duckdb").exists()
    ]
    mo.stop(
        bool(_missing_files),
        mo.md(f"**Not in `{PDOK_DIR}`:** {', '.join(_missing_files)}"),
    )

    def compare(bro_registration_type):
        """Every column of PDOK, with where we have it."""
        ours = {comparable(name) for name in our_names(bro_registration_type)}
        in_xml = {
            comparable(name)
            for name in object_properties(
                bro_xml_parser.object_schema(bro_registration_type)
            )
        }
        for table, column in pdok_columns(bro_registration_type):
            if comparable(column) in ours:
                found = "same name"
            elif comparable(OTHER_NAMES.get(column, "")) in ours - {""}:
                found = "other name"
            elif comparable(column) in in_xml:
                found = "missing"
            else:
                found = "not in the XML"
            yield {
                "BRO registration type": bro_registration_type,
                "PDOK table": table,
                "PDOK column": column,
                "in our tables": found,
            }

    comparison = pl.DataFrame(
        [
            row
            for bro_registration_type in PDOK_FILES
            for row in compare(bro_registration_type)
        ]
    )
    return (comparison,)


@app.cell(hide_code=True, expand_output=True)
def _(comparison):
    _missing = comparison.filter(pl.col("in our tables") == "missing")
    _not_in_xml = comparison.filter(pl.col("in our tables") == "not in the XML")
    mo.vstack(
        [
            mo.md(
                "## The answer\n\n"
                + (
                    "**No.** Every column that is also in the XML is in our tables."
                    if _missing.is_empty()
                    else f"**Yes, {_missing.height}**, see `missing`."
                )
            ),
            comparison.pivot(
                "in our tables",
                index="BRO registration type",
                values="PDOK column",
                aggregate_function="len",
            ).fill_null(0),
            mo.md(
                f"**{_not_in_xml.height} columns are not in the XML at all**, so a parser can't give them:"
            ),
            _not_in_xml.drop("in our tables"),
            mo.accordion({"Every column": mo.ui.table(comparison, selection=None)}),
        ]
    )


@app.cell
def _(OTHER_NAMES, PDOK_FILES, comparable, pdok_columns):
    def our_columns(bro_registration_type):
        """Every column of ours: its table, the objects it is in, and its possible names."""
        paths = {}  # the paths of the object of each table
        for table in bro_xml_parser.relational_schema(bro_registration_type)["tables"]:
            paths[table["name"]] = [
                parent + (foreign_key.get("objectPath") or table["objectPath"])
                for foreign_key in table.get("foreignKeys", [])
                for parent in paths[foreign_key["references"]["table"]]
            ] or [""]
            for path in paths[table["name"]]:
                for column in table["columns"]:
                    if "objectPath" in column:
                        *objects, name = (path + column["objectPath"]).split("/")
                        yield (
                            table["name"],
                            {comparable(part) for part in objects},
                            {comparable(name), comparable(column["name"])},
                        )

    def compare_tables(bro_registration_type):
        """Every table of PDOK that has columns, with our table that holds the same object."""
        pdok_tables = {}
        for table, column in pdok_columns(bro_registration_type):
            names = pdok_tables.setdefault(table, set())
            names |= {comparable(column), comparable(OTHER_NAMES.get(column, column))}
        parents = {}
        for table, key in pdok_columns(bro_registration_type, keys=True):
            if key.endswith("_fk"):
                parents.setdefault(table, set()).add(
                    comparable(key.removesuffix("_fk"))
                )
        ours = list(our_columns(bro_registration_type))
        # our tables by the name of their object, and by their own name
        our_tables = {
            comparable(
                bro_registration_type + table.get("objectPath", "").rpartition("/")[2]
            ): table["name"]
            for table in bro_xml_parser.relational_schema(bro_registration_type)[
                "tables"
            ]
        }
        our_tables |= {comparable(table): table for table, _, _ in ours}

        def our_table(table, names):
            if "qualityregime" in names:  # only the main table has one
                return bro_registration_type
            if same_name := our_tables.get(
                comparable(f"{bro_registration_type}_{table}")
            ):
                return same_name
            # our table with most of its columns: in the same object, or else in its parent
            shared = [row for row in ours if row[2] & names]
            in_object = [row for row in shared if comparable(table) in row[1]]
            in_parent = [row for row in shared if parents.get(table, set()) & row[1]]
            most = Counter(row[0] for row in in_object or in_parent or shared)
            return max(most, key=most.get, default=None)

        found = {table: our_table(table, names) for table, names in pdok_tables.items()}
        times = Counter(found.values())
        for table, found_table in found.items():
            same_name = our_tables.get(comparable(f"{bro_registration_type}_{table}"))
            is_main = "qualityregime" in pdok_tables[table]
            if found_table is None:
                in_ours = "not in the XML"
            elif is_main or same_name or times[found_table] == 1:
                in_ours = "a table too"
            else:
                in_ours = "columns in another table"
            yield {
                "BRO registration type": bro_registration_type,
                "PDOK table": table,
                "in ours": in_ours,
                "our table": found_table,
            }

    table_comparison = pl.DataFrame(
        [
            row
            for bro_registration_type in PDOK_FILES
            for row in compare_tables(bro_registration_type)
        ]
    )
    return (table_comparison,)


@app.cell(hide_code=True)
def _(PDOK_FILES, table_comparison):
    _our_tables = pl.DataFrame(
        {
            "BRO registration type": list(PDOK_FILES),
            "our tables": [
                len(bro_xml_parser.relational_schema(bro_registration_type)["tables"])
                for bro_registration_type in PDOK_FILES
            ],
        }
    )
    table_bro_registration_type = mo.ui.dropdown(
        list(PDOK_FILES), value="cpt", label="BRO registration type"
    )
    mo.vstack(
        [
            mo.md("""
    ## How the tables differ

    - **PDOK gives nearly every object a table of its own**, even when there is always exactly one. Every CPT has one `trajectory`, for example. In PDOK that is a table with one row for each CPT, and in ours it is two columns in `cpt`.
    - **PDOK needs three joins to find the delivered location**: `delivered_location`, `bro_location` and `bro_point`. Ours is in the main table.
    - **The keys differ.** PDOK numbers the rows (`_pk` and `_fk`). Ours start with `object_hash`, so the same data always gets the same key.
    """),
            table_comparison.group_by("BRO registration type", maintain_order=True)
            .agg(
                pl.len().alias("PDOK tables"),
                (pl.col("in ours") == "a table too").sum().alias("a table in ours too"),
                (pl.col("in ours") == "columns in another table")
                .sum()
                .alias("columns in ours"),
                (pl.col("in ours") == "not in the XML").sum().alias("not in the XML"),
            )
            .join(_our_tables, on="BRO registration type", maintain_order="left"),
            mo.md(
                "PDOK's tables without columns of their own, only keys, are not counted."
            ),
            table_bro_registration_type,
        ]
    )
    return (table_bro_registration_type,)


@app.cell(hide_code=True)
def _(table_bro_registration_type, table_comparison):
    mo.ui.table(
        table_comparison.filter(
            pl.col("BRO registration type") == table_bro_registration_type.value
        ).drop("BRO registration type"),
        selection=None,
        page_size=80,
    )


if __name__ == "__main__":
    app.run()

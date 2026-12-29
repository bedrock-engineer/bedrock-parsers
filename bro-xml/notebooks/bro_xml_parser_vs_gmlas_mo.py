# /// script
# requires-python = ">=3.12"
# dependencies = [
#     "marimo>=0.26.1",
#     "bro-xml-parser",
#     "polars[pyarrow]>=1.30",
#     "py-rattler>=0.30",
# ]
#
# [tool.uv.sources]
# bro-xml-parser = { path = "../python-parser", editable = true }
# ///

import marimo

__generated_with = "0.26.1"
app = marimo.App(width="medium")

with app.setup:
    import os
    import re
    import sqlite3
    import subprocess
    import tempfile
    from concurrent.futures import ThreadPoolExecutor
    from contextlib import closing
    from pathlib import Path

    import bro_xml_parser
    import marimo as mo
    import polars as pl
    import rattler


@app.cell(hide_code=True)
def _():
    mo.md("""
    # `bro_xml_parser`'s tables compared to GDAL's GMLAS tables

    [GMLAS](https://gdal.org/en/stable/drivers/vector/gmlas.html) is a GDAL driver that reads any XML file as related tables, as long as it has an XSD. This notebook reads the test files of this repo with GMLAS and with `bro_xml_parser`. It looks for every value of the one in the tables of the other, and then shows how the tables differ.

    It compares where a column comes from in the XML (its XPath), for the columns that have a value in at least one test file. It doesn't compare the values themselves.
    """)


@app.cell(hide_code=True)
def _():
    mo.md("""
    ## Read the test files with GMLAS

    GMLAS needs a GDAL that was built with the Xerces library. The GDAL inside the packages on PyPI, such as `pyogrio`, `fiona` and `rasterio`, is not. The one from conda-forge is, so the next cell installs that (about 75 MB, once) in `.cache/gdal` of this repo. It has no effect on another GDAL on your computer.
    """)


@app.cell
async def _():
    _folder = mo.notebook_dir().parents[1] / ".cache/gdal"
    gdal = _folder / "Library" if os.name == "nt" else _folder

    if not (gdal / "share/gdal/gmlasconf.xml").exists():
        _packages = await rattler.solve(
            sources=["conda-forge"],
            specs=["libgdal-core 3.13.*"],
            virtual_packages=rattler.VirtualPackage.detect(),
        )
        await rattler.install(records=_packages, target_prefix=_folder)
    return (gdal,)


@app.cell
def _(gdal):
    def read_with_gmlas(file, folder):
        """Turns a BRO-XML file into a SQLite database in the folder, with GMLAS."""
        # one test file has https in the namespaces of BRO. GMLAS then skips most of it
        xml = file.read_text("utf-8").replace(
            "https://www.broservices.nl/xsd/", "http://www.broservices.nl/xsd/"
        )
        copy = folder / file.name
        copy.write_text(xml, "utf-8")

        # the XSD of the version that the file uses, such as dscpt/1.1
        version = re.search(r'"http://www\.broservices\.nl/xsd/(ds[^"]+)"', xml)[1]
        schema = bro_xml_parser.object_schema(file.parent.name)
        messages = schema["bedrock:source"]["xsd"].rpartition("/")[2]
        xsd = f"https://schema.broservices.nl/xsd/{version}/{messages}"

        # not with REMOVE_UNUSED_LAYERS or REMOVE_UNUSED_FIELDS: those also drop rows with data
        database = copy.with_suffix(".sqlite")
        subprocess.run(
            [gdal / "bin/ogr2ogr", "-f", "SQLite", database, f"GMLAS:{copy}"]
            + ["-oo", f"XSD={xsd}", "-oo", "EXPOSE_METADATA_LAYERS=YES"],
            env={**os.environ, "GDAL_DATA": str(gdal / "share/gdal")},
            check=True,
            capture_output=True,
        )
        return database

    def gmlas_tables(database):
        """Every table that GMLAS made of a file, with its rows and the XPath of its columns."""
        with closing(sqlite3.connect(database)) as connection:
            fields = pl.read_database(
                "select layer_name, field_name, field_xpath, field_category from _ogr_fields_metadata",
                connection,
                infer_schema_length=None,
            )
            for (name,) in connection.execute(
                "select layer_name from _ogr_layers_metadata"
            ).fetchall():
                rows = pl.read_database(
                    f'select * from "{name}"', connection, infer_schema_length=None
                )
                yield name, rows, fields.filter(pl.col("layer_name") == name)

    return gmlas_tables, read_with_gmlas


@app.cell
def _(gmlas_tables, read_with_gmlas):
    files = sorted((mo.notebook_dir().parent / "testdata").glob("*/*.xml"))

    with tempfile.TemporaryDirectory() as _folder, ThreadPoolExecutor() as _threads:
        _databases = _threads.map(
            lambda file: read_with_gmlas(file, Path(_folder)), files
        )
        gmlas = {
            file: list(gmlas_tables(database))
            for file, database in zip(files, _databases)
        }

    ours = {
        registration_type: bro_xml_parser.to_arrow(
            [file for file in files if file.parent.name == registration_type]
        )
        for registration_type in bro_xml_parser.types()
    }
    return files, gmlas, ours


@app.cell(hide_code=True)
def _():
    mo.md("""
    ## Find the same columns

    GMLAS gives the XPath of each of its columns. For ours, the object schema has it. A column of GMLAS is the same as ours when both come from the same element. A few of ours come from the same element, such as the `x`, `y` and `epsg` of a location.
    """)


@app.cell
def _(gmlas, ours):
    def object_xpaths(registration_type):
        """The XPaths of every object property, by its path in the object."""
        schema = bro_xml_parser.object_schema(registration_type)
        xpaths = {}

        def walk(node, path, parents):
            for name, child in node.get("properties", {}).items():
                steps = (
                    child["bedrock:decoder"]["values"]  # a block of CSV
                    if "bedrock:decoder" in child
                    else child.get("bedrock:at") or child.get("bedrock:each")
                )
                if steps:
                    xpaths[f"{path}/{name}"] = [
                        parent + step.removeprefix(".")
                        for parent in parents
                        for step in steps.split(" | ")
                    ]
                    walk(
                        child.get("items", child),
                        f"{path}/{name}",
                        xpaths[f"{path}/{name}"],
                    )

        prefix = next(
            prefix
            for prefix, uri in schema["bedrock:namespaces"].items()
            if "/xsd/ds" in uri
        )
        walk(
            schema,
            "",
            [f"/{prefix}:{name}" for name in schema["bro:registrationObjects"]],
        )
        return xpaths

    def our_columns(registration_type):
        """Every column of ours that has a value in the test files, with its XPaths."""
        xpaths = object_xpaths(registration_type)
        paths = {}  # the paths of the object of each table
        for table in bro_xml_parser.relational_schema(registration_type)["tables"]:
            name = table["name"]
            paths[name] = [
                parent + (foreign_key.get("objectPath") or table["objectPath"])
                for foreign_key in table.get("foreignKeys", [])
                for parent in paths[foreign_key["references"]["table"]]
            ] or [""]
            for column in table["columns"]:
                values = ours[registration_type][name][column["name"]].to_pylist()
                if "objectPath" not in column or all(v in (None, []) for v in values):
                    continue
                full_paths = [path + column["objectPath"] for path in paths[name]]
                # `/researchReportDate/voidReason` is in the element of `/researchReportDate`
                found = [
                    xpath
                    for path in full_paths
                    for xpath in xpaths.get(path)
                    or xpaths.get(path.rpartition("/")[0], [])
                ]
                if (
                    found
                ):  # `registration_object` is the name of an element, not a value
                    yield {
                        "BRO registration type": registration_type,
                        "our table": name,
                        "our column": column["name"],
                        "XPaths": found,
                    }

    def gmlas_columns():
        """Every column of GMLAS that has a value in the test files, without its keys."""
        for file, tables in gmlas.items():
            for table, rows, fields in tables:
                for _, name, xpath, category in fields.iter_rows():
                    if category != "REGULAR" or name not in rows.columns:
                        continue
                    values = rows[name].drop_nulls()
                    if len(values):
                        yield {
                            "BRO registration type": file.parent.name,
                            "GMLAS table": table,
                            "GMLAS column": name,
                            "XPath": xpath,
                            "example": str(values[0]),
                        }

    our_column_list = pl.DataFrame(
        [row for registration_type in ours for row in our_columns(registration_type)]
    )
    gmlas_column_list = pl.DataFrame(list(gmlas_columns())).unique(
        ["BRO registration type", "GMLAS table", "GMLAS column"],
        keep="first",
        maintain_order=True,
    )
    return gmlas_column_list, our_column_list


@app.cell
def _(gmlas_column_list, our_column_list):
    # what GMLAS has as a column of its own, but is part of an element that we read as one value
    VALUE_PARTS = r"/(@uom|@codeSpace|@srsName|gml:pos|brocom:(date|year|yearMonth|voidReason)|\*)$"

    _elements = gmlas_column_list.with_columns(
        element=pl.col("XPath").str.replace(VALUE_PARTS, "")
    )
    # GMLAS's XPath can start halfway: `gml:TimeInstant/gml:timePosition`
    pairs = (
        our_column_list.with_row_index("ours")
        .explode("XPaths")
        .join(_elements.with_row_index("gmlas"), on="BRO registration type")
        .filter(
            pl.col("XPaths").str.ends_with("/" + pl.col("element"))
            # a column with a piece of XML has everything that is in it
            | (
                pl.col("example").str.starts_with("<")
                & pl.col("XPaths").str.contains(
                    "/" + pl.col("element") + "/", literal=True
                )
            )
        )
    )
    _is_text = pl.col("example").str.starts_with("<") | pl.col("XPaths").str.ends_with(
        ":values"
    )

    our_comparison = (
        our_column_list.with_row_index("ours")
        .join(pairs.group_by("ours").agg(text=_is_text.all()), on="ours", how="left")
        .select(
            "BRO registration type",
            "our table",
            "our column",
            pl.when(pl.col("text").is_null())
            .then(pl.lit("missing"))
            .when("text")
            .then(pl.lit("inside a text"))
            .otherwise(pl.lit("a column too"))
            .alias("in GMLAS"),
        )
    )
    gmlas_comparison = (
        gmlas_column_list.with_row_index("gmlas")
        .with_columns(
            pl.when(pl.col("XPath").str.contains("/(@uom|@codeSpace)$"))
            .then(pl.lit("unit or code list"))
            .when(~pl.col("gmlas").is_in(pairs["gmlas"].unique().implode()))
            .then(pl.lit("missing"))
            .otherwise(pl.lit("the same value"))
            .alias("in our tables")
        )
        .drop("gmlas")
    )
    return gmlas_comparison, our_comparison, pairs


@app.cell(hide_code=True)
def _(gmlas_comparison, our_comparison):
    def count_by_type(comparison, status):
        """The number of columns of each status, for each BRO registration type."""
        return comparison.pivot(
            status,
            index="BRO registration type",
            values=comparison.columns[1],
            aggregate_function="len",
        ).fill_null(0)

    _missing = our_comparison.filter(pl.col("in GMLAS") == "missing")
    mo.vstack(
        [
            mo.md(f"""
    ## What does GMLAS miss?

    **GMLAS misses {_missing.height} of our {our_comparison.height} columns, and they are the measurements.** BRO writes the measurements of a CPT, and those of the lab tests of a BHR-GT, as a block of CSV inside the XML. In BRO's XSD, that is an element for other elements that may also have text between them (mixed content). GMLAS leaves that text out, without a warning.

    Two other BRO registration types have their measurements in GMLAS, but as one text that you still have to parse (`inside a text`): an FRD as CSV, and a GLD as XML.
    """),
            count_by_type(our_comparison, "in GMLAS"),
            mo.ui.table(
                _missing.group_by("our table", maintain_order=True).agg(
                    pl.col("our column")
                    .str.join(", ")
                    .alias("columns that GMLAS misses")
                ),
                selection=None,
                wrapped_columns=["columns that GMLAS misses"],
            ),
            mo.accordion(
                {
                    "Every column of ours": mo.ui.table(our_comparison, selection=None),
                }
            ),
        ]
    )
    return (count_by_type,)


@app.cell(hide_code=True)
def _(count_by_type, gmlas_comparison):
    _missing = gmlas_comparison.filter(pl.col("in our tables") == "missing")
    mo.vstack(
        [
            mo.md("""
    ## What do we miss?

    **No measurement or other data of the BRO entry.** What only GMLAS has is about the XML itself, such as the `gml:id` of an element, the number of rows in a block of CSV (`swe:value`), or the default value of an attribute that isn't in the file.

    `unit or code list` is the unit of a number, or the name of the code list of a code. When it is the same in every file, we don't repeat it in the tables. It is in the object schema.
    """),
            count_by_type(gmlas_comparison, "in our tables"),
            mo.md("The columns that only GMLAS has, by the last step of their XPath:"),
            mo.ui.table(
                _missing.group_by(
                    pl.col("XPath").str.extract("([^/]+)$").alias("last step"),
                    maintain_order=True,
                )
                .agg(
                    pl.len().alias("columns"),
                    pl.col("BRO registration type")
                    .unique(maintain_order=True)
                    .str.join(", "),
                    pl.col("example").first().str.slice(0, 60),
                )
                .sort("columns", descending=True, maintain_order=True),
                selection=None,
                page_size=40,
            ),
            mo.accordion(
                {
                    "Every column of GMLAS": mo.ui.table(
                        gmlas_comparison.with_columns(
                            pl.col("example").str.slice(0, 60)
                        ),
                        selection=None,
                    )
                }
            ),
        ]
    )


@app.cell(hide_code=True)
def _(files, gmlas, ours):
    def count_tables(registration_type):
        """The number of tables, and of tables with rows, in GMLAS and in ours."""
        gmlas_rows = [
            (table, rows.height, len(fields))
            for file in files
            if file.parent.name == registration_type
            for table, rows, fields in gmlas[file]
        ]
        our_tables = {
            name: rows
            for name, rows in ours[registration_type].items()
            if name != "source_file"
        }
        return {
            "BRO registration type": registration_type,
            "GMLAS tables": len({table for table, _, _ in gmlas_rows}),
            "GMLAS tables with rows": len(
                {table for table, rows, _ in gmlas_rows if rows}
            ),
            "our tables": len(our_tables),
            "our tables with rows": sum(len(rows) > 0 for rows in our_tables.values()),
        }

    table_counts = pl.DataFrame([count_tables(name) for name in ours])
    return (table_counts,)


@app.cell(hide_code=True)
def _(ours, table_counts):
    table_registration_type = mo.ui.dropdown(
        list(ours), value="cpt", label="BRO registration type"
    )
    mo.vstack(
        [
            mo.md("""
    ## How the tables differ

    - **GMLAS makes tables for the whole XSD**, also for what is never in a file that you download, such as the parts of GML and of the other messages that the XSD describes. So many of its tables are always empty.
    - **GMLAS gives an element that occurs in several places a table of its own**, even when there is always exactly one. The time of a CPT is in `timeinstant`, for example. In ours it is a column.
    - **The names differ.** GMLAS puts the whole path in the name and shortens it to 60 characters: `conepenetrsurvey_conepenetr_zeroloadmeasur_coneresistabefore`. Ours is `cone_resistance_before`.
    - **The types differ.** A location is the text `52.220095636 4.641134703` in GMLAS, and numbers in ours. A yes or no, such as `corrected`, is the text `ja` or `nee` in GMLAS, and true or false in ours.
    - **The keys differ.** GMLAS takes the `gml:id`, which is only unique inside a file: two of our test CPTs both are `BRO_0007`. To put many files in one database, turn on `AlwaysGenerateOGRId` in its [configuration file](https://gdal.org/en/stable/drivers/vector/gmlas.html). Our keys start with `object_hash`, so they stay unique across files.
    """),
            table_counts,
            table_registration_type,
        ]
    )
    return (table_registration_type,)


@app.cell(hide_code=True)
def _(pairs, table_registration_type):
    mo.ui.table(
        pairs.filter(pl.col("BRO registration type") == table_registration_type.value)
        .group_by("our table", maintain_order=True)
        .agg(
            pl.col("GMLAS table")
            .unique(maintain_order=True)
            .str.join(", ")
            .alias("the same values in GMLAS")
        ),
        selection=None,
        page_size=80,
        wrapped_columns=["the same values in GMLAS"],
    )


@app.cell(hide_code=True)
def _(files, gmlas, ours):
    _file = next(file for file in files if file.name == "CPT000000179849.xml")
    _xml = re.search(
        r"<cptcommon:dissipationTest .*?</cptcommon:dissipationTest>",
        _file.read_text("utf-8"),
        re.DOTALL,
    )[0]
    # one element per line, and only the start of the CSV
    _xml = re.sub(r"(:values>[^<]{60})[^<]*", r"\1...", _xml).replace("><", ">\n<")

    _gmlas = {
        table: rows.select(column for column in rows if column.null_count() == 0).drop(
            "ogc_fid"
        )
        for table, rows, _ in gmlas[_file]
        if table.endswith("_dissipationtest")
        or table in ("timeinstant", "resulttime", "disresult")
        if rows.height
    }
    _hash = bro_xml_parser.to_arrow(_file)["cpt"]["object_hash"][0].as_py()
    _ours = {
        table: pl.from_arrow(ours["cpt"][table]).filter(pl.col("object_hash") == _hash)
        for table in ("cpt_dissipation_test", "cpt_dissipation_test_result")
    }

    def _show(tables):
        return mo.vstack(
            item
            for name, rows in tables.items()
            for item in (mo.md(f"`{name}`"), mo.plain(rows))
        )

    mo.vstack(
        [
            mo.md(f"""
    ## An example: one dissipation test

    This is the dissipation test of `{_file.name}`, in the XML, in GMLAS and in ours. In GMLAS the test is in four tables, without its measurements. `timeinstant` and `resulttime` also have the times of the cone penetration test itself.
    """),
            mo.md(f"### The XML\n\n```xml\n{_xml}\n```"),
            mo.md("### GMLAS"),
            _show(_gmlas),
            mo.md("### Ours"),
            _show(_ours),
        ]
    )


if __name__ == "__main__":
    app.run()

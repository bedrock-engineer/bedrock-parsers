# /// script
# requires-python = ">=3.12"
# dependencies = [
#     "marimo[sql]>=0.26.1",
#     "bro-xml-parser==0.1.0",
#     "duckdb>=2.0",
#     "polars[pyarrow]>=1.30",
#     "anywidget==0.11.0",
#     "traitlets==5.16.1",
#     "folium==1.0.0",
#     "numpy==2.5.5",
# ]
# ///

# marimo shows a cell's last expression
# ruff: noqa: B018

import marimo

__generated_with = "0.26.1"
app = marimo.App(width="full", app_title="BRO-XML to tables")

with app.setup:
    import re

    import anywidget
    import bro_xml_parser
    import duckdb
    import folium
    import marimo as mo
    import polars as pl
    import traitlets


@app.cell(hide_code=True)
def _():
    mo.md("""
    # BRO-XML files as objects or related tables

    `bro_xml_parser` parses [BRO-XML](https://github.com/bedrock-engineer/bedrock-parsers/blob/main/docs/glossary.md#bro-xml) files. It turns each file into a [nested Python `dict`](https://github.com/bedrock-engineer/bedrock-parsers/blob/main/docs/glossary.md#object), or many files together into Arrow tables that refer to each other with keys. Those tables fit in a relational database, such as DuckDB, Postgres (with PostGIS) or a GeoPackage, and the package has the SQL to create them there.

    This notebook starts with one CPT, first as an object and then as tables. After that it loads the test files of 8 [BRO registration types](https://github.com/bedrock-engineer/bedrock-parsers/blob/main/docs/glossary.md#bro-registration-type) into one DuckDB database, and puts them on one map.
    """)


@app.cell(hide_code=True)
def _():
    def read_glossary():
        """The title and first paragraph of every term in docs/glossary.md, by the anchor of its link."""
        text = (mo.notebook_dir().parents[1] / "docs/glossary.md").read_text("utf-8")
        terms = {}
        for title, definition in re.findall(
            r"^\*\*(.+?)\*\*:\n((?:(?!_).+\n)+)", text, re.MULTILINE
        ):
            definition = re.sub(
                r"\[(.+?)\]\(.+?\)|`", r"\1", " ".join(definition.split())
            )
            terms[re.sub(r"[^\w-]", "", title.lower().replace(" ", "-"))] = [
                title,
                definition,
            ]
        return terms

    class GlossaryCards(anywidget.AnyWidget):
        """A card with the definition on every link to the glossary, like in bedrock-docs.

        Mouse and keyboard focus show it. On a touchscreen the first tap does, and the second
        follows the link."""

        terms = traitlets.Dict().tag(sync=True)
        _esm = """
        export default { render({ model }) {
          const terms = model.get("terms");
          const style = document.createElement("style");
          style.textContent = `
            a[href*="glossary.md#"] { text-decoration: underline dotted 2px !important; text-underline-offset: 3px; cursor: help; }
            #glossary-card { position: fixed; z-index: 1000; width: max-content; max-width: 22rem; padding: 10px 12px;
              border: 1px solid var(--border); border-radius: 8px; background: var(--background);
              color: var(--muted-foreground); font: 14px/1.5 var(--text-font, sans-serif); box-shadow: 0 4px 12px #0002; }
            #glossary-card a { display: block; font-weight: 600; color: var(--foreground); text-decoration: underline; cursor: pointer; }`;
          const card = document.createElement("div");
          card.id = "glossary-card";
          card.hidden = true;
          const title = document.createElement("a");
          title.target = "_blank";
          const body = document.createElement("span");
          card.append(title, body);
          document.head.append(style);
          document.body.append(card);

          let timer;
          let current; // the link whose card is open
          let pointer; // the pointer type of the last press: a click doesn't say it everywhere
          const later = (next, delay) => { clearTimeout(timer); timer = setTimeout(next, delay); };
          const hide = () => { clearTimeout(timer); current = undefined; card.hidden = true; };
          const termOf = (link) => terms[link.getAttribute("href").split("#")[1]];
          const linkOf = (event) => event.composedPath().find(
            (node) => node.matches?.('a[href*="glossary.md#"]') && !card.contains(node) && termOf(node));
          const show = (link) => {
            clearTimeout(timer);
            current = link;
            [title.textContent, body.textContent] = termOf(link);
            title.href = link.href;
            card.hidden = false;
            const at = link.getClientRects()[0], size = card.getBoundingClientRect();
            const above = at.top - 6 - size.height;
            card.style.left = Math.max(12, Math.min(at.left, innerWidth - 12 - size.width)) + "px";
            card.style.top = (above < 12 ? at.bottom + 6 : above) + "px";
          };

          const stop = new AbortController();
          const on = (name, act) => document.addEventListener(name, act, { signal: stop.signal, capture: true });
          on("pointerover", (event) => {
            if (event.pointerType !== "mouse") return;
            const link = linkOf(event);
            if (link) later(() => show(link), 200);
            else if (card.contains(event.target)) clearTimeout(timer);
            else later(hide, 150);
          });
          on("pointerdown", (event) => {
            pointer = event.pointerType;
            if (!linkOf(event) && !card.contains(event.target)) hide();
          });
          on("click", (event) => {
            const link = linkOf(event);
            if (!link || !["touch", "pen"].includes(pointer) || link === current) return;
            event.preventDefault();
            show(link);
          });
          on("focusin", (event) => {
            const link = linkOf(event);
            if (link && !["touch", "pen"].includes(pointer)) show(link);
          });
          on("focusout", (event) => linkOf(event) && !card.contains(event.relatedTarget) && hide());
          on("keydown", (event) => { pointer = undefined; if (event.key === "Escape") hide(); });
          on("scroll", hide);
          return () => { stop.abort(); hide(); card.remove(); style.remove(); };
        } };
        """

    mo.ui.anywidget(GlossaryCards(terms=read_glossary()))


@app.cell(hide_code=True)
def _():
    mo.md("""
    ## 1. One file as an object

    These are the test files of this repo. Each file holds one [BRO entry](https://github.com/bedrock-engineer/bedrock-parsers/blob/main/docs/glossary.md#bro-entry), such as one CPT.
    """)


@app.cell
def _():
    bro_xml_files = sorted((mo.notebook_dir().parent / "testdata").glob("*/*.xml"))
    pl.DataFrame(
        {
            "BRO registration type": [file.parent.name for file in bro_xml_files],
            "file": [file.name for file in bro_xml_files],
        }
    )
    return (bro_xml_files,)


@app.cell(hide_code=True)
def _():
    mo.md("""
    A `Parser` reads the files of one BRO registration type. It needs the [object schema](https://github.com/bedrock-engineer/bedrock-parsers/blob/main/docs/glossary.md#object-schema) of that BRO registration type, which comes with the package. The object has the same structure as the XML, but with plain names, and with numbers and yes/no values instead of text.
    """)


@app.cell
def _(bro_xml_files):
    cpt_file = next(
        file for file in bro_xml_files if file.name == "CPT000000179849.xml"
    )
    cpt_parser = bro_xml_parser.Parser(bro_xml_parser.object_schema("cpt"))
    cpt = cpt_parser.parse(cpt_file.read_bytes()).object
    mo.json(cpt)
    return (cpt_file,)


@app.cell(hide_code=True)
def _():
    mo.md("""
    ## 2. The same file as tables

    `to_arrow` reads the same file into Arrow tables. You don't need the object from step 1 for that: `to_arrow` finds out the BRO registration type and makes the object itself. Polars, DuckDB, pandas and many other tools can read Arrow tables.
    """)


@app.cell(expand_output=True)
def _(cpt_file):
    cpt_tables = bro_xml_parser.to_arrow(cpt_file)
    cpt_tables


@app.cell(hide_code=True)
def _():
    mo.md("""
    ### Why these tables?

    The [relational schema](https://github.com/bedrock-engineer/bedrock-parsers/blob/main/docs/glossary.md#relational-schema) of the CPT decides which tables there are, not the file. So every CPT gives the same tables, and some can be empty, such as `cpt_removed_layer` here. The rules behind it, with examples from this CPT:

    - **What is always there becomes columns.** Every CPT has one `trajectory`, so its `finalDepth` is the column `final_depth` in `cpt`.
    - **A list becomes a table of its own**, with a row for each item: `dissipationTest` became `cpt_dissipation_test`. So does most of what can be absent, such as `additionalInvestigation`.
    - **Keys connect the tables.** Every table has the `object_hash`, a hash of the whole object. A row from a list also has its position in that list, such as `dissipation_test_index`.
    - **Some values become several columns.** A location has an `x`, a `y` and a CRS (`epsg`). A date that can be unknown also has a column for the reason, such as `research_report_date_void_reason`.

    All rules are in [Relational schema](https://github.com/bedrock-engineer/bedrock-parsers/blob/main/docs/relational-schema.md), and what is special about BRO-XML is in [BRO relational schema](https://github.com/bedrock-engineer/bedrock-parsers/blob/main/docs/bro-xml/bro-relational-schema.md).
    """)


@app.cell(hide_code=True)
def _():
    mo.md("""
    ## 3. All files in one database

    Arrow tables don't have keys that describe the relationships between tables, but a database does. `tables_sql` gives the SQL that creates the tables with their keys, for the BRO registration types you want. Then `to_arrow` reads all files at once, whatever their BRO registration type, and every table goes into the database.
    """)


@app.cell
def _(bro_xml_files):
    bro_registration_types = bro_xml_parser.types()
    bro_database = duckdb.connect()
    bro_database.execute(bro_xml_parser.tables_sql(bro_registration_types))

    for _name, _rows in bro_xml_parser.to_arrow(bro_xml_files).items():
        bro_database.register("rows", _rows)
        bro_database.execute(f"insert into {_name} by name select * from rows")

    bro_database.execute(bro_xml_parser.views_sql(bro_registration_types))
    return (bro_database,)


@app.cell
def _(bro_database):
    _df = mo.sql(
        f"""
        select bro_type, count(*) as files
        from source_file
        group by bro_type
        order by bro_type

        """,
        engine=bro_database,
    )


@app.cell(hide_code=True)
def _():
    mo.md("""
    The table `source_file` has every file itself, with the warnings of the parser.

    ### What `views_sql` adds

    Each BRO registration type has its own tables, so the location of a CPT is in `cpt`, and that of a monitoring well in `gmw`. To find everything near one spot, you would have to search each of them. `views_sql` creates two views that put the BRO registration types together. A view is a saved query that you use like a table:

    - **`bro_location`**: where every CPT, borehole and monitoring well is, and the height of the ground there.
    - **`bro_registration_history`**: when every entry was registered, and whether it was corrected or removed since.

    This was DuckDB. For Postgres, SQLite or a GeoPackage, see [Fill a database or GeoPackage](https://github.com/bedrock-engineer/bedrock-parsers/blob/main/docs/bro-xml/fill-a-database.md).
    """)


@app.cell(hide_code=True)
def _():
    mo.md("""
    ## 4. Every location on one map

    Thanks to `bro_location`, this takes one query for all BRO registration types.
    """)


@app.cell
def _(bro_database):
    locations = mo.sql(
        f"""
            select
                bro_type,
                bro_id,
                standardized_location_x as longitude,
                standardized_location_y as latitude,
                ground_level_position,
                vertical_datum
            from bro_location
            order by bro_type, bro_id
        """,
        engine=bro_database,
    )
    return (locations,)


@app.cell(expand_output=True)
def _(locations):
    colors = {"cpt": "red", "bhrgt": "blue", "bhrg": "green", "gmw": "purple"}
    location_map = folium.Map(
        location=(52.0, 5.3), zoom_start=7, tiles="nlmaps.grijs"
    ).add_to(folium.Figure(height=400))
    for _row in locations.iter_rows(named=True):
        folium.CircleMarker(
            location=(_row["latitude"], _row["longitude"]),
            radius=6,
            color=colors[_row["bro_type"]],
            tooltip=f"{_row['bro_type']}: {_row['bro_id']}",
        ).add_to(location_map)
    location_map


@app.cell(hide_code=True)
def _():
    mo.md("""
    CPTs are red, BHR-GTs blue, BHR-Gs green and GMWs purple. Hover over a circle to see its BRO-ID.

    The other four BRO registration types, `gmn`, `gld`, `gar` and `frd`, are not on the map. They have no location of their own, but name the monitoring well they belong to. `GMW999999999999` is not a real well: we made that file for the tests.
    """)


if __name__ == "__main__":
    app.run()

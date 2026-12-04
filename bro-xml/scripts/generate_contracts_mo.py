# /// script
# requires-python = ">=3.12"
# dependencies = [
#     "jsonschema>=4.25",
#     "marimo>=0.26.1",
#     "pydantic==2.14.4",
#     "pydantic-settings==2.16.4",
#     "pytest>=9",
#     "pyyaml>=6",
# ]
# ///

import marimo

__generated_with = "0.26.1"
app = marimo.App(width="medium")

with app.setup(hide_code=True):
    # Everything the functions and tests need is imported here, not in a cell. Imported as a
    # module (by pytest, or another script), the notebook runs this setup and exposes its
    # @app.function and @app.class_definition definitions, but runs none of its cells.
    import json
    import sys
    import urllib.request
    from dataclasses import dataclass, field
    from pathlib import Path

    import jsonschema
    import marimo as mo
    import pytest
    import yaml
    from pydantic import DirectoryPath, Field, ValidationError
    from pydantic_settings import BaseSettings, CliApp, SettingsConfigDict

    BRO_XML = Path(__file__).resolve().parents[1]
    MANIFESTS_DIR = BRO_XML / "manifests"
    CONTRACTS_DIR = BRO_XML / "contracts"
    MANIFEST_FILES = sorted(MANIFESTS_DIR.glob("*.manifest.json"))
    # Downloads of the standards' JSON Schemas, shared by every format in the repo. Gitignored.
    STANDARD_SCHEMA_CACHE = BRO_XML.parent / ".cache" / "standard-schemas"

    CONTRACT_VERSION = "0.1.0"
    ODCS_API_VERSION = "v3.2.0"
    # Pinned to the release tag: the file of the same name on main keeps changing.
    ODCS_SCHEMA_URL = (
        "https://raw.githubusercontent.com/bitol-io/open-data-contract-standard/"
        "v3.2.0/schema/odcs-json-schema-v3.2.0.json"
    )
    DATAPACKAGE_PROFILE = "https://datapackage.org/profiles/2.0/datapackage.json"

    # Column name suffix and type per manifest kind. The type names are shared by
    # ODCS `logicalType` and Table Schema `type`.
    KIND_COLUMNS: dict[str, list[tuple[str, str]]] = {
        "text": [("", "string")],
        "code": [("", "string")],
        "float": [("", "number")],
        "int": [("", "integer")],
        "boolean": [("", "boolean")],
        "date": [("", "date")],
        "measure": [("", "number"), ("_uom", "string")],
        "gml_location": [("_x", "number"), ("_y", "number"), ("_srs", "string")],
    }
    ARROW_TYPES = {
        "string": "string",
        "number": "double",
        "integer": "int32",
        "boolean": "bool",
        "date": "date32",
    }

    # Manifest property -> custom property name, for the manifest data the standards
    # have no place for. Order is the order the manifest writes them in.
    FIELD_PROPERTIES = {"path": "xpath", "kind": "kind", "domain": "codelist"}
    PACKAGE_PROPERTIES = {
        "domain": "broDomain",
        "root": "rootElement",
        "generated_by": "manifestGeneratedBy",
        "namespaces": "namespaces",
    }
    TABLE_SCHEMA_FIELD_KEYS = {"name", "type", "constraints"}
    RESOURCE_PROPERTIES = ("xpath", "customReader")


@app.cell(hide_code=True)
def _():
    mo.md("""
    # Data contracts from the BRO XML manifests

    A manifest says how to read one BRO domain (CPT, BHR-GT, ...) into a tree of tables. This notebook writes that tree, for every manifest in `bro-xml/manifests/`, as two files in `bro-xml/contracts/`:

    - `<table>.odcs.yaml`, an [Open Data Contract Standard](https://bitol-io.github.io/open-data-contract-standard/) v3.2.0 contract
    - `<table>.datapackage.json`, a [Frictionless Data Package](https://datapackage.org/) v2

    Both describe the parser's output tables, so one manifest field can become several columns: a `measure` becomes the value and `<name>_uom`, a `gml_location` becomes `<name>_x`, `<name>_y` and `<name>_srs`. Every child table has a foreign key to its parent on the parent's full key.

    Both are lossless: they read back into the manifest it came from. What the standards have no place for (xpaths, kinds, codelists, namespaces) travels as custom properties with the same names in both.

    ```sh
    just contracts                                                        # writes, from the repo root
    uv run bro-xml/scripts/generate_contracts_mo.py                       # dry run
    uv run bro-xml/scripts/generate_contracts_mo.py --apply               # writes
    uvx marimo edit --sandbox bro-xml/scripts/generate_contracts_mo.py    # this notebook
    just test                                                             # the tests at the bottom
    ```

    A dry run by default; `--apply` or the button writes the files that changed.
    """)
    return


@app.cell(hide_code=True)
def _():
    ui_args = mo.md(
        """
    ## Folders

    {manifest_dir}
    {contracts_dir}
    """
    ).batch(
        manifest_dir=mo.ui.text(
            value=str(MANIFESTS_DIR), label="manifests", full_width=True
        ),
        contracts_dir=mo.ui.text(
            value=str(CONTRACTS_DIR), label="contracts", full_width=True
        ),
    )
    ui_args
    return (ui_args,)


@app.cell(hide_code=True)
def _(ui_args):
    # Resolve `params` from CLI args (script mode) or the form (edit mode). Edit mode writes only through the button.
    if mo.app_meta().mode == "script":
        try:
            params = CliApp.run(Args)
        except ValidationError as e:
            print("error: invalid or missing arguments:", file=sys.stderr)
            for err in e.errors():
                loc = ".".join(str(x) for x in err["loc"])
                print(f"  --{loc}: {err['msg']}", file=sys.stderr)
            print("\nRun with --help for usage.", file=sys.stderr)
            sys.exit(2)
    else:
        try:
            params = Args(**ui_args.value)
        except ValidationError as _error:
            mo.stop(
                True,
                mo.md(f"**Check the folders:** {_error.errors()[0]['msg']}").callout(
                    kind="danger"
                ),
            )
    return (params,)


@app.cell(hide_code=True)
def _(params):
    if mo.app_meta().mode == "script":
        do_work(params)
    mo.stop(mo.app_meta().mode == "script")
    report = do_work(params)
    write_button = mo.ui.run_button(label="Write the changed contracts", kind="warn")
    mo.vstack(
        [
            mo.md("## Contracts against the files as they are now"),
            mo.ui.table(report, selection=None),
            write_button,
        ]
    )
    return (write_button,)


@app.cell(hide_code=True)
def _(params, write_button):
    mo.stop(not write_button.value)
    do_work(params.model_copy(update={"apply": True}))
    mo.md(f"Wrote the changed contracts to `{params.contracts_dir}`.").callout(
        kind="success"
    )
    return


@app.cell(hide_code=True)
def _(params):
    mo.stop(mo.app_meta().mode == "script")
    manifest_picker = mo.ui.dropdown(
        options={
            p.name: p for p in sorted(params.manifest_dir.glob("*.manifest.json"))
        },
        label="manifest",
    )
    mo.vstack([mo.md("## Tables and their parents"), manifest_picker])
    return (manifest_picker,)


@app.cell(hide_code=True)
def _(manifest_picker):
    mo.stop(manifest_picker.value is None)
    mo.ui.table(
        table_overview(json.loads(manifest_picker.value.read_text(encoding="utf-8"))),
        selection=None,
        page_size=50,
    )
    return


@app.cell(hide_code=True)
def _():
    mo.md("""
    ## Implementation
    """)
    return


@app.class_definition
class Args(BaseSettings):
    """Write the ODCS contract and Frictionless Data Package of every BRO XML manifest.

    Reads every `*.manifest.json` in `manifest_dir` and compares the two contract
    files of each with those in `contracts_dir`. A dry run by default; `--apply`
    writes the files that changed.
    """

    model_config = SettingsConfigDict(cli_implicit_flags=True)

    manifest_dir: DirectoryPath = Field(
        default=MANIFESTS_DIR, description="The folder with the manifests."
    )
    contracts_dir: Path = Field(
        default=CONTRACTS_DIR, description="The folder the contracts go to."
    )
    apply: bool = Field(
        default=False, description="Write the files. Without it, only report."
    )


@app.class_definition
@dataclass
class Column:
    """One output column, in the terms both standards share."""

    name: str
    type: str
    key_position: int | None = None
    # sourceField (when the column name differs from its manifest field), then
    # kind, xpath and codelist on the first column of each manifest field.
    properties: dict = field(default_factory=dict)


@app.class_definition
@dataclass
class Table:
    """One output table, with the parent its foreign key points to."""

    name: str
    columns: list[Column]
    parent: str | None = None
    parent_key: list[str] = field(default_factory=list)
    # xpath (the repeating element) or customReader (a hand-written reader)
    properties: dict = field(default_factory=dict)

    @property
    def key(self) -> list[str]:
        keyed = [c for c in self.columns if c.key_position is not None]
        return [c.name for c in sorted(keyed, key=lambda c: c.key_position)]


@app.class_definition
@dataclass
class Contract:
    """The manifest as tables: what both contract formats are written from and read into."""

    table_name: str
    xsd: str
    properties: dict  # PACKAGE_PROPERTIES values
    tables: list[Table]  # depth first, parents before children


@app.function
def contract_from_manifest(manifest: dict) -> Contract:
    """Turn a manifest's tree of tables into output tables and columns.

    Raises:
        ValueError: When two columns of a table get the same name, a key column
            is not a single column, or a child's key does not start with its
            parent's key.
    """
    tables: list[Table] = []

    def visit(name: str, spec: dict, parent: Table | None) -> None:
        key = spec["key"]
        if "custom" in spec:
            payload = {n: {"kind": k} for n, k in spec["columns"].items()}
            table_properties = {"customReader": spec["custom"]}
        else:
            payload = {
                n: {FIELD_PROPERTIES[p]: v for p, v in f.items()}
                for n, f in spec["fields"].items()
            }
            table_properties = {"xpath": spec["each"]} if "each" in spec else {}

        parent_types = {c.name: c.type for c in parent.columns} if parent else {}
        columns = [
            Column(k, parent_types.get(k, "integer"), key.index(k) + 1)
            for k in key
            if k not in payload
        ]
        for field_name, properties in payload.items():
            for i, (suffix, type_) in enumerate(KIND_COLUMNS[properties["kind"]]):
                column_name = field_name + suffix
                column_properties = {"sourceField": field_name} if suffix else {}
                if i == 0:
                    column_properties |= properties
                position = key.index(column_name) + 1 if column_name in key else None
                columns.append(Column(column_name, type_, position, column_properties))

        names = [c.name for c in columns]
        if len(set(names)) != len(names):
            raise ValueError(f"{name}: duplicate column names")
        if missing := set(key) - set(names):
            raise ValueError(f"{name}: key columns {missing} have no single column")

        parent_key = parent.key if parent else []
        if key[: len(parent_key)] != parent_key:
            raise ValueError(
                f"{name}: key {key} does not start with parent key {parent_key}"
            )

        table = Table(
            name, columns, parent.name if parent else None, parent_key, table_properties
        )
        tables.append(table)
        for child_name, child_spec in (spec.get("tables") or {}).items():
            visit(child_name, child_spec, table)

    visit(manifest["table_name"], manifest["table"], None)
    return Contract(
        table_name=manifest["table_name"],
        xsd=manifest["xsd"],
        properties={c: manifest[m] for m, c in PACKAGE_PROPERTIES.items()},
        tables=tables,
    )


@app.function
def contract_to_manifest(contract: Contract) -> dict:
    """Rebuild the manifest, key order included, from its output tables."""
    specs: dict[str, dict] = {}
    for table in contract.tables:
        payload: dict[str, dict] = {}
        for column in table.columns:
            if "kind" in column.properties:
                name = column.properties.get("sourceField", column.name)
                payload[name] = {
                    m: column.properties[c]
                    for m, c in FIELD_PROPERTIES.items()
                    if c in column.properties
                }

        if "customReader" in table.properties:
            spec = {
                "custom": table.properties["customReader"],
                "key": table.key,
                "columns": {n: f["kind"] for n, f in payload.items()},
            }
        else:
            spec = (
                {"each": table.properties["xpath"]}
                if "xpath" in table.properties
                else {}
            )
            spec |= {"key": table.key, "fields": payload}
        specs[table.name] = spec
        if table.parent is not None:
            specs[table.parent].setdefault("tables", {})[table.name] = spec

    props = contract.properties
    return {
        "domain": props["broDomain"],
        "table_name": contract.table_name,
        "root": props["rootElement"],
        "xsd": contract.xsd,
        "generated_by": props["manifestGeneratedBy"],
        "namespaces": props["namespaces"],
        "table": specs[contract.table_name],
    }


@app.function
def odcs_custom_properties(properties: dict) -> list[dict]:
    """Write a dict as ODCS `customProperties`."""
    return [{"property": k, "value": v} for k, v in properties.items()]


@app.function
def read_odcs_custom_properties(element: dict) -> dict:
    """Read an ODCS element's `customProperties` back into a dict."""
    return {p["property"]: p["value"] for p in element.get("customProperties", [])}


@app.function
def manifest_to_odcs(manifest: dict) -> dict:
    """Write a manifest as an ODCS v3.2.0 data contract."""
    contract = contract_from_manifest(manifest)
    schema = []
    for table in contract.tables:
        properties = []
        for column in table.columns:
            prop = {
                "name": column.name,
                "logicalType": column.type,
                "physicalType": ARROW_TYPES[column.type],
            }
            if column.key_position is not None:
                prop |= {
                    "required": True,
                    "primaryKey": True,
                    "primaryKeyPosition": column.key_position,
                }
            if column.properties:
                prop["customProperties"] = odcs_custom_properties(column.properties)
            properties.append(prop)

        obj = {
            "name": table.name,
            "physicalName": table.name,
            "logicalType": "object",
            "physicalType": "table",
        }
        if table.properties:
            obj["customProperties"] = odcs_custom_properties(table.properties)
        obj["properties"] = properties
        if table.parent is not None:
            obj["relationships"] = [
                {
                    "type": "foreignKey",
                    "from": [f"{table.name}.{k}" for k in table.parent_key],
                    "to": [f"{table.parent}.{k}" for k in table.parent_key],
                }
            ]
        schema.append(obj)

    return {
        "apiVersion": ODCS_API_VERSION,
        "kind": "DataContract",
        "id": f"bro-xml-{contract.table_name}",
        "name": f"BRO {contract.properties['broDomain']}",
        "version": CONTRACT_VERSION,
        "status": "draft",
        "authoritativeDefinitions": [{"type": "xsd", "url": contract.xsd}],
        "customProperties": odcs_custom_properties(contract.properties),
        "schema": schema,
    }


@app.function
def odcs_to_manifest(odcs: dict) -> dict:
    """Read an ODCS contract written by `manifest_to_odcs` back into the manifest."""
    tables = []
    for obj in odcs["schema"]:
        columns = [
            Column(
                p["name"],
                p["logicalType"],
                p.get("primaryKeyPosition") if p.get("primaryKey") else None,
                read_odcs_custom_properties(p),
            )
            for p in obj["properties"]
        ]
        parent, parent_key = None, []
        for rel in obj.get("relationships", []):
            parent = rel["to"][0].split(".")[0]
            parent_key = [ref.split(".", 1)[1] for ref in rel["to"]]
        tables.append(
            Table(
                obj["name"],
                columns,
                parent,
                parent_key,
                read_odcs_custom_properties(obj),
            )
        )

    xsd = next(d["url"] for d in odcs["authoritativeDefinitions"] if d["type"] == "xsd")
    return contract_to_manifest(
        Contract(tables[0].name, xsd, read_odcs_custom_properties(odcs), tables)
    )


@app.function
def manifest_to_datapackage(manifest: dict) -> dict:
    """Write a manifest as a Frictionless Data Package v2."""
    contract = contract_from_manifest(manifest)
    resources = []
    for table in contract.tables:
        fields = []
        for column in table.columns:
            table_schema_field = {"name": column.name, "type": column.type}
            if column.key_position is not None:
                table_schema_field["constraints"] = {"required": True}
            fields.append(table_schema_field | column.properties)

        schema = {"fields": fields, "primaryKey": table.key}
        if table.parent is not None:
            schema["foreignKeys"] = [
                {
                    "fields": table.parent_key,
                    "reference": {"resource": table.parent, "fields": table.parent_key},
                }
            ]
        resources.append(
            {
                "name": table.name,
                "type": "table",
                "path": f"{table.name}.parquet",
                "format": "parquet",
                **table.properties,
                "schema": schema,
            }
        )

    return {
        "$schema": DATAPACKAGE_PROFILE,
        "name": f"bro-xml-{contract.table_name}",
        "title": f"BRO {contract.properties['broDomain']}",
        "version": CONTRACT_VERSION,
        "sources": [{"title": "XSD", "path": contract.xsd}],
        **contract.properties,
        "resources": resources,
    }


@app.function
def datapackage_to_manifest(package: dict) -> dict:
    """Read a Data Package written by `manifest_to_datapackage` back into the manifest."""
    tables = []
    for resource in package["resources"]:
        schema = resource["schema"]
        key = schema["primaryKey"]
        columns = [
            Column(
                f["name"],
                f["type"],
                key.index(f["name"]) + 1 if f["name"] in key else None,
                {k: v for k, v in f.items() if k not in TABLE_SCHEMA_FIELD_KEYS},
            )
            for f in schema["fields"]
        ]
        parent, parent_key = None, []
        for fk in schema.get("foreignKeys", []):
            parent, parent_key = fk["reference"]["resource"], fk["reference"]["fields"]
        properties = {k: resource[k] for k in RESOURCE_PROPERTIES if k in resource}
        tables.append(Table(resource["name"], columns, parent, parent_key, properties))

    xsd = next(s["path"] for s in package["sources"] if s["title"] == "XSD")
    properties = {c: package[c] for c in PACKAGE_PROPERTIES.values()}
    return contract_to_manifest(Contract(tables[0].name, xsd, properties, tables))


@app.function
def contract_files(manifest_dir: Path) -> dict[str, str]:
    """Render both contract files of every manifest in `manifest_dir`.

    Returns:
        File name to file text, two per manifest: `<table>.odcs.yaml` and
        `<table>.datapackage.json`.
    """
    files = {}
    for path in sorted(manifest_dir.glob("*.manifest.json")):
        manifest = json.loads(path.read_text(encoding="utf-8"))
        name = manifest["table_name"]
        files[f"{name}.odcs.yaml"] = yaml.safe_dump(
            manifest_to_odcs(manifest), sort_keys=False, allow_unicode=True, width=1000
        )
        files[f"{name}.datapackage.json"] = (
            json.dumps(manifest_to_datapackage(manifest), indent=2, ensure_ascii=False)
            + "\n"
        )
    return files


@app.function
def table_overview(manifest: dict) -> list[dict]:
    """One row per output table: its parent, key and number of columns."""
    return [
        {
            "table": t.name,
            "parent": t.parent or "",
            "key": ", ".join(t.key),
            "columns": len(t.columns),
        }
        for t in contract_from_manifest(manifest).tables
    ]


@app.function
def do_work(params: Args) -> list[dict]:
    """Compare the contracts with the files in `contracts_dir`; write the changed ones with `--apply`.

    Args:
        params: Validated `Args` instance.

    Returns:
        One row per contract file, with its status: unchanged, changed or new.
    """
    rows = []
    for name, text in contract_files(params.manifest_dir).items():
        path = params.contracts_dir / name
        if not path.exists():
            status = "new"
        elif path.read_text(encoding="utf-8") == text:
            status = "unchanged"
        else:
            status = "changed"
        print(f"  {name}: {status}")
        if params.apply and status != "unchanged":
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8", newline="\n")
            print(f"    wrote {path}")
        rows.append({"file": name, "status": status})
    if not params.apply:
        print("[generate_contracts] dry run: --apply writes the changed files")
    return rows


@app.cell(hide_code=True)
def _():
    mo.md("""
    ## Tests

    `just test` runs these with pytest, and the notebook runs them as you edit. The round trips are what proves both formats lossless: the manifest comes back from the written text, key order included, because column order matters.
    """)
    return


@app.function
def standard_schema(url: str) -> dict:
    """The JSON Schema a standard publishes at `url`, downloaded once and cached.

    The cache is `.cache/standard-schemas/` at the repo root, so only the first
    run needs the network. Delete the folder to download again.
    """
    cached = STANDARD_SCHEMA_CACHE / url.removeprefix("https://").replace("/", "_")
    if not cached.exists():
        cached.parent.mkdir(parents=True, exist_ok=True)
        # datapackage.org refuses Python's default User-Agent.
        request = urllib.request.Request(url, headers={"User-Agent": "bedrock-parsers"})
        with urllib.request.urlopen(request, timeout=30) as response:
            cached.write_bytes(response.read())
    return json.loads(cached.read_text(encoding="utf-8"))


@app.function
def read_manifest(name: str) -> dict:
    return json.loads(
        (MANIFESTS_DIR / f"{name}.manifest.json").read_text(encoding="utf-8")
    )


@app.function
def order_sensitive(obj) -> str:
    """JSON text of `obj`: dict == dict ignores key order, column order matters."""
    return json.dumps(obj, ensure_ascii=False)


@app.function
def named(elements: list[dict], name: str) -> dict:
    return next(e for e in elements if e["name"] == name)


@app.function
@pytest.mark.parametrize("path", MANIFEST_FILES, ids=lambda p: p.name)
def test_odcs_contract_holds_everything_in_the_manifest(path):
    manifest = json.loads(path.read_text(encoding="utf-8"))
    written = yaml.safe_dump(
        manifest_to_odcs(manifest), sort_keys=False, allow_unicode=True
    )
    assert order_sensitive(
        odcs_to_manifest(yaml.safe_load(written))
    ) == order_sensitive(manifest)


@app.function
@pytest.mark.parametrize("path", MANIFEST_FILES, ids=lambda p: p.name)
def test_odcs_contract_is_valid_odcs_3_2(path):
    manifest = json.loads(path.read_text(encoding="utf-8"))
    jsonschema.Draft201909Validator(standard_schema(ODCS_SCHEMA_URL)).validate(
        manifest_to_odcs(manifest)
    )


@app.function
def test_odcs_child_table_references_its_parent_on_the_parent_key():
    contract = manifest_to_odcs(read_manifest("bhrgt"))
    layer_constituent = named(
        contract["schema"], "bhrgt_descriptive_borehole_log_layer_tertiary_constituent"
    )
    assert layer_constituent["relationships"] == [
        {
            "type": "foreignKey",
            "from": [
                "bhrgt_descriptive_borehole_log_layer_tertiary_constituent.bro_id",
                "bhrgt_descriptive_borehole_log_layer_tertiary_constituent.descriptive_borehole_log_ix",
                "bhrgt_descriptive_borehole_log_layer_tertiary_constituent.layer_ix",
            ],
            "to": [
                "bhrgt_descriptive_borehole_log_layer.bro_id",
                "bhrgt_descriptive_borehole_log_layer.descriptive_borehole_log_ix",
                "bhrgt_descriptive_borehole_log_layer.layer_ix",
            ],
        }
    ]


@app.function
def test_odcs_root_table_has_no_parent():
    contract = manifest_to_odcs(read_manifest("cpt"))
    assert "relationships" not in named(contract["schema"], "cpt")


@app.function
def test_odcs_child_key_columns_are_typed_and_required():
    contract = manifest_to_odcs(read_manifest("cpt"))
    columns = named(contract["schema"], "cpt_removed_layer")["properties"]
    assert [c["name"] for c in columns[:2]] == ["bro_id", "removed_layer_ix"]
    assert named(columns, "bro_id") == {
        "name": "bro_id",
        "logicalType": "string",
        "physicalType": "string",
        "required": True,
        "primaryKey": True,
        "primaryKeyPosition": 1,
    }
    assert named(columns, "removed_layer_ix") == {
        "name": "removed_layer_ix",
        "logicalType": "integer",
        "physicalType": "int32",
        "required": True,
        "primaryKey": True,
        "primaryKeyPosition": 2,
    }


@app.function
def test_odcs_measure_becomes_a_value_and_a_unit_column():
    contract = manifest_to_odcs(read_manifest("cpt"))
    columns = named(contract["schema"], "cpt")["properties"]
    name = "cone_penetrometer_survey_trajectory_final_depth"
    assert named(columns, name)["logicalType"] == "number"
    assert named(columns, name + "_uom")["logicalType"] == "string"


@app.function
def test_odcs_location_becomes_x_y_and_srs_columns():
    contract = manifest_to_odcs(read_manifest("cpt"))
    names = [c["name"] for c in named(contract["schema"], "cpt")["properties"]]
    assert "delivered_location_location" not in names
    i = names.index("delivered_location_location_x")
    assert names[i : i + 3] == [
        "delivered_location_location_x",
        "delivered_location_location_y",
        "delivered_location_location_srs",
    ]


@app.function
@pytest.mark.parametrize("path", MANIFEST_FILES, ids=lambda p: p.name)
def test_datapackage_holds_everything_in_the_manifest(path):
    manifest = json.loads(path.read_text(encoding="utf-8"))
    written = json.dumps(manifest_to_datapackage(manifest), ensure_ascii=False)
    assert order_sensitive(
        datapackage_to_manifest(json.loads(written))
    ) == order_sensitive(manifest)


@app.function
@pytest.mark.parametrize("path", MANIFEST_FILES, ids=lambda p: p.name)
def test_datapackage_is_valid_data_package_2_0(path):
    manifest = json.loads(path.read_text(encoding="utf-8"))
    jsonschema.Draft7Validator(standard_schema(DATAPACKAGE_PROFILE)).validate(
        manifest_to_datapackage(manifest)
    )


@app.function
def test_datapackage_child_resource_references_its_parent_on_the_parent_key():
    package = manifest_to_datapackage(read_manifest("cpt"))
    removed_layer = named(package["resources"], "cpt_removed_layer")["schema"]
    assert removed_layer["primaryKey"] == ["bro_id", "removed_layer_ix"]
    assert removed_layer["foreignKeys"] == [
        {"fields": ["bro_id"], "reference": {"resource": "cpt", "fields": ["bro_id"]}}
    ]


@app.function
def test_datapackage_root_resource_has_no_parent():
    package = manifest_to_datapackage(read_manifest("cpt"))
    assert "foreignKeys" not in named(package["resources"], "cpt")["schema"]


@app.function
def test_datapackage_measure_becomes_a_value_and_a_unit_field():
    package = manifest_to_datapackage(read_manifest("cpt"))
    fields = named(package["resources"], "cpt")["schema"]["fields"]
    name = "cone_penetrometer_survey_trajectory_final_depth"
    assert named(fields, name)["type"] == "number"
    assert named(fields, name + "_uom")["type"] == "string"


@app.function
def test_committed_contracts_match_the_manifests():
    """Other languages read bro-xml/contracts/, so it must not drift from the manifests."""
    for name, text in contract_files(MANIFESTS_DIR).items():
        committed = CONTRACTS_DIR / name
        assert committed.exists(), f"{name} missing: run `just contracts`"
        assert committed.read_text(encoding="utf-8") == text, (
            f"{name} is stale: run `just contracts`"
        )


if __name__ == "__main__":
    app.run()

"""The SQL that creates the tables of each relational schema, and the views that put BRO
registration types together (`generator.py`), and the SQL that creates the tables in a GeoPackage
(`geopackage.py`), written to `schemagen/output/sql/`."""

from __future__ import annotations

import shutil

from ..paths import SQL
from ..relational_schemas import names as relational_schema_names
from ..relational_schemas import read, types
from ..relational_schemas.views import views
from .generator import table_files, view_files
from .geopackage import FOLDER, START, START_SQL, geopackage_files

VIEWS = "views"


def names() -> list[str]:
    """Every relational schema, the views, and the start of a GeoPackage."""
    return [*relational_schema_names(), VIEWS, FOLDER]


def generate(name: str) -> dict[str, str]:
    """The SQL files of one of the `names`, by their path in `SQL`."""
    if name == VIEWS:
        return view_files(
            views([read(bro_registration_type) for bro_registration_type in types()])
        )
    if name == FOLDER:
        return {f"{FOLDER}/{START}": START_SQL}
    schema = read(name)
    return table_files(schema) | geopackage_files(schema)


def write(name: str) -> str:
    """Generate and write the SQL files of one of the `names`."""
    files = generate(name)
    # a table or view part that is no longer generated loses its file
    if name == VIEWS:
        shutil.rmtree(SQL / VIEWS, ignore_errors=True)
    elif name != FOLDER:
        for folder in (SQL / name, SQL / FOLDER / name):
            shutil.rmtree(folder, ignore_errors=True)
    for path, text in files.items():
        (SQL / path).parent.mkdir(parents=True, exist_ok=True)
        (SQL / path).write_text(text, encoding="utf-8", newline="\n")
    return f"{name}: {', '.join(files)}"


def prune() -> None:
    """Remove the folders of relational schemas that are gone."""
    for parent in (SQL, SQL / FOLDER):
        for folder in parent.iterdir() if parent.exists() else []:
            if folder.is_dir() and folder.name not in names():
                shutil.rmtree(folder)

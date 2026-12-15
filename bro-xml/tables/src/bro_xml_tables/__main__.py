"""bro-tables relational-schema [types…]
    write the relational schema and its DDL of each type (default: every type
    with choices) to bro-xml/tables/output/relational_schemas/ and ddl/

bro-tables load <type> <postgres URI> <file or directory>…
"""

from __future__ import annotations

import json
import sys

from .paths import DDL, RELATIONAL_SCHEMAS, types
from .postgres import load
from .postgres.ddl import ddl
from .relational_schema import build


def write_relational_schema(name: str) -> None:
    relational_schema = build(name)
    RELATIONAL_SCHEMAS.mkdir(parents=True, exist_ok=True)
    DDL.mkdir(parents=True, exist_ok=True)
    (RELATIONAL_SCHEMAS / f"{name}.json").write_text(
        json.dumps(relational_schema.to_json(), ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    (DDL / f"{name}.sql").write_text(ddl(relational_schema), encoding="utf-8")
    columns = sum(len(t.columns) for t in relational_schema.tables)
    print(f"{name}: {len(relational_schema.tables)} tables, {columns} columns")


def main(argv: list[str] | None = None) -> None:
    argv = sys.argv[1:] if argv is None else argv
    if argv and argv[0] == "load":
        load.main(argv[1:])
        return
    if not argv or argv[0] != "relational-schema":
        sys.exit(__doc__)
    for name in argv[1:] or types():
        write_relational_schema(name)


if __name__ == "__main__":
    main()

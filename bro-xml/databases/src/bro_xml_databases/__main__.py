"""bro-databases ddl [types…]
    write the Postgres DDL of each type's relational schema (default: every type
    with one) to bro-xml/databases/output/postgres/

bro-databases load <type> <postgres URI> <file or directory>…

The relational schemas themselves are schemagen's:
`uv run python -m bro_xml_schemagen.relational_schemas`.
"""

from __future__ import annotations

import sys

from bro_xml_schemagen.relational_schemas import read, types

from .paths import POSTGRES_DDL
from .postgres import load
from .postgres.ddl import ddl


def write_ddl(name: str) -> None:
    POSTGRES_DDL.mkdir(parents=True, exist_ok=True)
    (POSTGRES_DDL / f"{name}.sql").write_text(ddl(read(name)), encoding="utf-8")
    print(f"{name}: {POSTGRES_DDL / f'{name}.sql'}")


def main(argv: list[str] | None = None) -> None:
    argv = sys.argv[1:] if argv is None else argv
    if argv and argv[0] == "load":
        load.main(argv[1:])
        return
    if not argv or argv[0] != "ddl":
        sys.exit(__doc__)
    for name in argv[1:] or types():
        write_ddl(name)


if __name__ == "__main__":
    main()

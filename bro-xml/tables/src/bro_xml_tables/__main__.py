"""bro-tables <command> [types…]

  corpus      sample documents from BRO's API into bro-xml/testdata/corpus/<type>.json
  profile     summarise what the corpus holds per field: bro-xml/tables/output/profile/<type>.profile.json
  layout      write the table layout and its DDL: bro-xml/tables/output/layouts/, ddl/

bro-tables load <type> <postgres URI> <file or directory>…
bro-tables tasks <type> <postgres URI>
"""

from __future__ import annotations

import json
import sys

from . import corpus, load, profile, tasks
from .ddl import ddl
from .layout import build
from .paths import DDL, LAYOUTS, types


def write_layout(name: str) -> None:
    layout = build(name)
    LAYOUTS.mkdir(parents=True, exist_ok=True)
    DDL.mkdir(parents=True, exist_ok=True)
    (LAYOUTS / f"{name}.json").write_text(
        json.dumps(layout.to_json(), ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    (DDL / f"{name}.sql").write_text(ddl(layout), encoding="utf-8")
    columns = sum(len(t.columns) for t in layout.tables)
    print(f"{name}: {len(layout.tables)} tables, {columns} columns")


COMMANDS = {
    "corpus": corpus.write_corpus,
    "profile": profile.write_profile,
    "layout": write_layout,
}


def main(argv: list[str] | None = None) -> None:
    argv = sys.argv[1:] if argv is None else argv
    if argv and argv[0] in {"load", "tasks"}:
        {"load": load.main, "tasks": tasks.main}[argv[0]](argv[1:])
        return
    if not argv or argv[0] not in COMMANDS:
        sys.exit(__doc__)
    for name in argv[1:] or list(types()):
        COMMANDS[argv[0]](name)


if __name__ == "__main__":
    main()

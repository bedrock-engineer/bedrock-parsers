"""Copy what schemagen generates into each parser, so that a parser is complete without
schemagen: the object schemas, the relational schemas and the SQL, not the code lists.

uv run python -m bro_xml_schemagen.copy_to_parsers
"""

from __future__ import annotations

import shutil
from pathlib import Path

from .paths import OUTPUT, PARSER_SCHEMAS, RELATIONAL_SCHEMAS, SCHEMAS, SQL

COPIED = (SCHEMAS, RELATIONAL_SCHEMAS, SQL)


def files(root: Path) -> dict[str, bytes]:
    """The files in a folder, by their path in it."""
    return {
        path.relative_to(root).as_posix(): path.read_bytes()
        for path in sorted(root.rglob("*"))
        if path.is_file()
    }


def copied() -> dict[str, bytes]:
    """What every parser has a copy of, by its path in the output."""
    return {
        f"{folder.relative_to(OUTPUT).as_posix()}/{path}": content
        for folder in COPIED
        for path, content in files(folder).items()
    }


def copy() -> None:
    for parser in PARSER_SCHEMAS:
        for folder in COPIED:
            target = parser / folder.relative_to(OUTPUT)
            if target.exists():
                shutil.rmtree(target)
            shutil.copytree(folder, target)
        print(f"copied to {parser}")


if __name__ == "__main__":
    copy()

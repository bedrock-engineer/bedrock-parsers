"""The parser's output for each document in bro-xml/testdata/<type>/, against the
`<document>.expected.json` committed next to it.

Run as a script, it writes those files: `just expected [cpt ...]`. They record what
the parser does, right or wrong, so read the diff before committing it.
"""

import json
import sys
from itertools import zip_longest
from pathlib import Path

import pytest
from bro_xml_parser import Parser

BRO_XML = Path(__file__).resolve().parents[2]
DOCUMENTS = sorted((BRO_XML / "testdata").glob("*/*.xml"))


def expected_path(document: Path) -> Path:
    return document.with_suffix(".expected.json")


def parsed_as_json(document: Path) -> str:
    bro_type = document.parent.name
    schema = BRO_XML / "schemagen/output/schemas" / f"{bro_type}-object.schema.json"
    parser = Parser(json.loads(schema.read_text(encoding="utf-8")))
    return to_json(parser.parse(document.read_bytes())) + "\n"


def to_json(value, indent: str = "") -> str:
    """JSON with each object of only plain values on one line: a CSV row, a code, a
    location. A changed row is then one changed line in a diff."""
    inner = indent + "  "
    if isinstance(value, dict) and any(
        isinstance(v, dict | list) for v in value.values()
    ):
        fields = [f"{json.dumps(k)}: {to_json(v, inner)}" for k, v in value.items()]
        return "{\n" + ",\n".join(inner + f for f in fields) + f"\n{indent}}}"
    if isinstance(value, list) and value:
        items = [to_json(v, inner) for v in value]
        return "[\n" + ",\n".join(inner + i for i in items) + f"\n{indent}]"
    return json.dumps(value, ensure_ascii=False, allow_nan=False)


@pytest.mark.parametrize("document", DOCUMENTS, ids=lambda d: d.name)
def test_the_parser_reproduces_the_expected_output(document):
    expected = expected_path(document).read_text(encoding="utf-8").splitlines()
    produced = parsed_as_json(document).splitlines()
    # Only the first differences: pytest's own diff of a 13 MB document takes minutes.
    differences = [
        f"line {number}: expected {old}, got {new}"
        for number, (old, new) in enumerate(zip_longest(expected, produced), 1)
        if old != new
    ]
    assert differences[:5] == []


def test_every_expected_output_has_its_document():
    expected = set((BRO_XML / "testdata").glob("*/*.expected.json"))
    assert expected == {expected_path(d) for d in DOCUMENTS}


if __name__ == "__main__":
    types = sys.argv[1:]
    for document in DOCUMENTS:
        if not types or document.parent.name in types:
            path = expected_path(document)
            path.write_text(parsed_as_json(document), encoding="utf-8", newline="\n")
            print(path.relative_to(BRO_XML))

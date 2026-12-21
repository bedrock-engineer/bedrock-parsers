"""The tables against the corpus of real documents (bro-xml/testdata/<bro type>/corpus.tar.zst):
every value lands in exactly one cell, the rows fit their Arrow schema and no
rule of the relational schema is broken, and what the relational schema leaves out
never holds a value."""

import json
from collections import Counter
from collections.abc import Iterator

import pytest
from bro_xml_parser import (
    NotTheRegistrationObject,
    Parser,
    object_hash,
    object_schema,
    project,
)
from bro_xml_parser.arrow import arrow_tables
from bro_xml_schemagen.paths import BRO_XML
from bro_xml_schemagen.relational_schemas import read, types
from bro_xml_schemagen.relational_schemas.model import RelationalSchema

# Does every value the parser produces land in exactly one cell?
#
# For one parsed document, every non-null value is counted by its field path (list
# indices collapsed), under the (table, column) that the relational schema says holds that
# path, and every non-null cell under its (table, column). A location is its x, y
# and epsg; a code is its code and its codeSpace, a measure its value and uom, a void
# date its voidReason. A list of values is one cell, which counts once per value. The two counts must be
# equal cell by cell, except a codeSpace the relational schema keeps as its column's
# code list; a path the relational schema leaves out (`omitted`) must hold nothing.


def leaves(node, path: str = "") -> Iterator[str]:
    """The path of every non-null value in a parsed object, once per value."""
    if isinstance(node, list):
        for item in node:
            yield from leaves(item, path)
    elif isinstance(node, dict):
        if set(node) == {"voidReason"}:
            yield f"{path}/voidReason"
        elif set(node) == {"code", "codeSpace"}:
            yield path
            yield f"{path}/codeSpace"
        else:
            for key, value in node.items():
                yield from leaves(value, f"{path}/{key}")
    elif node is not None:
        yield path


def produced(parsed: dict) -> Counter:
    return Counter(leaves(parsed))


def stored(relational_schema: RelationalSchema, rows: dict[str, list[dict]]) -> Counter:
    """Values per (table, column), without the columns of the keys."""
    counts: Counter = Counter()
    for table in relational_schema.tables:
        for row in rows.get(table.name, []):
            for column in table.value_columns:
                cell = row.get(column.name)
                if cell is not None:
                    counts[table.name, column.name] += (
                        len(cell) if isinstance(cell, list) else 1
                    )
    return counts


def differences(
    relational_schema: RelationalSchema, parsed: dict, rows: dict[str, list[dict]]
) -> dict[str | tuple, tuple]:
    """Where produced and stored counts differ, as (produced, stored): by the
    (table, column) that should hold a value, or by its path if none does."""
    cells = relational_schema.cells()
    # only the BRO-ID is in several tables
    assert {path for path, found in cells.items() if len(found) > 1} == {"/broId"}
    code_lists = {
        f"{path}/codeSpace"
        for path, ((table, column), *_) in cells.items()
        if next(
            c for c in relational_schema.table(table).columns if c.name == column
        ).code_list
    }
    have: Counter = Counter()
    for path, count in produced(parsed).items():
        if path not in code_lists:
            for cell in cells.get(path, [path]):
                have[cell] += count
    put = stored(relational_schema, rows)
    return {
        key: (have.get(key, 0), put.get(key, 0))
        for key in sorted(set(have) | set(put), key=str)
        if have.get(key, 0) != put.get(key, 0)
    }


@pytest.fixture(scope="module")
def corpus(corpus_type, documents):
    name = corpus_type
    parser = Parser(object_schema(name))
    parsed, warnings = [], {}
    for bro_id, xml in documents(name):
        try:
            result = parser.parse(xml)
        except NotTheRegistrationObject as error:
            assert error.found == "BRO_DO"
            continue
        parsed.append((bro_id, result.object))
        warnings[bro_id] = result.warnings
    return name, read(name), parsed, warnings


def test_every_value_the_parser_produces_lands_in_exactly_one_cell(corpus):
    _, relational_schema, parsed, _ = corpus
    failures = {}
    for bro_id, document in parsed:
        rows = project(relational_schema.to_json(), document, object_hash(document))
        if diff := differences(relational_schema, document, rows):
            failures[bro_id] = diff
    assert failures == {}


def test_what_the_relational_schema_leaves_out_holds_nothing(corpus):
    _, relational_schema, parsed, _ = corpus
    held = {
        path
        for _, document in parsed
        for path in produced(document)
        if any(path == o or path.startswith(o + "/") for o in relational_schema.omitted)
    }
    assert held == set()


def test_the_rows_fit_their_arrow_schema_and_break_no_constraint(corpus):
    _, relational_schema, parsed, _ = corpus
    broken = set()
    for bro_id, document in parsed:
        rows = project(relational_schema.to_json(), document, object_hash(document))
        # raises when a value does not fit its column's type
        arrow_tables(relational_schema.to_json(), rows)
        for table in relational_schema.tables:
            for row in rows[table.name]:
                for column in table.columns:
                    if not column.nullable and row[column.name] is None:
                        broken.add((table.name, column.name, "not null"))
                for choice in table.choice:
                    filled = sum(row[c] is not None for c in choice.columns)
                    if filled > 1 or (not choice.nullable and not filled):
                        broken.add((table.name, ", ".join(choice.columns), "choice"))
    assert broken == set()


def test_no_document_parses_with_warnings(corpus):
    _, _, _, warnings = corpus
    assert [b for b, w in warnings.items() if w] == []


# Every BRO type against the parser's examples (bro-xml/testdata/<bro type>/), until it
# has a corpus: few documents, but the only ones most BRO types have.
EXAMPLES = sorted((BRO_XML / "testdata").glob("*/*.expected.json"))


@pytest.mark.parametrize(
    "path",
    [p for p in EXAMPLES if p.parent.name in types()],
    ids=lambda p: f"{p.parent.name}/{p.name.removesuffix('.expected.json')}",
)
def test_every_value_of_an_example_lands_in_exactly_one_cell(path):
    relational_schema = read(path.parent.name)
    document = json.loads(path.read_text(encoding="utf-8"))
    rows = project(relational_schema.to_json(), document, object_hash(document))
    # raises when a value does not fit its column's type
    arrow_tables(relational_schema.to_json(), rows)
    assert differences(relational_schema, document, rows) == {}

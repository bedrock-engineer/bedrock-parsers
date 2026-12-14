"""The tables against the corpus of real documents (bro-xml/testdata/corpus/<type>.tar.zst):
every value lands in exactly one cell, no constraint rejects a document, and what
the layout leaves out never holds a value."""

import pytest
from bro_xml_parser import NotTheRegistrationObject, Parser
from bro_xml_tables.constraints import violations
from bro_xml_tables.corpus import documents
from bro_xml_tables.coverage import differences, produced
from bro_xml_tables.layout import build
from bro_xml_tables.paths import CORPUS, object_schema
from bro_xml_tables.project import project

TYPES = sorted(p.name.removesuffix(".tar.zst") for p in CORPUS.glob("*.tar.zst"))


@pytest.fixture(scope="module", params=TYPES)
def corpus(request):
    name = request.param
    parser = Parser(object_schema(name))
    parsed = []
    for bro_id, xml in documents(name):
        try:
            parsed.append((bro_id, parser.parse(xml)))
        except NotTheRegistrationObject as error:
            assert error.found == "BRO_DO"
    return name, build(name), parsed


def test_every_value_the_reader_produces_lands_in_exactly_one_cell(corpus):
    _, layout, parsed = corpus
    failures = {}
    for bro_id, document in parsed:
        if diff := differences(layout, document, project(layout, document, bro_id)):
            failures[bro_id] = diff
    assert failures == {}


def test_what_the_layout_leaves_out_holds_nothing(corpus):
    _, layout, parsed = corpus
    held = {
        path
        for _, document in parsed
        for path in produced(document)
        if any(path == o or path.startswith(o + ".") for o in layout.omitted)
    }
    assert held == set()


def test_no_constraint_rejects_a_corpus_document(corpus):
    name, _, _ = corpus
    assert violations(name) == []


def test_no_document_parses_with_warnings(corpus):
    _, _, parsed = corpus
    assert [b for b, d in parsed if d["warnings"]] == []

"""Each parser has its own copy of the schemas, so that it needs no schemagen."""

import pytest
from bro_xml_schemagen.copy_to_parsers import copied, files
from bro_xml_schemagen.paths import PARSER_SCHEMAS


@pytest.mark.parametrize("parser", PARSER_SCHEMAS, ids=lambda p: p.parent.name)
def test_each_parser_has_a_copy_of_what_schemagen_generates(parser):
    in_parser, generated = files(parser), copied()
    assert sorted(in_parser) == sorted(generated)
    different = [path for path in generated if in_parser[path] != generated[path]]
    assert different == [], "run `just schemas`"

"""The meta-schemas in input/keywords/: the vocabularies, and BRO-XML's, which combines them."""

from __future__ import annotations

import json

import pytest
from bro_xml_schemagen.paths import KEYWORDS, META_SCHEMA, META_SCHEMA_SUFFIX
from bro_xml_schemagen.object_schemas import object_schema_validator
from jsonschema.exceptions import ValidationError

PREFIXES = ("bedrock:", "bro:")


def keywords(path) -> set[str]:
    properties = json.loads(path.read_text(encoding="utf-8"))["properties"]
    return {name for name in properties if name.startswith(PREFIXES)}


def test_bro_lists_every_keyword_of_its_vocabularies():
    meta = json.loads(META_SCHEMA.read_text(encoding="utf-8"))
    listed = set(meta["propertyNames"]["anyOf"][1]["enum"])
    defined = set().union(*map(keywords, KEYWORDS.glob(f"*{META_SCHEMA_SUFFIX}")))
    assert listed == defined


@pytest.mark.parametrize(
    "path", sorted(KEYWORDS.glob(f"bedrock-*{META_SCHEMA_SUFFIX}")), ids=str
)
def test_a_vocabulary_holds_no_bro_keyword(path):
    assert all(name.startswith("bedrock:") for name in keywords(path))


ROOT = {"bedrock:format": "2.0", "bedrock:namespaces": {}}
CRS = {"EPSG:28992": {"name": "RD", "pos": ["easting", "northing"]}}


def test_bro_accepts_a_crs_with_its_name():
    object_schema_validator().validate({**ROOT, "bedrock:crs": CRS})


@pytest.mark.parametrize(
    "entry",
    [{"pos": ["easting", "northing"]}, {**CRS["EPSG:28992"], "nmae": "RD"}],
    ids=["without BRO's name", "with an unknown field"],
)
def test_bro_rejects_a_crs(entry):
    with pytest.raises(ValidationError):
        object_schema_validator().validate(
            {**ROOT, "bedrock:crs": {"EPSG:28992": entry}}
        )


def test_bro_rejects_a_decode_its_parser_does_not_implement():
    with pytest.raises(ValidationError):
        object_schema_validator().validate(
            {"properties": {"a": {"bedrock:at": "./a", "bedrock:decode": "wkt"}}}
        )


@pytest.mark.parametrize("keyword", ["bedrock:dekode", "bro:voidReasn"])
def test_bro_rejects_an_unknown_keyword_deep_in_the_schema(keyword):
    with pytest.raises(ValidationError):
        object_schema_validator().validate(
            {"properties": {"a": {"items": {"properties": {"b": {keyword: "x"}}}}}}
        )

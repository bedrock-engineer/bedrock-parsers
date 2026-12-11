"""SWE DataArray: a CSV block whose columns BRO defines in a separate SWE record,
which a curation `columns` patch names."""

import pytest
from bro_xml_schemagen import Curation, object_schema

from .xsd import swe_root

RESULT_TYPE = """
<xs:complexType name="TestResultType">
  <xs:complexContent>
    <xs:extension base="swe:DataArrayType">
      <xs:sequence><xs:element name="values" type="swe:EncodedValuesPropertyType"/></xs:sequence>
    </xs:extension>
  </xs:complexContent>
</xs:complexType>"""

RECORD = """<?xml version="1.0" encoding="UTF-8"?>
<swe:DataRecord xmlns:swe="http://www.opengis.net/swe/2.0">
  <swe:field name="depth">
    <swe:Quantity>
      <swe:nilValues><swe:NilValues><swe:nilValue reason="unknown">-999999</swe:nilValue></swe:NilValues></swe:nilValues>
      <swe:uom code="m"/>
    </swe:Quantity>
  </swe:field>
  <swe:field name="layers"><swe:Count/></swe:field>
  <swe:field name="soil"><swe:Category/></swe:field>
</swe:DataRecord>
"""

RECORD_URL = "https://example.org/test_record.xml"


def curation(patches: dict) -> Curation:
    return Curation.from_json({"patches": patches}, fetch={RECORD_URL: RECORD}.get)


COLUMNS = {"columns": {"record": RECORD_URL, "name": "TestResultRecord"}}


def test_a_data_array_is_decoded_as_rows_of_the_columns_its_record_defines():
    schema = object_schema(
        swe_root(
            '<xs:element name="result" type="t:TestResultType"/>', types=RESULT_TYPE
        ),
        "Root",
        curation=curation({"result": COLUMNS}),
    )

    encoding = "./t:result/swe:encoding/swe:TextEncoding"
    assert schema["properties"]["result"] == {
        "type": "array",
        "items": {"$ref": "#/$defs/TestResultRecord"},
        "bro:decoder": {
            "name": "columns",
            "values": "./t:result/swe:values | ./t:result/t:values",
            "record": {
                "href": "https://example.org/test_record.xml",
                "name": "TestResultRecord",
                "at": "./t:result/swe:elementType/@name",
            },
            "rowSeparator": {"attr": f"{encoding}/@blockSeparator", "default": ";"},
            "colSeparator": {"attr": f"{encoding}/@tokenSeparator", "default": ","},
            "decimalSeparator": {
                "attr": f"{encoding}/@decimalSeparator",
                "default": ".",
            },
            "count": "./t:result/swe:elementCount/swe:Count/swe:value",
            "columns": [
                {"name": "depth", "type": "number", "unit": "m", "nil": ["-999999"]},
                {"name": "layers", "type": "integer"},
                {"name": "soil", "type": "string"},
            ],
        },
        "bro:occurs": "1..1",
    }
    assert schema["$defs"]["TestResultRecord"] == {
        "title": "TestResultRecord",
        "type": "object",
        "properties": {
            "depth": {"type": ["number", "null"], "bro:unit": "m"},
            "layers": {"type": ["integer", "null"]},
            "soil": {"type": ["string", "null"]},
        },
        "required": ["depth", "layers", "soil"],
        "additionalProperties": False,
    }


def test_two_data_arrays_of_one_type_hold_the_records_their_patches_name():
    other = RECORD.replace('name="depth"', 'name="height"')
    schema = object_schema(
        swe_root(
            """
            <xs:element name="result" type="t:TestResultType"/>
            <xs:element name="other" type="t:TestResultType"/>
            """,
            types=RESULT_TYPE,
        ),
        "Root",
        curation=Curation.from_json(
            {
                "patches": {
                    "result": COLUMNS,
                    "other": {
                        "columns": {
                            "record": "https://example.org/other.xml",
                            "name": "Other",
                        }
                    },
                }
            },
            fetch={RECORD_URL: RECORD, "https://example.org/other.xml": other}.get,
        ),
    )

    assert schema["$defs"]["TestResultRecord"]["required"][0] == "depth"
    assert schema["$defs"]["Other"]["required"][0] == "height"


def test_a_data_array_without_a_record_is_an_error():
    with pytest.raises(ValueError, match="DataArray needs a columns patch"):
        object_schema(
            swe_root(
                '<xs:element name="result" type="t:TestResultType"/>', types=RESULT_TYPE
            ),
            "Root",
        )


def test_a_columns_patch_on_what_is_not_a_data_array_is_an_error():
    with pytest.raises(ValueError, match="result: a columns patch on what is not"):
        object_schema(
            swe_root('<xs:element name="result" type="xs:string"/>'),
            "Root",
            curation=curation({"result": COLUMNS}),
        )

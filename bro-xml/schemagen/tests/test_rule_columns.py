"""SWE DataArray: a CSV block whose columns BRO defines in a separate SWE record,
which the supplement's `records` names."""

import pytest
from bro_xml_schemagen import Supplement, object_schema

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


def supplement(records: dict) -> Supplement:
    return Supplement.from_json(
        {
            "records": {
                "source": {"description": "a citation"},
                "objectProperties": records,
            }
        },
        fetch={RECORD_URL: RECORD}.get,
    )


RESULT = {"href": RECORD_URL, "name": "TestResultRecord"}


def test_a_data_array_is_decoded_as_rows_of_the_columns_its_record_defines():
    schema = object_schema(
        swe_root(
            '<xs:element name="result" type="t:TestResultType"/>', types=RESULT_TYPE
        ),
        "Root",
        supplement=supplement({"result": RESULT}),
    )

    encoding = "./t:result/swe:encoding/swe:TextEncoding"
    assert schema["properties"]["result"] == {
        "type": "array",
        "items": {"$ref": "#/$defs/TestResultRecord"},
        "bedrock:decoder": {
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
            "columns": ["depth", "layers", "soil"],
        },
    }
    assert schema["$defs"]["TestResultRecord"] == {
        "title": "TestResultRecord",
        "type": "object",
        "properties": {
            # Null only where the record names a text that stands for no value.
            "depth": {
                "type": ["number", "null"],
                "bedrock:unit": "m",
                "bedrock:nil": ["-999999"],
            },
            "layers": {"type": "integer"},
            "soil": {"type": "string"},
        },
        "required": ["depth", "layers", "soil"],
        "additionalProperties": False,
    }


def test_two_data_arrays_of_one_type_hold_the_records_the_supplement_names():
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
        supplement=Supplement.from_json(
            {
                "records": {
                    "source": {"description": "a citation"},
                    "objectProperties": {
                        "result": RESULT,
                        "other": {
                            "href": "https://example.org/other.xml",
                            "name": "Other",
                        },
                    },
                }
            },
            fetch={RECORD_URL: RECORD, "https://example.org/other.xml": other}.get,
        ),
    )

    assert schema["$defs"]["TestResultRecord"]["required"][0] == "depth"
    assert schema["$defs"]["Other"]["required"][0] == "height"


def test_a_property_holding_swe_s_own_data_array_is_decoded_as_its_rows():
    schema = object_schema(
        swe_root(
            '<xs:element name="result" type="swe:DataArrayPropertyType"/>',
        ),
        "Root",
        supplement=supplement({"result": RESULT}),
    )

    result = schema["properties"]["result"]
    assert result["items"] == {"$ref": "#/$defs/TestResultRecord"}
    assert result["bedrock:decoder"]["record"]["at"] == (
        "./t:result/swe:DataArray/swe:elementType/@name"
    )


def test_a_data_array_without_a_record_is_an_error():
    with pytest.raises(ValueError, match="DataArray needs its SWE record"):
        object_schema(
            swe_root(
                '<xs:element name="result" type="t:TestResultType"/>', types=RESULT_TYPE
            ),
            "Root",
        )


def test_a_record_for_what_is_not_a_data_array_is_an_error():
    with pytest.raises(
        ValueError, match="result: a record for what is not a DataArray"
    ):
        object_schema(
            swe_root('<xs:element name="result" type="xs:string"/>'),
            "Root",
            supplement=supplement({"result": RESULT}),
        )

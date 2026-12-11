"""SWE DataArray: a CSV block whose columns BRO defines in a separate SWE record."""

from bro_xml_schemagen import Record, object_schema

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

RECORDS = {
    "TestResultType": Record(
        href="https://example.org/test_record.xml", name="TestResultRecord", xml=RECORD
    ),
}


def test_a_data_array_is_decoded_as_rows_of_the_columns_its_record_defines():
    schema = object_schema(
        swe_root(
            '<xs:element name="result" type="t:TestResultType"/>', types=RESULT_TYPE
        ),
        "Root",
        records=RECORDS,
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


def test_a_data_array_without_a_record_is_an_error():
    try:
        object_schema(
            swe_root(
                '<xs:element name="result" type="t:TestResultType"/>', types=RESULT_TYPE
            ),
            "Root",
        )
    except ValueError as error:
        assert "TestResultType" in str(error)
    else:
        raise AssertionError("expected a ValueError naming the DataArray type")

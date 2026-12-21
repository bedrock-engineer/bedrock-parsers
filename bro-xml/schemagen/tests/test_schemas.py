"""The registration objects: the elements of an XSD that can hold a BRO entry, and the
one object schema they share."""

import pytest
import xmlschema
from bro_xml_schemagen.object_schemas import (
    registration_objects,
    shared_object_schema,
    with_registration_object,
    with_standardized_crs,
)

from .xsd import xsd


def messages(elements: str) -> xmlschema.XMLSchema:
    return xmlschema.XMLSchema(
        xsd(
            f"""
  <xs:element name="RegistrationObject" abstract="true"/>
  <xs:element name="AbstractCharacteristics" abstract="true"/>
  {elements}"""
        )
    )


def test_an_element_stands_in_for_the_registration_object_directly_or_through_another():
    found = registration_objects(
        messages(
            """
  <xs:element name="CPT_O_DP" substitutionGroup="t:CPT_O"/>
  <xs:element name="CPT_O" substitutionGroup="t:RegistrationObject"/>"""
        )
    )

    assert found == ["CPT_O", "CPT_O_DP"]


def test_the_characteristics_and_the_message_are_no_registration_objects():
    found = registration_objects(
        messages(
            """
  <xs:element name="CPT_O" substitutionGroup="t:RegistrationObject"/>
  <xs:element name="CPT_C" substitutionGroup="t:AbstractCharacteristics"/>
  <xs:element name="dispatchDocument"/>"""
        )
    )

    assert found == ["CPT_O"]


def test_an_xsd_without_a_registration_object_is_an_error():
    with pytest.raises(ValueError, match="stands in for RegistrationObject"):
        registration_objects(messages('<xs:element name="dispatchDocument"/>'))


def test_registration_objects_with_the_same_object_properties_share_a_schema():
    properties = {"properties": {"broId": {"type": "string"}}}
    schemas = {name: {"title": name, **properties} for name in ("GMW_PO", "GMW_PPO")}

    assert shared_object_schema(schemas) == properties


def test_registration_objects_with_other_object_properties_are_an_error():
    schemas = {
        "GMW_PO": {"title": "GMW_PO", "properties": {}},
        "GMW_PPO": {"title": "GMW_PPO", "properties": {"history": {}}},
    }

    with pytest.raises(
        ValueError, match="GMW_PPO: other object properties than GMW_PO"
    ):
        shared_object_schema(schemas)


def test_the_first_object_property_is_the_name_of_the_registration_object():
    schema = with_registration_object(
        {"properties": {"broId": {}}, "required": ["broId"]}, ["GMW_PO", "GMW_PPO"]
    )

    assert list(schema["properties"]) == ["registrationObject", "broId"]
    assert schema["required"] == ["registrationObject", "broId"]
    assert schema["properties"]["registrationObject"]["enum"] == ["GMW_PO", "GMW_PPO"]


def test_an_xsd_with_an_object_property_of_that_name_is_an_error():
    with pytest.raises(
        ValueError, match="an object property registrationObject of its own"
    ):
        with_registration_object(
            {"properties": {"registrationObject": {}}, "required": []}, ["GMW_PO"]
        )


def test_a_standardized_location_is_always_in_etrs89():
    schema = with_standardized_crs(
        {
            "properties": {
                "standardizedLocation": {
                    "properties": {"location": {"$ref": "#/$defs/Location"}}
                }
            }
        }
    )
    location = schema["properties"]["standardizedLocation"]["properties"]["location"]
    assert location == {
        "$ref": "#/$defs/Location",
        "properties": {"epsg": {"const": "EPSG:4258"}},
    }

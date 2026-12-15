"""The check on the `registrationObject` each input/<type>-xsd-supplement.json names."""

import pytest
import xmlschema
from bro_xml_schemagen.schemas import check_registration_object

from .xsd import xsd

MESSAGES = xmlschema.XMLSchema(
    xsd(
        """
  <xs:element name="RegistrationObject" abstract="true"/>
  <xs:element name="CPT_O" substitutionGroup="t:RegistrationObject"/>
  <xs:element name="CPT_O_DP" substitutionGroup="t:CPT_O"/>
  <xs:element name="dispatchDocument"/>"""
    )
)


def test_a_registration_object_passes():
    check_registration_object(MESSAGES, "CPT_O")


def test_an_element_standing_in_for_one_through_another_passes():
    check_registration_object(MESSAGES, "CPT_O_DP")


def test_another_element_is_an_error():
    with pytest.raises(ValueError, match="dispatchDocument does not stand in"):
        check_registration_object(MESSAGES, "dispatchDocument")


def test_an_unknown_element_is_an_error():
    with pytest.raises(ValueError, match="CPT_X is not a global element"):
        check_registration_object(MESSAGES, "CPT_X")

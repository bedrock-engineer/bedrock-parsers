"""Inline XSDs for the rule tests: each test declares only the idiom it exercises."""

TEST_NS = "urn:test"


def xsd(body: str, *, imports: str = "", namespaces: str = "") -> str:
    """A schema in the `t:` namespace (`urn:test`) whose global elements are `body`."""
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<xs:schema xmlns:xs="http://www.w3.org/2001/XMLSchema" xmlns:t="{TEST_NS}" {namespaces}
    targetNamespace="{TEST_NS}" elementFormDefault="qualified">
  {imports}
  {body}
</xs:schema>
"""


def root(children: str, *, types: str = "") -> str:
    """A schema whose global element `Root` holds the `children` in a sequence."""
    return xsd(
        f"""
  <xs:element name="Root">
    <xs:complexType><xs:sequence>{children}</xs:sequence></xs:complexType>
  </xs:element>
  {types}"""
    )


GML_NS = "http://www.opengis.net/gml/3.2"
XLINK_NS = "http://www.w3.org/1999/xlink"

# The GML idioms BRO's GML profile uses, in miniature. xlink comes with xmlschema.
GML = f"""<?xml version="1.0" encoding="UTF-8"?>
<xs:schema xmlns:xs="http://www.w3.org/2001/XMLSchema" xmlns:gml="{GML_NS}" xmlns:xlink="{XLINK_NS}"
    targetNamespace="{GML_NS}" elementFormDefault="qualified" attributeFormDefault="unqualified">
  <xs:import namespace="{XLINK_NS}"/>
  <xs:attributeGroup name="AssociationAttributeGroup">
    <xs:attribute ref="xlink:type"/><xs:attribute ref="xlink:href"/>
    <xs:attribute name="nilReason" type="xs:string"/>
  </xs:attributeGroup>
  <xs:complexType name="AbstractGMLType" abstract="true">
    <xs:attribute name="id" type="xs:ID" use="required" form="qualified"/>
  </xs:complexType>

  <xs:complexType name="DirectPositionType">
    <xs:simpleContent><xs:extension base="gml:doubleList"/></xs:simpleContent>
  </xs:complexType>
  <xs:simpleType name="doubleList"><xs:list itemType="xs:double"/></xs:simpleType>
  <xs:complexType name="PointType">
    <xs:complexContent>
      <xs:extension base="gml:AbstractGMLType">
        <xs:sequence><xs:element name="pos" type="gml:DirectPositionType"/></xs:sequence>
        <xs:attribute name="srsName" type="xs:anyURI"/>
      </xs:extension>
    </xs:complexContent>
  </xs:complexType>
  <xs:element name="Point" type="gml:PointType"/>
  <xs:complexType name="PointPropertyType">
    <xs:sequence minOccurs="0"><xs:element ref="gml:Point"/></xs:sequence>
    <xs:attributeGroup ref="gml:AssociationAttributeGroup"/>
  </xs:complexType>

  <xs:element name="AbstractTimeObject" type="gml:AbstractGMLType" abstract="true"/>
  <xs:complexType name="TimeInstantType">
    <xs:complexContent>
      <xs:extension base="gml:AbstractGMLType">
        <xs:sequence><xs:element name="timePosition" type="xs:dateTime"/></xs:sequence>
      </xs:extension>
    </xs:complexContent>
  </xs:complexType>
  <xs:element name="TimeInstant" type="gml:TimeInstantType" substitutionGroup="gml:AbstractTimeObject"/>
  <xs:complexType name="TimePeriodType">
    <xs:complexContent>
      <xs:extension base="gml:AbstractGMLType">
        <xs:sequence>
          <xs:element name="beginPosition" type="xs:dateTime"/>
          <xs:element name="endPosition" type="xs:dateTime"/>
        </xs:sequence>
      </xs:extension>
    </xs:complexContent>
  </xs:complexType>
  <xs:element name="TimePeriod" type="gml:TimePeriodType" substitutionGroup="gml:AbstractTimeObject"/>
  <xs:complexType name="TimeObjectPropertyType">
    <xs:sequence minOccurs="0"><xs:element ref="gml:AbstractTimeObject"/></xs:sequence>
    <xs:attributeGroup ref="gml:AssociationAttributeGroup"/>
  </xs:complexType>
  <xs:complexType name="TimeInstantPropertyType">
    <xs:sequence minOccurs="0"><xs:element ref="gml:TimeInstant"/></xs:sequence>
    <xs:attributeGroup ref="gml:AssociationAttributeGroup"/>
  </xs:complexType>

  <xs:element name="AbstractFeature" type="gml:AbstractGMLType" abstract="true"/>
  <xs:complexType name="FeaturePropertyType">
    <xs:sequence minOccurs="0"><xs:element ref="gml:AbstractFeature"/></xs:sequence>
    <xs:attributeGroup ref="gml:AssociationAttributeGroup"/>
  </xs:complexType>
  <xs:complexType name="ReferenceType">
    <xs:sequence/>
    <xs:attributeGroup ref="gml:AssociationAttributeGroup"/>
  </xs:complexType>
</xs:schema>
"""


SWE_NS = "http://www.opengis.net/swe/2.0"

# SWE's DataArray, in miniature: a CSV block with its encoding.
SWE = f"""<?xml version="1.0" encoding="UTF-8"?>
<xs:schema xmlns:xs="http://www.w3.org/2001/XMLSchema" xmlns:swe="{SWE_NS}"
    targetNamespace="{SWE_NS}" elementFormDefault="qualified">
  <xs:complexType name="EncodedValuesPropertyType" mixed="true">
    <xs:sequence><xs:any processContents="lax" minOccurs="0" maxOccurs="unbounded"/></xs:sequence>
  </xs:complexType>
  <xs:complexType name="TextEncodingType">
    <xs:attribute name="decimalSeparator" type="xs:string" default="."/>
    <xs:attribute name="tokenSeparator" type="xs:string" use="required"/>
    <xs:attribute name="blockSeparator" type="xs:string" use="required"/>
  </xs:complexType>
  <xs:complexType name="DataArrayType">
    <xs:sequence>
      <xs:element name="elementCount" type="xs:string"/>
      <xs:element name="elementType" type="xs:string"/>
      <xs:element name="encoding" minOccurs="0">
        <xs:complexType><xs:sequence><xs:element name="TextEncoding" type="swe:TextEncodingType"/></xs:sequence></xs:complexType>
      </xs:element>
      <xs:element name="values" type="swe:EncodedValuesPropertyType" minOccurs="0"/>
    </xs:sequence>
  </xs:complexType>
  <xs:element name="DataArray" type="swe:DataArrayType"/>
  <xs:complexType name="DataArrayPropertyType">
    <xs:sequence><xs:element ref="swe:DataArray"/></xs:sequence>
  </xs:complexType>
</xs:schema>
"""


def swe_root(children: str, *, types: str = "") -> list[str]:
    """Like `root`, with `swe:` (a miniature SWE) importable."""
    main = xsd(
        f"""
  <xs:element name="Root">
    <xs:complexType><xs:sequence>{children}</xs:sequence></xs:complexType>
  </xs:element>
  {types}""",
        imports=f'<xs:import namespace="{SWE_NS}"/>',
        namespaces=f'xmlns:swe="{SWE_NS}"',
    )
    return [main, SWE]


def gml_root(children: str, *, types: str = "") -> list[str]:
    """Like `root`, with `gml:` (a miniature GML) and `xlink:` importable."""
    main = xsd(
        f"""
  <xs:element name="Root">
    <xs:complexType><xs:sequence>{children}</xs:sequence></xs:complexType>
  </xs:element>
  {types}""",
        imports=f'<xs:import namespace="{GML_NS}"/>',
        namespaces=f'xmlns:gml="{GML_NS}"',
    )
    return [main, GML]

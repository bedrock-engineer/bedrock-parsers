# Glossary

The words we use for reading ground investigation files into objects and tables.

## Every format

**Object**:
What the parser returns for one file, with values nested inside it. A part of it that holds
values of its own is an object too.

**Object schema**:
The JSON Schema of the object that the parser returns for one file.

**Relational schema**:
The tables that the data of a ground investigation data format becomes, with their
columns and keys.
_Avoid_: table schema (that is one table), layout (too generic), data model (too generic)

## BRO

**BRO-XML**:
The XML format of the BRO, with an XSD for each BRO type. One file in this format is a
"BRO-XML file".
_Dutch_: IMBRO/XML
_Avoid_: IMBRO (also the name of a quality regime), a BRO-XML (say: a BRO-XML file)

**BRO entry**:
One entry in the BRO, such as one CPT or one monitoring well, with its own BRO-ID. Its data
can change over time, so a BRO-XML file holds the entry as it was when the file was made.
_Dutch_: registratieobject (in a text that isn't about the BRO: BRO-registratieobject)
_Avoid_: BRO object, registration object, record (that is a SWE record), document

**BRO type**:
A kind of BRO entry: CPT, BHR-GT, BHR-G, GMW, GMN, GLD, GAR or FRD. Each has its own XSD.
_Dutch_: type registratieobject
_Avoid_: BRO object type, domain

**Groundwater monitoring**:
The five BRO types around a groundwater monitoring well. Only the well has a location of its own, so
the others are located through it
([BRO's explanation](https://storymaps.arcgis.com/stories/4db18f8d6789481793962e0379323447)).

- **GMW**: the well. It has one or more tubes, each with one filter.
- **GMN**: a network of measuring points, each of them a tube, with the purpose of the monitoring.
- **GLD**: groundwater levels, measured in a filter.
- **GAR**: the composition of the groundwater, measured in a filter.
- **FRD**: the formation resistance, measured along a tube.

A tube has no BRO-ID. The others refer to it with the BRO-ID of the well and the `tubeNumber`.
_Avoid_: well for the tube, filter for the tube

**Waterbodem**:
The bottom of a body of water. One of BRO's codes for `local_vertical_reference_point`; on land
the code is `maaiveld`. Both are ground level: the height where the ground starts. The code stays
Dutch in the tables; in English text, write "bottom of the water".
_Avoid_: bed, surface

**Code list**:
A named list of the refcodes BRO allows for a value, such as `urn:bro:cpt:QualityClass`.
BRO can add refcodes to it in a new version.
_Dutch_: waardelijst
_Avoid_: domain, enumeration

**Refcode**:
One code in a code list, such as `klasse2` in `urn:bro:cpt:QualityClass`. BRO publishes
each one with a description in Dutch.
_Dutch_: waarde

**`bedrock:` and `bro:` keywords**:
What our object schemas add to JSON Schema that allows us to parse BRO-XML: where a value
sits in the XML and how to read it. Plain JSON Schema says what the value may be. `bedrock:`
keywords hold for any XML format, `bro:` keywords only for BRO-XML.
_Avoid_: vocabulary, dialect, extension

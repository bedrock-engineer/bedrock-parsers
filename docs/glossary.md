# Glossary

The words we use for reading ground investigation files into objects and tables.

## Every format

**Object**:
What the parser returns for one file, with values nested inside it. A part of it that holds
values of its own is an object too.

**Object property**:
A named value in an object, such as `finalDepth`. The value can also be a list or another object.
In the object schema it is under `properties`.
_Avoid_: property (in GML, that is an element that holds an object), field (in Arrow, that is a column of a table), column
(that is in a table)

**Object schema**:
The JSON Schema of the object that the parser returns for one file.

**Relational schema**:
The tables that the data of a ground investigation data format becomes, with their
columns and keys.
_Avoid_: table schema (that is one table), layout (too generic), data model (too generic)

**Column**:
A named value that every row of a table has, such as `final_depth`. Most columns get their value from
an object property.
_Avoid_: field, object property (that is in an object)

**schemagen**:
The program that generates the schemas.

**Parser**:
The program that reads files in two steps: it parses a file into an object, and builds related
tables from those objects.

## BRO

**BRO**:
The Dutch Subsurface Register: the public register with data about the subsurface of the
Netherlands. Dutch public authorities have to deliver their data to it.
_Dutch_: Basisregistratie Ondergrond

**BRO-XML**:
The XML format of the BRO, with an XSD for each BRO registration type. One file in this format is a "BRO-XML file".
_Avoid_: IMBRO (also the name of a quality regime), a BRO-XML (say: a BRO-XML file)

**BRO entry**:
One entry in the BRO, such as one CPT or one monitoring well, with its own BRO-ID. It is also
called a BRO registration object, after the name in BRO's XSD. We prefer "BRO entry". You can
request one from the BRO's API as a BRO-XML file. Its data can change over time, so there can be
several versions of it.
_Dutch_: registratieobject (in a text that isn't about the BRO: BRO-registratieobject)
_Avoid_: registration object without "BRO" in front (except in a name from BRO's XSD, such as
`registrationObject`), BRO object, record (that is a SWE record), document

**BRO-ID**:
The ID of a BRO entry, such as `CPT000000179849`. All versions of an entry have the same one.

**BRO registration type**:
A kind of BRO entry, with its own XSD. The BRO has more types than the eight we read, such as
BHR-P (soil boreholes) and SFR (soil profiles). We read the five of groundwater monitoring, see
below, and:

- **CPT**: a cone penetration test.
- **BHR-GT**: a geotechnical borehole.
- **BHR-G**: a geological borehole.

_Dutch_: type registratieobject
_Avoid_: BRO type, BRO object type, domain

**Groundwater monitoring**:
The five BRO registration types around a groundwater monitoring well. Only the well has a location of its own, so
the others are located through it
([BRO's explanation](https://storymaps.arcgis.com/stories/4db18f8d6789481793962e0379323447)).

- **GMW**: the well. It has one or more tubes, each with one filter.
- **GMN**: a network of measuring points, with the purpose of the monitoring. Each point is in one tube
  at a time, and that tube can be replaced.
- **GLD**: groundwater levels, measured in a filter.
- **GAR**: the composition of the groundwater, measured in a filter.
- **FRD**: the formation resistance, measured along a tube.

A tube has no BRO-ID. The others refer to it with the BRO-ID of the well and the `tubeNumber`.
_Avoid_: well for the tube, filter for the tube

**Quality regime**:
How strict the BRO was about the data of an entry. IMBRO is the normal one. IMBRO/A is for older data,
and allows values to be missing that IMBRO requires.
_Dutch_: kwaliteitsregime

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

**GML, O&M and SWE**:
Three international standards that BRO's XSDs build on. GML describes locations and times. O&M
(Observations & Measurements) describes what was measured and how. SWE describes blocks of measured
values, such as the CSV tables in a CPT.

**Supplement**:
What BRO publishes outside the XSD and schemagen needs, in one file per BRO registration type.

**`bedrock:` and `bro:` keywords**:
What our object schemas add to JSON Schema that allows us to parse BRO-XML: where a value
sits in the XML and how to read it. Plain JSON Schema says what the value may be. `bedrock:`
keywords hold for any XML format, `bro:` keywords only for BRO-XML.
_Avoid_: vocabulary, dialect, extension

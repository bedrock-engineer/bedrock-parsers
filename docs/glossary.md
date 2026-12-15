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
_Avoid_: table schema (that is one table), data model (too generic)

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
A kind of BRO entry: CPT, BHR-GT, BHR-G, GMW or GLD. Each has its own XSD.
_Dutch_: type registratieobject
_Avoid_: BRO object type, domain

**Code list**:
A named list of the refcodes BRO allows for a value, such as `urn:bro:cpt:QualityClass`.
BRO can add refcodes to it in a new version.
_Dutch_: waardelijst
_Avoid_: domain, enumeration

**Refcode**:
One code in a code list, such as `klasse2` in `urn:bro:cpt:QualityClass`. BRO publishes
each one with a description in Dutch.
_Dutch_: waarde

**`bro:` keywords**:
What our object schemas add to JSON Schema that allows us to parse BRO-XML: where a value
sits in the XML and how to read it. Plain JSON Schema says what the value may be.
_Avoid_: vocabulary, dialect, extension

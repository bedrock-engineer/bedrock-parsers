# Ground investigation file formats

The language of the parsers: how ground investigation files (BRO XML, AGS, GEF)
are read into tables that mirror the source, before anything maps them to a
canonical schema.

## Language

**Registration object**:
One BRO record of one dataset type (a CPT, a BHR-GT, a GMW), identified by its
`bro_id`. The unit a BRO XML parser reads: one registration object becomes one
row in its root table plus the rows of its child tables.
_Avoid_: location (that is `bedrock-geo`'s term for one investigation
occurrence, which it maps from a registration object), sounding, object.

**Source-native table**:
A table whose structure is the source format's own: a BRO XSD element group, an
AGS group, a GEF header block. Names, values and units are as received; only
keys are added.
_Avoid_: raw table (the source may already be processed), canonical table (that
is what `bedrock-geo` maps these into).

**Object schema**:
The JSON Schema of one registration object as a parser outputs it: nested, one
document per object, with `bro:` keywords that say where each value sits in the
XML and how to decode it. Generated from the XSD. Only formats with nested
sources have one; AGS has none.

**Relational schema**:
The source-native tables of one format, with their columns, keys, relations and
per-column metadata such as units and codelists. Generated from the object
schema for BRO, and from the data dictionary for AGS.

**Curation**:
What the generator is told that the XSD cannot say: which element fills a slot the
XSD leaves open, which SWE record defines a CSV block's columns, which fields
BRO's documentation says a type does not use. Data, per type, in
`bro-xml/schemagen/curation/<type>.json`; never code.
_Avoid_: override, config.

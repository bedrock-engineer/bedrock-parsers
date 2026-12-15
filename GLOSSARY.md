# Ground investigation file formats

The language of the parsers: how ground investigation files (BRO XML, AGS, GEF)
are read into tables that mirror the source, before anything maps them to a
canonical schema.

## Language

**BRO type**:
One kind of registration object BRO holds: CPT, BHR-GT, BHR-G, GMW, GMN, GLD,
GAR, FRD. The `<type>` in every path (`input/bro/cpt.json`, `cpt.schema.json`).
Each has its own XSD and its own code lists.
_Avoid_: registration type, dataset type, domain (BRO's refcodes API uses that
for a code list).

**Groundwater monitoring**:
The BRO types around a groundwater monitoring well, and how they refer to each
other. Only GMW (the well) has a physical location; the others are tied to it
and are located through it. A GMW has tubes, each with one filter, numbered by
`tubeNumber`; a tube has no BRO id, so every reference to one is the pair (GMW
`broId`, `tubeNumber`). GLD (levels) and GAR (water composition) refer to the
filter they were measured in, FRD (formation resistance) to the tube it was
measured along; all three also refer to one or more GMNs they were done for. A
GMN (network) records a legal framework, a monitoring purpose and its measuring
points, each a tube. The GLD XSD allows a GLD with no GMN; BRO's text says one or
more.
Source: BRO's story map on groundwater monitoring ("Binnen het
grondwatermonitoringsdomein … kent alleen de grondwatermonitoringput een
fysieke locatie."),
https://storymaps.arcgis.com/stories/4db18f8d6789481793962e0379323447.
_Avoid_: well for the tube, filter for the tube (they share a key, not a meaning).

**Registration object**:
One BRO record of one BRO type (a CPT, a BHR-GT, a GMW), identified by its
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

**`bro:` keywords**:
What the object schema adds to JSON Schema: where a value sits in the XML and
how its text is decoded, never what the value may be (plain JSON Schema says
that). Checked by `bro-xml/schemagen/keywords/bro.meta.schema.json`; what a
reader does with each is in `keywords/READER.md`.
_Avoid_: vocabulary, dialect, extension.

**Code list**:
A list of the codes BRO allows in one coded element, such as
`urn:bro:cpt:QualityClass`, versioned per release. A code's `codeSpace` names
it, and the object schema fixes that as a `const`. Downloaded from BRO's
refcodes API into `bro-xml/schemagen/output/refcodes/`.
_Avoid_: codelist, domain, enumeration (BRO's lists change between releases;
the XSD does not enumerate them).

**Waterbodem**:
The bottom of a body of water. One of BRO's codes for
`local_vertical_reference_point`; on land the code is `maaiveld`. Both are ground
level: the height where the ground starts. The code stays Dutch in the tables; in
English text, write "bottom of the water".
_Avoid_: bed, surface.

**Relational schema**:
The source-native tables of one BRO type, with their columns, keys, relations
and per-column metadata such as units and code lists: the tabular counterpart of
the object schema. Derived from the object schema by a fixed convention plus the
choices, in `bro-xml/tables/output/relational_schemas/<type>.json`; the DDL is
generated from it. For AGS it comes from the data dictionary. The Postgres schema
its tables live in (`cpt`) is its `postgres_schema`.
_Avoid_: layout (too generic), data model, schema on its own.

**Supplement**:
What BRO publishes beside its XSD and the generator is told: which element fills a
slot the XSD leaves open, which SWE record defines a CSV block's columns, which
`gml:id`s BRO registers, which fields BRO says a type does not use. Facts, each with its source; never our choices. Data, per type,
in `bro-xml/schemagen/input/bro/<type>.json` beside the type's XSD and
registration object; never code.
_Avoid_: curation, override, config.

**Choices**:
What we decide that neither BRO nor its XSD does, such as a table's name or a
field left out of the tables because BRO never fills it. Data, per component, in
`<component>/input/choices/<type>.json`, each with its reason.
_Avoid_: curation.

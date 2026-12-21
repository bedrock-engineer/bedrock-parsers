# BRO object schema

Each BRO type has one object schema, in `bro-xml/schemagen/output/schemas/<type>-object.schema.json`.
It is a JSON Schema (2020-12) of the object a parser returns, plus `bedrock:` and `bro:` keywords that say
where each value sits in the XML and how to read it. A parser that understands these keywords
can read every BRO type, without knowing anything about CPTs or monitoring wells.

This document has two parts:

- [How the schemas are generated](#how-the-schemas-are-generated), for people who change them
- [How a parser uses a schema](#how-a-parser-uses-a-schema), for people who write a parser

## What a CPT becomes

Part of the parser's output for `CPT000000179849.xml`:

```
cpt object                             the object for one CPT
├── registrationObject: "CPT_O"
├── broId: "CPT000000179849"
├── deliveredLocation
│   └── location: {x, y, epsg}
├── conePenetrometerSurvey
│   ├── trajectory
│   │   └── finalDepth: 20.062         the unit, m, is in the schema
│   ├── conePenetrationTest
│   │   ├── phenomenonTime
│   │   │   └── timePosition
│   │   ├── resultTime
│   │   │   └── timePosition
│   │   └── cptResult: [945 rows × 25 columns]
│   └── dissipationTest: [ … ]
└── registrationHistory
    └── …
```

- `registrationObject` is the XML element that was read. For a GMW it says whether you have the
  current data, see [BRO data quirks](bro-data-quirks.md#a-gmw-comes-as-it-is-now-or-as-it-was-first-delivered).
- `cptResult` always has all 25 columns. The ones the test did not measure are null;
  `parameters` says which it measured. The rows are in the order of the file, which is not
  always the order of penetration.
- `timePosition` is text, not a date. GML also allows a URI and a number there. The same holds
  for every other GML time, such as `beginPosition` and `endPosition` in GLD.

The full output of every test document is next to it, in
`bro-xml/testdata/<type>/<document>.expected.json`.

## How the schemas are generated

```
just schemas          # every BRO type
just schemas cpt      # one BRO type
just refcodes         # the code lists that the schemas name, from BRO's refcodes API
```

The generator is in `bro-xml/schemagen/`:

```
bro-xml/schemagen/
├── input/                              what the generator reads, see "The input"
│   ├── crs.json
│   ├── cpt-source.json                 and one for each other BRO type
│   ├── cpt-table-choices.json          our choices for the tables, see relational-schema.md
│   └── keywords/                       the meta-schemas, see "The meta-schema"
│       ├── bedrock-xml.meta.schema.json   the bedrock: keywords for XML in general
│       ├── bedrock-gml.meta.schema.json   the bedrock: keywords for GML and SWE Common
│       └── bro.meta.schema.json        BRO-XML's format: both, plus the bro: keywords
├── relational-schema.schema.json       the format of a relational schema
├── src/bro_xml_schemagen/
│   ├── generator/                      from XSD to object schema: walk, supplement and emit
│   │   └── rules/                      one module per rule, such as yes_no.py
│   ├── schemas/                        runs the generator for each BRO type
│   ├── relational/                     from object schema to relational schema
│   └── refcodes/                       downloads the code lists
├── output/                             generated, so don't edit it
│   ├── schemas/
│   │   └── cpt-object.schema.json      and one for each other BRO type
│   ├── relational_schemas/
│   │   └── cpt-relational-schema.json  and one for each type with table choices
│   └── refcodes/                       one file per code list
└── tests/
```

The XSDs are downloaded once, into `.cache/bro-xsd/` at the root of the repo. The generator then
works in these steps:

```
cpt-source.json ──► XSD ──► walk ──► rules ──► emit ──► cpt-object.schema.json
       │                                ▲
       └── supplement ──────────────────┘
```

- **walk** turns the XSD into a tree of elements. It knows XSD, but not BRO or GML.
- **rules** rewrite the constructions that BRO and the OGC standards use, one module each. For
  example, a `gml:Point` becomes `{x, y, epsg}`, and `ja`/`nee` becomes a boolean.
- **supplement** adds what BRO publishes outside the XSD.
- **emit** writes the tree as JSON Schema with `bedrock:` and `bro:` keywords. Descriptions come from the XSD, in
  Dutch. The result is checked against the meta-schema `bro.meta.schema.json`, which rejects an
  unknown `bedrock:` or `bro:` keyword.

### The input

The input is in `bro-xml/schemagen/input/`. The rules that hold for every type, such as `ja`/`nee`
becoming a boolean, are in the Python code.

| File | What it holds | Whose |
|---|---|---|
| `<type>-source.json`, such as `cpt-source.json` | Where the XSD is, and what BRO publishes outside it | Facts from BRO |
| `keywords/*.meta.schema.json` | The format of an object schema: which `bedrock:` and `bro:` keywords exist, and what each may hold | Ours |
| `crs.json` | The CRSs of a location | Facts from BRO |

**`<type>-source.json`** is where the generator starts for a BRO type. It starts with the URL of the XSD (`xsd`). To add a BRO type, add its file.

The rest of the file is the supplement. Each section is one kind of fact, names the fields it is
about, and gives the `source` that says so:

| Section | What it says |
|---|---|
| `records` | The SWE record of each CSV block: its columns, with their types and units. The XSD only says that there is a block |
| `elements` | Which element BRO puts in a place that the XSD leaves open, such as `gml:TimeInstant` |
| `decodes` | How to read a value that has no type in the XSD |
| `ids` | Which elements have a `gml:id` that BRO registers. It becomes an `id` field |
| `notUsed` | Fields that the XSD allows, but that BRO says the type does not use. They are left out |

Generating fails when a section has no `source`, or names a field that does not exist. So a
supplement that no longer fits a new XSD is noticed.

**`crs.json`** lists the three CRSs that a BRO location can have, with the order
of the coordinates in `gml:pos`: easting first in RD (EPSG:28992), latitude first in ETRS89 (EPSG:4258)
and WGS84 (EPSG:4326). BRO's catalogue lists them in
[§5.2.8](https://docs.geostandaarden.nl/bro/gmw/#x5-2-8-coordinatenpaar).

### The meta-schema

`bro-xml/schemagen/input/keywords/bro.meta.schema.json` is the format of the object schemas: JSON Schema
2020-12 plus every `bedrock:` and `bro:` keyword, with what each may hold. The generator writes this format and
checks every schema it writes against it, so an unknown `bedrock:` or `bro:` keyword is an error; a parser reads
the format. It is JSON Schema rather than Python, so JSON Schema tools and parsers in other languages
can use it.

The prefix says who a keyword holds for. A `bedrock:` keyword holds for XML in general, or for GML and
SWE Common: another XML format, such as DOV-XML or DIGGS, would use it too. A `bro:` keyword holds only
for BRO-XML: `bro:registrationObjects` and `bro:voidReason`. The prefix also keeps our keywords apart
from JSON Schema's own (`bedrock:format` beside `format`, `bedrock:type` beside `type`).

The keywords come in vocabularies, one meta-schema each, and `bro.meta.schema.json` combines them:

| File | Keywords | Holds for |
|---|---|---|
| `bedrock-xml.meta.schema.json` | `format`, `source`, `namespaces`, `type`, `choice`, `at`, `each`, `decode`, `unit` | Any XML format |
| `bedrock-gml.meta.schema.json` | `crs`, `nil`, `decoder`, and the decodes `code`, `measure`, `quantity` and `gmlLocation` | XML formats built on GML and SWE Common |
| `bro.meta.schema.json` | `bro:registrationObjects`, `bro:voidReason`; BRO's `name` for each CRS | BRO-XML |

A vocabulary only says what each of its keywords may hold. The format's meta-schema, here
`bro.meta.schema.json`, decides the rest: which decodes its parser implements (`bedrock:decode` is
any string in a vocabulary), what it adds to a vocabulary's keyword (BRO's `name` in a CRS), and
which keywords exist at all, so that an unknown one is an error. A format for DOV-XML would combine
`bedrock-xml` with a vocabulary of its own and leave out `bedrock-gml`. The keywords of every
vocabulary apply in every subschema: each meta-schema has `$dynamicAnchor: meta`, as JSON Schema's
own vocabularies do.

### The elements that can hold a BRO entry

An XSD has more than one element that can hold a BRO entry. The generator finds them: they are the
elements in the XSD's own namespace that stand in for `brocom:RegistrationObject` (its substitution
group), directly or through another element.

| BRO type | Elements |
|---|---|
| CPT | `CPT_O`, `CPT_O_DP` |
| BHR-GT | `BHR_GT_O`, `BHR_GT_O_DP` |
| BHR-G | `BHR_G_O`, `BHR_G_O_DP` |
| GMW | `GMW_PO`, `GMW_PO_DP`, `GMW_PPO`, `GMW_PPO_DP` |
| GMN | `GMN_PO`, `GMN_PO_DP`, `GMN_PPO`, `GMN_PPO_DP` |
| GLD | `GLD_O`, `GLD_O_DP` |
| GAR | `GAR_O`, `GAR_O_DP` |
| FRD | `FRD_O`, `FRD_O_DP` |

The BRO only gives the ones that end in `_DP` to the owner (*bronhouder*) of the entry and the party that
delivered it. The public API never returns them, so there is no test document with one.

All elements of a type have the same fields, so a type has one object schema. Generating fails when
their fields differ, or when the XSD has no such element. The schema lists the elements in
`bro:registrationObjects`, and gets a first field `registrationObject` that says which one was read.

### What gets lost

- Open content (`xs:any`) is read as one text, unless the supplement says which element it holds. In
  CPT this is only the case in two places that are always empty.
- Of `om:procedure`, only the link (`xlink:href`) is read, not any content inside it. In CPT this
  never occurs.

### What is not tested

An FRD can hold an electromagnetic measurement, but none of the 84 FRDs in BRO's API had one on
December 15, 2026. So no test document covers that part of the schema.

## How a parser uses a schema

This part is the specification of the `bedrock:` and `bro:` keywords, format 2.0. The Python parser,
`bro-xml/python_parser/src/bro_xml_parser/parser.py`, is the reference. A parser in another
language is right when it gives the same output for every document in `bro-xml/testdata/`.

All XPaths in a schema are XPath 1.0, relative to the node they are evaluated from, and use the
prefixes in the root's `bedrock:namespaces`.

### Format version

The root's `bedrock:format` is the version of the object schema format, `major.minor`. It is not the
version of BRO's XSD, which is `bedrock:source.version`. A parser implements one major version and
refuses a schema with another, or with none. A new minor version only adds things that a parser may
ignore.

### Namespaces

The root's `bedrock:namespaces` maps prefixes to namespace URIs. BRO publishes one XSD under several
version suffixes (`.../dsbhrg/3`, `.../dsbhrg/3.1`). So before reading, point each prefix at the URI
that the document declares for the same family. The family of a URI is the URI with `https://` read
as `http://`, and without a final `/<major>` or `/<major>.<minor>`. The declared URIs are the
`xmlns` attributes on the document element.

### Start

Start at the first child element of the element whose local name is `dispatchDocument`. Read it with
the root of the schema, which is an object.

When its local name is not in `bro:registrationObjects`, the document holds something else, and
the parser fails. For example, BRO answers with `brocom:BRO_DO` (a BRO-ID, `deregistered` and
`deregistrationTime`) for an entry it took out of registration.

### Text

The text of a node is its XPath string value, trimmed. An empty result counts as no text. The text
of an attribute is its value, also trimmed.

An element marked `xsi:nil="true"` holds no value. An object read at such an element is `null`, like
one whose element is absent. CPT's `zeroLoadMeasurement` can be nil, for example.

### Schema nodes

Each property schema is one of four kinds, checked in this order:

1. It has `bedrock:decoder`: a decoder (see [Columns](#columns)). It is read from the enclosing node and
   always counts as found.
2. It has `bedrock:decode`: a leaf.
3. Its `type` is `"array"`: an array.
4. Otherwise: an object.

A leaf or object with `bedrock:at` is read from the first node that `bedrock:at` selects. If there is none,
it has the empty value and counts as not found. Without `bedrock:at` it is read from the enclosing node.
The empty value is `[]` for an array and `null` for everything else.

An **object** reads each of its `properties` in order and always has every key: a property that was
not found has its empty value. An object counts as found. Its `bedrock:type`, the XSD type, and
`bedrock:choice`, which says exactly one of its fields is there, are not for reading: a parser ignores them.

An **array** selects its item nodes with `bedrock:each` and reads `items` from each. An item that is not
found (a leaf without text) is skipped. The array counts as found when `bedrock:each` selected at least
one node, even if every item was skipped.

### Leaves

A leaf counts as found when its node has text, except a location and an `elementName`, which count as
found when their node exists.

| `bedrock:decode` | Value |
|---|---|
| `text` | The text |
| `date` | The text if it is `YYYY`, `YYYY-MM`, `YYYY-MM-DD` or an `xs:dateTime`, unchanged. Other text warns and gives `null`. With `bro:voidReason`, see [Partial dates](#partial-dates) |
| `number` | A decimal number (see [Numbers](#numbers)) |
| `integer` | An integer (see [Numbers](#numbers)) |
| `boolean` | `true` for `ja`/`true`/`1`, `false` for `nee`/`false`/`0` (upper or lower case). Other text warns and gives `null` |
| `code` | `{ code, codeSpace }`: the text and the `@codeSpace` attribute. No codeSpace warns and gives `null` |
| `measure` | `{ value, uom }`: a number and the `@uom` attribute. No uom warns and gives `null` |
| `quantity` | A number in the unit `bedrock:unit`. A `@uom` other than `bedrock:unit` warns and gives `null` |
| `gmlLocation` | `{ x, y, epsg }` (see [Locations](#locations)) |
| `elementName` | The local name of the node, such as `GMW_PO`. Only `registrationObject` has it, without `bedrock:at`, so it reads the element where the parser starts |

A leaf whose `bedrock:at` selects an attribute reads that attribute, such as an `id` field at
`./@gml:id`.

What the value may be is plain JSON Schema, which a parser does not need: whether it can be `null`
(only when the XSD lets the element be absent or nil), the `minItems` and `maxItems` of an array, and
the codeSpace of a code as a `const` (the URN of its code list). The output of a valid document is
valid against the schema.

#### Partial dates

A partial date in the BRO is a date, a year and month, a year, or a reason why the date is unknown
(`<brocom:voidReason>onbekend</brocom:voidReason>`). A `date` leaf with `bro:voidReason` first reads
the XPath that keyword gives. When that has text, the value is `{ "voidReason": <text> }`. Otherwise
it is the date, as above. Such a leaf counts as found when its node exists. The allowed reasons are
in the schema's `$defs/VoidReason`.

#### Numbers

Empty text, `-999999` and `NaN` (upper or lower case) are `null`. Otherwise the whole trimmed text
must be a number:

- `number`: `[+-]?(\d+(\.\d*)?|\.\d+)([eE][+-]?\d+)?`, the form of `xs:decimal` and `xs:double`
- `integer`: `[+-]?\d+`

Text that is not a number warns and gives `null`. `12abc` is not 12.

#### Locations

The node is a GML point property. The CRS comes from `@srsName` on the node, or else from a nested
`gml:Point/@srsName`. It has one of two forms:

- URN: `urn:ogc:def:crs:EPSG:<version>:<code>`, such as `urn:ogc:def:crs:EPSG::28992`
- URL: `http://www.opengis.net/def/crs/EPSG/<version>/<code>`, such as
  `http://www.opengis.net/def/crs/EPSG/0/28992`

Either becomes `EPSG:<code>`, which must be a key of the root's `bedrock:crs`. The coordinates are the
first two numbers, separated by whitespace, of the first `.//gml:pos`. `bedrock:crs` says what each one is
(`pos`): `x` is the easting or longitude, `y` the northing or latitude. So for ETRS89 and WGS84, which
give latitude first, the two are swapped.

The value is `null`, with a warning, when there is no srsName, when it has another form or names a CRS
that `bedrock:crs` does not list, or when there are no two coordinates. A third coordinate is left out, with
a warning. Without a `gml:pos` the value is `null`.

### Columns

`bedrock:decoder` with `name: "columns"` reads BRO's blocks of CSV inside the XML (SWE `DataArray`s). It is
read from the enclosing node.

- **Record**: the columns are those of the SWE `DataRecord` that BRO publishes for the block
  (`record.href`). The array's `items` is the schema of one row (a `$ref` to `$defs`). Each column is one of
  its properties, with the type of its cells (`number`, `integer`, `string` or `boolean`), the texts that
  stand for no value (`bedrock:nil`) and its unit (`bedrock:unit`). `columns` lists the names in the order of the
  CSV. When the document names another record (the text at `record.at`) than `record.name`, warn.
- **Text**: the text at `values`. No text gives `[]`.
- **Separators**: `rowSeparator`, `colSeparator` and `decimalSeparator` read the attribute at `attr`.
  - An attribute that exists but is empty or whitespace means any run of whitespace. BHR-GT declares
    `blockSeparator=" "`, for example.
  - A missing attribute means `default`.
  - Without `rowSeparator`, rows are separated by any run of whitespace. Without `colSeparator`, cells are
    separated by `,`.
  - A decimal separator other than `.` is read as `.` in number cells.
- **Rows**: split the trimmed text into rows, skip the empty ones, and split each row into cells. A row with
  fewer cells than there are columns is left out, with a warning. Cells after the last column are left out too, with a
  warning if they are not empty. Each column reads the cell at its position, trimmed.
- **Cells**: a cell is `null` when its text is one of the column's `bedrock:nil` values or, in a numeric column,
  a number equal to one. Otherwise it is read by its type. A number must match the whole text as in
  [Numbers](#numbers), but `-999999` has no special meaning here, and other text than its type allows
  warns and gives `null`. An empty cell is `null` without a warning.
- **Count**: when `count` selects a number of rows that differs from the number of decoded rows, warn.
- **Order**: rows stay in the order of the document. Every row has every column of the record.

### Warnings

A parser reads what it can, and says in `warnings` what it could not read. A parser returns the warnings
beside the object, not in it: they are a list of texts about the file, and the object is exactly what the
schema describes. For a document that is valid and that the schema covers, the list is empty.

| Warning | When |
|---|---|
| `Failed to parse <kind> value: "<text>"` | Text that is not a `float`, `integer`, `boolean` or `date` |
| `Coded value "<text>" has no codeSpace attribute` | A code without its code list |
| `Measured value "<text>" has no uom attribute` | A number without its unit |
| `Expected unit "<unit>" but found <found> for value "<text>"` | A number in another unit. `<found>` is the unit in quotes, or `none` |
| `Location "<pos>" has no srsName` | A point without a CRS |
| `Location CRS "<srsName>" is not one BRO allows` | A point in another CRS |
| `Location "<pos>" is not two coordinates` | A point with one coordinate, or with text that is not a number |
| `Location "<pos>" has more than two coordinates, only the first two were read` | A point with a height, for example |
| `CSV block declares record "<declared>", expected "<name>"` | A CSV block with other columns |
| `CSV block states <n> rows, decoded <m>` | Rows are missing, or there are too many |
| `Cells in CSV column "<name>" not of type <type>: <n>, the first is "<cell>" in row <r>` | Text in a column with numbers, for example |
| `CSV rows with fewer than <n> cells, left out: <m>, the first is row <r>` | |
| `CSV rows with more than <n> cells, the rest left out: <m>, the first is row <r>` | |
| `Elements not read at <path>: <n>, the first is "<text>"` | An element that is not in the schema, or that occurs more often than the schema says |
| `Text not read at <path>: <n>, the first is "<text>"` | Text next to the elements inside an object |
| `The document holds <n> BRO entries, only the first was read` | More than one element in `dispatchDocument` |

- **A warning with "the first is" is counted**, so the same problem in thousands of rows gives one warning.
- **Elements and text that were not read** come last. `<path>` has the local names of the elements, from the
  element where the parser started. An element in which nothing was read counts once, with all the text inside it.
  An element without text does not warn.
- **Attributes that were not read do not warn.** Many of them are only labels, such as `gml:id`.
- **`<text>` is cut off** after 60 characters in the warnings that are counted.

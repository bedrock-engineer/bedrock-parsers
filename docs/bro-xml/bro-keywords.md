# BRO keywords and parsing rules

This document says how to parse a BRO-XML file with an [object schema](bro-object-schema.md). It holds:

- **The `bedrock:` and `bro:` keywords**: what our object schemas add to JSON Schema, to say where a value sits in the
  XML and how to read it.
- **The documented rules** for what a schema can't say, such as where in the file to start, how to read a
  location, and when to warn.

It is the specification of format 2.0, and every parser follows it.

All XPaths in a schema are XPath 1.0, relative to the node they are evaluated from, and use the
prefixes in the root's `bedrock:namespaces`.

## The meta-schema

`bro-xml/schemagen/input/keywords/bro.meta.schema.json` is the format of the object schemas: JSON Schema
2020-12 plus every `bedrock:` and `bro:` keyword, with what each may hold. schemagen writes this format and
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

## Format version

The root's `bedrock:format` is the version of the object schema format, `major.minor`. It is not the
version of BRO's XSD, which is `bedrock:source.version`. A parser implements one major version and
refuses a schema with another, or with none. A new minor version only adds things that a parser may
ignore.

## Namespaces

The root's `bedrock:namespaces` maps prefixes to namespace URIs. BRO publishes one XSD under several
version suffixes (`.../dsbhrg/3`, `.../dsbhrg/3.1`). So before reading, point each prefix at the URI
that the document declares for the same family. The family of a URI is the URI with `https://` read
as `http://`, and without a final `/<major>` or `/<major>.<minor>`. The declared URIs are the
`xmlns` attributes on the document element.

## Start

Start at the first child element of the element whose local name is `dispatchDocument`. Read it with
the root of the schema, which is an object.

When its local name is not in `bro:registrationObjects`, the document holds something else, and
the parser fails. One case is
[an entry that was taken out of registration](bro-data-quirks.md#an-entry-that-was-taken-out-of-registration-has-no-data).

## Text

The text of a node is its XPath string value, trimmed. An empty result counts as no text. The text
of an attribute is its value, also trimmed.

An element marked `xsi:nil="true"` holds no value. An object read at such an element is `null`, like
one whose element is absent. CPT's `zeroLoadMeasurement` can be nil, for example.

## Schema nodes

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

## Leaves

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

### Partial dates

A partial date in the BRO is a date, a year and month, a year, or a reason why the date is unknown
(`<brocom:voidReason>onbekend</brocom:voidReason>`). A `date` leaf with `bro:voidReason` first reads
the XPath that keyword gives. When that has text, the value is `{ "voidReason": <text> }`. Otherwise
it is the date, as above. Such a leaf counts as found when its node exists. The allowed reasons are
in the schema's `$defs/VoidReason`.

### Numbers

Empty text is `null`. Otherwise the whole trimmed text must be a number:

- `number`: `[+-]?(\d+(\.\d*)?|\.\d+)([eE][+-]?\d+)?`, the form of `xs:decimal` and `xs:double`
- `integer`: `[+-]?\d+`

Text that is not a number warns and gives `null`. `12abc` is not 12. The same holds for `NaN` and `INF`,
which `xs:double` allows. BRO doesn't say what they mean outside a CSV block, and no test document has one
there.

### Locations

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

## Columns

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
  [Numbers](#numbers), and other text than its type allows warns and gives `null`. An empty cell is `null` without a warning.
- **Count**: when `count` selects a number of rows that differs from the number of decoded rows, warn.
- **Order**: rows stay in the order of the document. Every row has every column of the record.

## Warnings

A parser reads what it can, and says in `warnings` what it could not read. A parser returns the warnings
beside the object, not in it: they are a list of texts about the file, and the object is exactly what the
schema describes. For a document that is valid and that the schema covers, the list is empty, except for a `NaN` or `INF` (see [Numbers](#numbers)).

There are three kinds:

- **A value that can't be read**, such as a date that is not a date, a number in another unit, or a point in
  another CRS. The field becomes `null`. The sections above say when.
- **A CSV block that is not as expected**, such as a row with too few cells. [Columns](#columns) says when.
- **Something in the file that was not read**: an element that is not in the schema, or that occurs more often
  than the schema says, text next to the elements inside an object, or a second BRO entry in the file.

A warning says what is wrong, the text it is about, and where that is in the file:

```
Failed to parse date value: "late" at wellHistory/intermediateEvent[3]/eventDate
Element not read: 2943 times, the first is "-2.560" at observation[2]/…/qualifier[2]
```

- **The path** has the local names of the elements, from the element where the parser started. An element that
  occurs more than once in its parent has its number, from 1. Only the warning about a second BRO entry has no
  path.
- **The same problem at the same path gives one warning**, with how often it occurs and where the first one is.
  The numbers in the path don't count for this, so a problem in thousands of measurements is one warning.
- **An element in which nothing was read counts once**, with all the text inside it. An element without text does
  not warn.
- **Attributes that were not read do not warn.** Many of them are only labels, such as `gml:id`.
- **The text is cut off** after 60 characters.

# Reading BRO XML with an object schema

An object schema (`bro-xml/schemas/<type>.schema.json`) is a JSON Schema 2020-12
document describing the parsed output, plus `bro:` keywords describing where each
value sits in the BRO XML and how its text is decoded. A reader interprets the
schema; it needs no knowledge of individual BRO types. `bro.meta.schema.json`
checks every `bro:` keyword; this document says what a reader does with them.
`bro-xml/python/src/bro_xml_parser/parser.py` is the reference reader.

All XPaths in the schema are XPath 1.0, relative to the node they are evaluated
from, and use the prefixes in the root's `bro:namespaces`.

## Format version

The root's `bro:format` is the version of the object schema format, `major.minor`.
It is not BRO's schema release, which is `bro:source.version`. A reader implements
one major version and refuses a schema with another, or with none. A new minor
version only adds things a reader may ignore, such as new metadata. This document
describes format 1.0.

## Namespaces

The root's `bro:namespaces` maps prefixes to namespace URIs. BRO publishes one
schema under several version suffixes (`.../dsbhrg/3`, `.../dsbhrg/3.1`), so before
reading, re-point each prefix at the URI the document declares for the same
family. A URI's family is the URI with `https://` read as `http://` and a trailing
`/<major>` or `/<major>.<minor>` removed. The declared URIs are the `xmlns`
attributes on the document element.

## Start

Reading starts at the first child element of the element whose local name is
`dispatchDocument`. That element is read with the schema root, which is an object.

## Text

The text of a node is its XPath string value, trimmed. An empty result counts
as no text. An attribute's text is its value, trimmed the same way.

## Schema nodes

Each property schema is one of four kinds, checked in this order:

1. It has `bro:decoder`: a decoder (see Columns). It is read from the enclosing
   node and always counts as found.
2. It has `bro:decode`: a leaf.
3. Its `type` is `"array"`: an array.
4. Otherwise: an object.

A leaf or object with `bro:at` is read from the first node `bro:at` selects; if
there is none, its value is the empty value and it counts as not found. Without
`bro:at` it is read from the enclosing node. The empty value is `[]` for an array
and `null` for everything else.

An **object** reads each of its `properties` in order and always has every key:
a property that was not found has its empty value. An object counts as found.

An **array** selects its item nodes with `bro:each` and reads `items` from each.
An item that is not found (a leaf item without text) is skipped. The array counts
as found when `bro:each` selected at least one node, even if every item was
skipped.

## Leaves

A leaf counts as found when its node has text, except a location, which counts
as found when its node exists.

| `bro:decode` | Value |
|---|---|
| `text` | The text |
| `date` | The text if it is `YYYY`, `YYYY-MM`, `YYYY-MM-DD` or an `xs:dateTime`, verbatim; else `null`. With `bro:voidReason`, see Partial dates |
| `number` | A decimal number (see Numbers) |
| `integer` | An integer (see Numbers) |
| `boolean` | `true` for `ja`/`true`/`1`, `false` for `nee`/`false`/`0` (case-insensitive), else `null` |
| `code` | `{ code, codeSpace }`: the text and the `@codeSpace` attribute; no codeSpace warns and gives `null` |
| `measure` | `{ value, uom }`: a number and the `@uom` attribute; no uom warns and gives `null` |
| `quantity` | A number in the unit `bro:unit`; a `@uom` other than `bro:unit` warns and gives `null` |
| `gmlLocation` | `{ x, y, epsg }` (see Locations) |

A leaf whose `bro:at` selects an attribute reads that attribute, such as an `id`
field at `./@gml:id`.

These keywords are metadata for other consumers, such as a relational projection;
a reader ignores them: `bro:domain` (the URN of a code's codelist), `bro:unit` on a
CSV column, `bro:occurs` (XSD cardinality), `bro:nillable`, and `description` and
`bro:explanation` (the definition and explanation from the element's
`xs:documentation` in the XSD, in Dutch as BRO writes them).

### Partial dates

A BRO partial date is a choice of a date, a year-month, a year, or a reason the
date is unknown (`<brocom:voidReason>onbekend</brocom:voidReason>`). A `date` leaf
with `bro:voidReason` reads the XPath it gives first: when that has text, the
value is `{ "voidReason": <text> }`; otherwise it is the date as above. Such a
leaf counts as found when its node exists. The allowed reasons are the schema's
`$defs/VoidReason`.

### Numbers

Empty text, the sentinel `-999999` and `NaN` (any case) are `null`. Otherwise the
whole trimmed text must be a number: for `number` the `xs:decimal`/`xs:double`
form `[+-]?(\d+(\.\d*)?|\.\d+)([eE][+-]?\d+)?`, for `integer` `[+-]?\d+`. Text
that is not a number warns `Failed to parse float value: "<text>"` (or `integer`)
and gives `null`; `12abc` is not 12.

### Locations

The node is a GML point property. The CRS comes from `@srsName` on the node,
else from a nested `gml:Point/@srsName`; when it contains `EPSG:n` or `EPSG::n`
it becomes `EPSG:n`, otherwise it is kept as is. The coordinates are the first
two whitespace-separated numbers of the first `.//gml:pos`. If the CRS or either
coordinate is missing, the value is `null`.

`x` is always the easting or longitude and `y` the northing or latitude. A
`gml:pos` follows its CRS's axis order, which is latitude first for the CRSs
listed in the root's `bro:latitudeFirst` (EPSG:4258, every BRO
`standardizedLocation`); those are swapped.

## Columns

`bro:decoder` with `name: "columns"` decodes BRO's CSV-in-XML blocks (SWE
`DataArray`s). It is read from the enclosing node.

- **Record**: the columns are those of the SWE `DataRecord` BRO publishes for the
  block (`record.href`), copied into `columns` with each one's cell `type`,
  `unit` and `nil` values, so a reader needs only the schema. When the document's
  own record name (the text at `record.at`) is not `record.name`, warn
  `CSV block declares record "<declared>", expected "<name>"`.
- **Text**: the text at `values`. No text gives `[]`.
- **Separators**: `rowSeparator`, `colSeparator` and `decimalSeparator` read the
  attribute at `attr`; an attribute that exists but is empty or whitespace (BHR-GT
  declares `blockSeparator=" "`) means any run of whitespace; a missing attribute
  means `default`. Without `rowSeparator`, rows are separated by any run of
  whitespace; without `colSeparator`, cells by `,`. A decimal separator other than
  `.` is read as `.` in number cells.
- **Rows**: split the trimmed text into rows and skip empty ones. Split each row
  into cells. A row with fewer cells than there are columns is dropped. Each
  column reads the cell at its position, trimmed. A cell is `null` when its text
  is one of the column's `nil` values or, in a numeric column, a number equal to
  one. Otherwise it is read by its `type`: a number must match the whole text as
  in Numbers, without the sentinel rule and without warning; text that is not a
  number is `null`.
- **Count**: when `count` selects a row count and it differs from the number of
  decoded rows, warn `CSV block states <n> rows, decoded <m>`.
- **Order**: rows are kept in document order. Every row has every column of the
  record; a column the document did not measure is `null` in every row.

The `nil` values are those BRO's record declares (`swe:nilValue`): −999999 for
CPT and `NaN` for most BHR-GT columns.

# BRO keywords and parsing rules

This document says how to parse a BRO-XML file with an [object schema](bro-object-schema.md). It holds:

- **The `bedrock:` and `bro:` keywords**: what our object schemas add to JSON Schema, to say where a value sits in the
  XML and how to read it.
- **The documented rules** for what a schema can't say, such as where in the file to start, how to read a
  location, and when to warn.

It is the specification of format 3.0, and every parser follows it.

All XPaths in a schema are XPath 1.0, relative to the node they are evaluated from, and use the
prefixes in the root's `bedrock:namespaces`.

## The meta-schemas

Which keywords exist, and what each may hold, is in the meta-schemas in `bro-xml/schemagen/input/keywords/`:

| File | Keywords | Holds for |
|---|---|---|
| `bedrock-xml.meta.schema.json` | `bedrock:format`, `source`, `namespaces`, `type`, `choice`, `at`, `each`, `decode` and `unit` | Any XML format |
| `bedrock-gml.meta.schema.json` | `bedrock:crs`, `nil` and `decoder` | XML formats that use GML and SWE |
| `bro.meta.schema.json` | `bro:registrationObjects` and `bro:voidReason` | BRO-XML |

So the prefix says who a keyword is for. Another XML format, such as DOV-XML or DIGGS, could use the `bedrock:` keywords
too. The prefix also keeps our keywords apart from JSON Schema's own, such as `bedrock:type` and `type`.

`bro.meta.schema.json` is the format of our object schemas. It combines JSON Schema with the other two files, lists the
values of `bedrock:decode` that a parser must know, and adds BRO's name to each CRS. schemagen checks every object
schema against it, and an unknown `bedrock:` or `bro:` keyword is an error.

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

## The BRO registration type of a file

To read files of different BRO registration types, first find the BRO registration type of each. It is the one whose
object schema has the namespace of the element with the local name `dispatchDocument` in its `bedrock:namespaces`, when
you compare the [families](#namespaces). When there is none, or no such element, the parser refuses the file.

The element inside `dispatchDocument` does not say it: it is the same for every BRO registration type when
[an entry was taken out of registration](bro-data-quirks.md#an-entry-that-was-taken-out-of-registration-has-no-data).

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

Each object property schema is one of four kinds, checked in this order:

1. It has `bedrock:decoder`: a decoder (see [Columns](#columns)). It is read from the enclosing node and
   always counts as found.
2. It has `bedrock:decode`: a leaf.
3. Its `type` is `"array"`: an array.
4. Otherwise: an object.

A leaf or object with `bedrock:at` is read from the first node that `bedrock:at` selects. If there is none,
it has the empty value and counts as not found. Without `bedrock:at` it is read from the enclosing node.
The empty value is `[]` for an array and `null` for everything else.

An **object** reads each of its `properties` in order and always has every key: an object property that was
not found has its empty value. An object counts as found. Its `bedrock:type`, the XSD type, and
`bedrock:choice`, which says that exactly one of its object properties is there, are not for reading: a parser ignores them.

An **array** selects its item nodes with `bedrock:each` and reads `items` from each. An item that is not
found (a leaf without text) is skipped. The array counts as found when `bedrock:each` selected at least
one node, even if every item was skipped.

## Leaves

A leaf counts as found when its node has text, except a location and an `elementName`, which count as
found when their node exists.

| `bedrock:decode` | Value |
|---|---|
| `text` | The text |
| `date` | The text, unchanged, if it is a date that exists: `YYYY-MM-DD`. Other text warns and gives `null` |
| `dateTime` | The text, unchanged, if it is a date with a time and an offset from UTC, such as `2020-05-15T14:50:56+02:00`. Other text warns and gives `null`, also when only the offset is missing |
| `partialDate` | A date, a year and month, a year, or the reason why the date is unknown (see [Partial dates](#partial-dates)) |
| `number` | A decimal number (see [Numbers](#numbers)) |
| `integer` | An integer (see [Numbers](#numbers)) |
| `boolean` | `true` for `ja`/`true`/`1`, `false` for `nee`/`false`/`0` (upper or lower case). Other text warns and gives `null` |
| `code` | `{ code, codeSpace }`: the text and the `@codeSpace` attribute. No codeSpace warns and gives `null` |
| `measure` | `{ value, uom }`: a number and the `@uom` attribute. No uom warns and gives `null` |
| `quantity` | A number in the unit `bedrock:unit`. A `@uom` other than `bedrock:unit` warns and gives `null` |
| `gmlLocation` | `{ x, y, epsg }` (see [Locations](#locations)) |
| `elementName` | The local name of the node, such as `GMW_PO`. Only `registrationObject` has it, without `bedrock:at`, so it reads the element where the parser starts |

A leaf whose `bedrock:at` selects an attribute reads that attribute, such as an `id` object property at
`./@gml:id`.

What the value may be is plain JSON Schema, which a parser does not need: whether it can be `null`
(only when the XSD lets the element be absent or nil), the `minItems` and `maxItems` of an array, and
the codeSpace of a code as a `const` (the URN of its code list). The output of a valid document is
valid against the schema.

### Partial dates

A partial date in the BRO is a date, a year and month, a year, or a reason why the date is unknown
(`<brocom:voidReason>onbekend</brocom:voidReason>`). A `partialDate` leaf first reads
the XPath that `bro:voidReason` gives. When that has text, the value is `{ "voidReason": <text> }`. Otherwise
it is the text, unchanged, if that is `YYYY-MM-DD`, `YYYY-MM` or `YYYY`. Other text warns and gives `null`.
Such a leaf counts as found when its node exists. The allowed reasons are in the schema's `$defs/VoidReason`.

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

## Required values

An object always follows its schema. When an object property that can't be `null` has no value, the parser refuses the file with an
error that names the object property. That goes for a value that is missing, and for one that can't be read:

```
Required value missing: qualityRegime, deliveredLocation
Required value missing: observation[2]/resultTime/timePosition (3 times)
```

The names are those of the object properties. The path in front of an object property has the names of the elements, as in a
[warning](#warnings).

When you read many files with `to_arrow`, a file that is refused does not stop the rest. One Python warning names the files that are
refused, and each is only in [`source_file`](../relational-schema.md#the-source-files), with the reason.

## Warnings

A parser reads what it can, and says in warnings what it could not read. It returns the
warnings next to the object, not in it, so the object is exactly what the schema describes. For a document that is valid and that the schema covers,
it is empty, except for a `NaN` or `INF` (see [Numbers](#numbers)).

There are three kinds:

- **A value that can't be read**, such as a date that is not a date, a number in another unit, or a point in
  another CRS. The object property becomes `null`. The sections above say when. If it can't be `null`, the file is
  [refused](#required-values).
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

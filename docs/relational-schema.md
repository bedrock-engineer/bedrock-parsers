# Relational schema

A relational schema says which tables the data of a ground investigation data format
becomes, with their columns and keys.

For a format with nested objects, such as BRO-XML, it follows from the object schema by
the rules below, never from the data. So every object of a BRO registration type gives the same tables,
whether or not its optional parts are filled in. A format whose files already hold
tables, such as AGS, brings its own tables and keys, so these rules don't apply to it.

The relational schema is not made for one database. A location is plain numbers and text, and names fit every
database. The only thing that not every database has is a column with a list, such as `text[]` in Postgres.

The rules hold for every BRO registration type. Where they give no good answer for one, we decide, for example on
another name for a table. Those decisions, most with the reason, are in `bro-xml/schemagen/input/`, such as
`cpt-table-decisions.json`.

The examples are from BRO's CPTs. Not every rule occurs in a CPT, so some examples name
another BRO registration type. What is special about BRO is in
[BRO relational schema](bro-xml/bro-relational-schema.md).

## Which objects get a table

What an object becomes depends on how often it can occur. `0..1` means at most once, and
`*` means there is no maximum.

| How often it occurs | What it becomes | Example |
|---|---|---|
| `1..1`: always there | Columns in the table it sits in | `trajectory` → two columns in `cpt` |
| `0..1`: can be absent | Its own table | `additionalInvestigation` → `cpt_additional_investigation` |
| `0..1`, with one value inside | One column in the table it sits in | GMW: `sedimentSump` → `sediment_sump_length` in `gmw_monitoring_tube` |
| `0..1`, with two values inside | Two columns in the table it sits in | BHR-GT: `boringOperator` → two columns in `bhrgt` |
| `0..*`, `2..*`, `1..3`: a list of objects | Its own table, with one row per item | `dissipationTest` → `cpt_dissipation_test` |
| A list of single values | One column with a list, in the order of the file. Empty when there are none | BHR-GT: `boringProcedure` → `boring_procedure` |
| The same object in several places | One table, shared by all those places | BHR-G: `soil` → `bhrg_soil` |

A location becomes three columns: `_x`, `_y` and `_epsg`, the CRS its file gives, such as
`EPSG:28992`. The relational schema names the three a point (`points`), but the tables have no column with a
geometry, except in a GeoPackage. Every other tool makes its own kind of point from these columns, see [Points](bro-xml/fill-a-database.md#points).

An object that can be absent gets its own table so that a missing row means a missing
object. Objects with one or two values stay columns, because a table for each of them
would add a join for very little.

## Keys

**The primary key** of every table starts with `object_hash`: a hash of the object that the row
comes from (see [The object hash](#the-object-hash)). The same data always gets the same hash, so
loading it twice changes nothing. It is always 64 characters. An ID in the data, such as a BRO-ID, is an ordinary column. It
may be missing, and objects with different data may have the same one.

The object hash is for a database that keeps its data, and the SQL is made for it. When the tables
are only used once, to make something else from them, a parser can give them another key, with a name and a
type of its own: a number for each object, for example, or its BRO-ID. That key is smaller, and it costs no hash. It
takes the place of `object_hash` in every table and in `source_file`, and its name may not be that of
another column. The tables then don't fit the SQL, and two objects can have the same key: the parser
says which one it keeps.

A row that comes from a list also has its position in that list. Positions are integers, start
at 1 and are named after their table, without the BRO registration type in front. A row of `cpt_dissipation_test` has
the key `object_hash`, `dissipation_test_index`.

When a list sits inside another list, the key has a position for each of them. A BHR-GT, for
example, can have up to three borehole logs, each with its own layers. "Layer 3" is then not
enough: you also need to know of which log. These are two rows of `bhrgt_layer`, from the file
`BHR000000339288.xml`:

| `object_hash` | `descriptive_borehole_log_index` | `layer_index` | |
|---|---|---|---|
| d515… | 1 | 3 | Log 1, layer 3 |
| d515… | 2 | 3 | Log 2, layer 3 |

**A foreign key** points to the parent: the table the object sits in. For `cpt_dissipation_test`
that is `cpt`, and for `bhrgt_layer` it is `bhrgt_descriptive_borehole_log`. The main table has no parent.

## The relational schema file

Each BRO registration type has one relational schema, such as `cpt-relational-schema.json`. It is JSON in a format of
our own, which `bro-xml/schemagen/relational-schema.schema.json` defines. This is `cpt_dissipation_test`, with some
columns left out:

```json
{
  "name": "cpt_dissipation_test",
  "objectPath": "/conePenetrometerSurvey/dissipationTest",
  "columns": [
    {"name": "object_hash", "type": "string", "nullable": false, "minLength": 64, "maxLength": 64},
    {"name": "dissipation_test_index", "type": "int32", "nullable": false},
    {"name": "penetration_length", "type": "float64", "nullable": false, "unit": "m", "objectPath": "/penetrationLength"}
  ],
  "primaryKey": ["object_hash", "dissipation_test_index"],
  "foreignKeys": [
    {"columns": ["object_hash"], "references": {"table": "cpt", "columns": ["object_hash"]}}
  ]
}
```

- **`objectPath`** says where something is in the object. That of a table starts at the object of its parent, and
  that of a column at the object of the table. So `penetration_length` is at
  `/conePenetrometerSurvey/dissipationTest/penetrationLength` in the CPT object. A column without one is only
  part of a key.
- **`type`** is an Arrow type, such as `string`, `bool`, `int32`, `float64`, `date32` or `list<string>`.
- **`nullable`** is only there when it is `false`: then every row has a value.
- **`choice`** lists columns of which at most one has a value, such as a date and the reason why it is missing. With
  `"nullable": false`, exactly one has a value.
- **`points`** lists the columns that together are a location. It has a `crs` when every row has the same one, such as
  `EPSG:4258` for `standardized_location`.
- **`omitted`**, next to the tables, lists what is in the object but in no table, with the reason. When a file does
  have a value there, `warnings` in [`source_file`](#the-source-files) says so.
- **A table in several places** has an `objectPath` in each foreign key, instead of one of its own. See the next section.

A key that would be empty is left out.

schemagen also makes the SQL that creates the tables, and the
[views](bro-xml/bro-relational-schema.md#the-views-that-put-bro-registration-types-together) that put BRO registration
types together. DuckDB and Postgres take the same SQL. A GeoPackage, which is a SQLite database, has its own. A database
checks the primary and foreign keys, and `nullable`. It does not check the rest, such as a `choice`.

## An object in several places

Two objects are the same when they have the same name and the same object properties. If such an object
is always there in every place (`1..1`), it becomes columns, as usual. Otherwise all places
share one table, which has:

- its own number as primary key, such as `object_hash`, `soil_index`;
- a foreign key for each possible parent. Only the ones that apply are filled in.

This does not occur in a CPT. In a BHR-G, a soil can sit in a layer, a layer component or a
thin stratum. A soil in a thin stratum also points to the layer around it.

## Names

Names are in snake_case, and every other character becomes `_`: BHR-G's `fraction0to0.2um`
is `fraction0to0_2um`. A name is at most 63 characters, the least of the common databases
(Postgres). A longer name gets another one in the decisions.

The main table has the name of the BRO registration type, such as `cpt`. Every other table has the BRO registration type
in front, such as `cpt_dissipation_test`, because BRO registration types can have an object with the same name: BHR-G
and BHR-GT both have a `layer`. So the tables of all BRO registration types fit in one database, without a database
schema for each BRO registration type.

A name is never a word that Postgres, DuckDB, MySQL, SQL Server or Oracle reserve, so every database
takes it without quotes. SQLite takes all of them. The lists are in `bro-xml/schemagen/src/bro_xml_schemagen/relational_schemas/reserved.py`.
A reserved name gets something in front, like a taken one: `offset` becomes `delivered_vertical_position_offset`.

A path names an object property: the names from the object down, joined by `/`, such as
`trajectory/finalDepth`. Not by `.`, because an XML name can hold a `.` but never a `/`. An `objectPath` in the
relational schema starts with a `/`, like a JSON Pointer.

| | In the object | In the tables |
|---|---|---|
| A table is named after its object or list | `dissipationTest` | `cpt_dissipation_test` |
| Is that name taken? Then its parent goes in front | GMW: `eventData/survey` | `gmw_event_data_survey` |
| A column is named after its object property | `trajectory/finalDepth` | `final_depth` |
| Is that name taken? Then its object goes in front | GLD: `monitoringPoint/broId` | `monitoring_point_bro_id` |
| Can a column point to two parents with the same key? Then the parent goes in front | BHR-G: `soil_index` of a `shellFraction` | `shell_fraction_soil_index` |
| An optional object with two values always goes in front | BHR-GT: `boringOperator/chamberOfCommerceNumber` | `boring_operator_chamber_of_commerce_number` |

Because a taken name gets something in front, a new object property in the source format can rename an
existing table or column.

## Building the tables

The rules above say which tables there are, and only need the object schema. The rules below are for filling
them, so every program that builds tables follows them.

### The object hash

To make the `object_hash` of an object:

1. Leave out every object property that is `null` or an empty list, at every level.
2. Write the rest as JSON according to [RFC 8785](https://www.rfc-editor.org/rfc/rfc8785). That
   standard fixes the order of the object properties and how numbers are written, so every programming language
   gives the same text.
3. Take the SHA-256 hash of that text in UTF-8, as 64 hexadecimal digits in lower case.

Empty object properties are left out so that a new object property in the object schema only changes the hash of objects
that have a value for it. Those objects do get a new hash, and so does every object with an object property
that is renamed or read in another way.

Files that differ only in something the parser doesn't return, such as their line breaks, have the
same `object_hash`.

### The source files

The parser also gives every file itself, in one table for all formats and BRO registration types: `source_file`. Values
the parser could not read are still in there, and so are the files it refuses, such as one without a
[required value](bro-xml/bro-keywords.md#required-values). And when the parser improves, every file can be parsed again.

| Column | What it is |
|---|---|
| `file_hash` | The SHA-256 hash of the file. The primary key |
| `file_name` | The name of the file |
| `content` | The file itself, byte for byte |
| `bro_registration_type` | The BRO registration type of the file, such as `cpt`. Empty when the parser could not find one |
| `object_hash` | The object the parser made from the file. Empty when it could not make one |
| `warnings` | What the parser could not read in the file, or why it could not read the file at all. Also which values are in no table |
| `loaded_at` | When the row was added. The database fills it in |

- **To find the file of a row**, join on `object_hash`. That can give several files, because files with
  the same data have the same one. So there is no foreign key.
- **Leave this table out** when you give someone the database without the original files.
- **Leave `content` out** when the tables are only used once, to make something else from them. A
  parser can then skip keeping the files, which saves their size in memory. The SQL needs the column,
  so such tables don't go into the database, like those with [another key](#keys).

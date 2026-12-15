# Relational schema

A relational schema says which tables the data of a ground investigation data format
becomes, with their columns and keys.

For a format with nested objects, such as BRO-XML, it follows from the object schema by
the rules below, never from the data. So every object of a type gives the same tables,
whether or not its optional parts are filled in. A format whose files already hold
tables, such as AGS, brings its own tables and keys, so these rules don't apply to it.

The examples are from BRO's CPTs. Not every rule occurs in a CPT, so some examples name
another BRO type. What is special about BRO is in
[BRO relational schema](bro-xml/bro-relational-schema.md).

## Which objects get a table

What an object becomes depends on how often it can occur. `0..1` means at most once, and
`*` means there is no maximum.

| How often it occurs | What it becomes | Example |
|---|---|---|
| `1..1`: always there | Columns in the table it sits in | `trajectory` → two columns in `cpt` |
| `0..1`: can be absent | Its own table | `additionalInvestigation` → `additional_investigation` |
| `0..1`, with one value inside | One column in the table it sits in | GMW: `sedimentSump` → `sediment_sump_length` in `monitoring_tube` |
| `0..1`, with two values inside | Two columns in the table it sits in | BHR-GT: `boringOperator` → two columns in `bhrgt` |
| `0..*`, `2..*`, `1..3`: a list of objects | Its own table, with one row per item | `dissipationTest` → `dissipation_test` |
| A list of single values | One list column in the table it sits in | BHR-GT: `boringProcedure` → `boring_procedure VARCHAR[]` in `bhrgt` |
| The same object in several places | One table, shared by all those places | BHR-G: `soil` → `soil` |

An object that can be absent gets its own table so that a missing row means a missing
object. Objects with one or two values stay columns, because a table for each of them
would add a join for very little.

## Keys

**The primary key** is the ID of the whole object. A row that comes from a list also has its
position in that list. Positions start at 1 and are named after their table. A row of
`cpt_result`, one measurement of a CPT, has the key `bro_id`, `cpt_result_index`.

When a list sits inside another list, the key has a position for each of them. A BHR-GT, for
example, can have up to three borehole logs, each with its own layers. "Layer 3" is then not
enough: you also need to know of which log. These are two rows of `layer`:

| `bro_id` | `descriptive_borehole_log_index` | `layer_index` | |
|---|---|---|---|
| BHR000000339288 | 1 | 3 | Log 1, layer 3 |
| BHR000000339288 | 2 | 3 | Log 2, layer 3 |

The same file always gives the same keys.

**A foreign key** points to the parent: the table the object sits in. For `cpt_result` that
is `cpt`, and for `layer` it is `descriptive_borehole_log`.

## An object in several places

Two objects are the same when they have the same name and the same fields. If such an object
is always there in every place (`1..1`), it becomes columns, as usual. Otherwise all places
share one table, which has:

- its own number as primary key, such as `bro_id`, `soil_index`;
- a foreign key for each possible parent. Only the ones that apply are filled in.

This does not occur in a CPT. In a BHR-G, `soil` can sit in a `layer`, a `layer_component` or a
`thin_stratum`. A soil in a thin stratum also points to the layer around it.

## Names

Names are in snake_case.

| | In the object | In the tables |
|---|---|---|
| A table is named after its object or list | `dissipationTest` | `dissipation_test` |
| Is that name taken? Then its parent goes in front | GMW: `eventData.survey` | `event_data_survey` |
| A column is named after its field | `trajectory.finalDepth` | `final_depth` |
| Is that name taken? Then its object goes in front | GLD: `monitoringPoint.broId` | `monitoring_point_bro_id` |
| Can a column point to two parents with the same key? Then the parent goes in front | BHR-G: `soil_index` of a `shellFraction` | `shell_fraction_soil_index` |
| An optional object with two values always goes in front | BHR-GT: `boringOperator.chamberOfCommerceNumber` | `boring_operator_chamber_of_commerce_number` |

Because a taken name gets something in front, a new field in the source format can rename an
existing table or column.

# BRO relational schema

The tables of every BRO registration type follow the general rules in [Relational schema](../relational-schema.md).
This document covers what is special about BRO: the views that put BRO registration types together, how BRO's values
become columns, and the exceptions.

## The tables of a BRO registration type

Each BRO registration type has a main table with its short name, such as `cpt` or `bhrgt`. Its other tables have that
name in front. These are the tables of a CPT, with how often each one can occur inside its parent:

```
cpt
├── cpt_additional_investigation        0..1
│   └── cpt_removed_layer               0..*
├── cpt_zero_load_measurement           0..1
├── cpt_parameters                      1..1    an exception, see below
├── cpt_result                          0..*
└── cpt_dissipation_test                0..*
    └── cpt_dissipation_test_result     0..*
```

### `object_hash` and `bro_id`

Every table has `object_hash` as the first column of its key. The `bro_id` is only in the main
table. It is not a key, because the data of a BRO entry can change,
and each version of it is an object of its own.

- **Downloading an entry again gives the same `object_hash`**, unless its data changed. The time of
  the download (`dispatchTime`) is in the file, but not in the object. So each download does become a
  row of its own in [`source_file`](../relational-schema.md#the-source-files).
- **To count BRO entries**, first pick one `object_hash` for each `bro_id`. The newest data is in the
  one with the latest times of its registration history, such as `latest_correction_time`. A GMW can also be there twice with the same
  times: with its current values and with its history. The column `registration_object` in `gmw`
  [says which one it is](bro-data-quirks.md#a-gmw-or-gmn-comes-as-it-is-now-or-as-it-was-first-delivered).
- **With [another key](../relational-schema.md#keys)**, such as `bro_id`, two files can give objects with the same
  key. `to_arrow` keeps the newest: the one with the latest of `latestCorrectionTime`, `latestAdditionTime`
  and `registrationCompletionTime`, the times of the registration history at which the data can change. A
  CPT is registered all at once, so for a CPT only a correction makes it newer. When neither is newer, such
  as a GMW with its current values and with its history, it keeps the first. The other file is only in
  `source_file`, with the reason in `warnings`.
- **A GMN, GLD, GAR or FRD names its monitoring wells by BRO-ID**, so it joins on `bro_id`. There is no
  foreign key, because that `bro_id` can occur more than once.

## The views that put BRO registration types together

Every BRO registration type has a registration history, and four of them have a location. Those are columns in the main
table of each BRO registration type, such as `cpt`. Two views put them together, so that "what is near this spot?" is
one query for all BRO registration types: `bro_location` and `bro_registration_history`.

A view is a saved query that you use like a table. It holds no data of its own. It has a row for each object, with its
`object_hash`, `bro_id` and `bro_registration_type`, such as `cpt`. A view is only in a database, not in the Arrow
tables or in a relational schema. You choose whether to create the views, and for which BRO registration types, see
[Fill a database](fill-a-database.md#the-views).

We only decided which object properties go into them, and which of them mean the same in different BRO registration
types. The rest follows from the relational schemas. The decisions are in
`bro-xml/schemagen/input/bro-table-decisions.json`.

### `bro_location`

Where every CPT, BHR-GT, BHR-G and GMW is, and at what level:

| Column | What it is |
|---|---|
| `standardized_location_x`, `…_y`, `…_epsg` | The point in ETRS89 (EPSG:4258), calculated by the BRO. The same CRS for every object, so use it for a map |
| `delivered_location_x`, `…_y`, `…_epsg` | The point as delivered, mostly in RD, with its CRS. Use it for distances in meters |
| `ground_level_position` | The height where the ground starts, on land or under water, in m above the vertical datum |
| `vertical_datum` | What that height is relative to: `NAP`, `MSL` or `LAT` |

- **Everything else about the location is in the main table**, such as how and when it was measured. Join it on
  `object_hash`.
- **`ground_level_position` comes from different object properties.** For a CPT or borehole it is
  `delivered_vertical_position_offset` in the main table, and for a GMW `ground_level_position`. The `offset` of a GMW is
  [always 0](https://docs.geostandaarden.nl/bro/gmw/), because it is the height of `NAP` itself.
- **Under water it is the bottom of the water.** For a CPT or borehole, `local_vertical_reference_point` in the main table says
  which it is: `maaiveld` (on land) or `waterbodem` (under water).
- **The ground level of a GMW can be empty**, only in an entry of the quality regime IMBRO/A.
- **Every object in the view has a point.** The BRO requires both locations, so the parser
  [refuses a file](bro-keywords.md#required-values) without one.
- **A GMN, GLD, GAR or FRD is not in this view.** It names its monitoring wells, so its location is that of those
  GMWs.

### `bro_registration_history`

When an entry was registered, and whether it was corrected or removed since. Every BRO registration type has this, with
the same 12 object properties.

## How BRO's values become columns

| Value | What it becomes | Example |
|---|---|---|
| A point | Three columns named after its object. A delivered point keeps its CRS | `deliveredLocation/location` → `delivered_location_x`, `delivered_location_y`, `delivered_location_epsg` |
| A date that is always a whole date | A date | `measurementDate` in FRD → `measurement_date` |
| A date that can also be only a year, or a year and a month | Two columns with text: the date, and the reason why it is unknown | `researchReportDate` → `research_report_date`, `research_report_date_void_reason` |
| A date with a time | A timestamp in UTC. The offset from UTC that BRO gives is only in the file | `objectRegistrationTime` → `object_registration_time` |
| A GML time | Text, because GML allows any text there. Named after its object, because the object property is always `timePosition`. The time of each measurement in GLD is a timestamp, because BRO's catalogue says it is always a date with a time | `resultTime.timePosition` → `result_time` |
| A code with one possible code list | One column | `cptMethod` → `cpt_method` |
| A code with several possible code lists | Two columns | `parameter.value` in GLD → `value`, `value_code_space` |
| A list of codes | One column with a list | `boringProcedure` in BHR-GT → `boring_procedure` |
| A number in a fixed unit | One column. The unit is in the object schema | `finalDepth` → `final_depth` |
| A number that comes with its unit | Two columns | `value` of a `point` in GLD → `value`, `value_uom` |

## The exceptions

- **`parameters` in CPT gets its own table**, `cpt_parameters`, although it is always there. It only says which of the 25
  parameters were measured.
- **Four lists in CPT get no table:** `sampledFeature`, `relatedObservation`, `relatedSamplingFeature`
  and `parameter`, all in `conePenetrometerSurvey`. They come from the general standard for observations
  (O&M), and are empty in every test document.

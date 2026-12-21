# BRO relational schema

The tables of every BRO type follow the general rules in [Relational schema](../relational-schema.md).
This document covers what is special about BRO: the tables that all types share, how BRO's values
become columns, and the exceptions.

## The tables of a BRO type

Each BRO type has a main table with its short name, such as `cpt` or `bhrgt`. Its other tables have that name in
front. These are the tables of a CPT, with how often each one can occur inside its parent:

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

Every table has `object_hash` as the first column of its key. The `bro_id` is only in the main table
and in the tables that all types share. It is not a key, because the data of a BRO entry can change,
and each version of it is an object of its own.

- **Downloading an entry again gives the same `object_hash`**, unless its data changed. The time of
  the download (`dispatchTime`) is in the file, but not in the object. So each download does become a
  row of its own in [`source_file`](../relational-schema.md#the-source-files).
- **To count BRO entries**, first pick one `object_hash` for each `bro_id`. The newest data is in the
  one with the latest times in `bro_registration_history`. A GMW can also be there twice with the same
  times: with its current values and with its history. The column `registration_object` in `gmw`
  [says which one it is](bro-data-quirks.md#a-gmw-or-gmn-comes-as-it-is-now-or-as-it-was-first-delivered).
- **A GMN, GLD, GAR or FRD names its monitoring wells by BRO-ID**, so it joins on `bro_id`. There is no
  foreign key, because that `bro_id` can occur more than once.

## The tables that all types share

### `bro_location`

Every BRO type that has a location describes it with nearly the same fields. They go into one
table with one row per object, so "what is near this spot?" is one query for all types.

| Column | What it is |
|---|---|
| `object_hash` | The object. The primary key |
| `bro_id` | The BRO entry |
| `bro_type` | `cpt`, `bhrgt`, `bhrg` or `gmw` |
| `standardized_location` | The point in ETRS89 (EPSG:4258), calculated by the BRO. The same CRS for every entry, so use it for a map |
| `coordinate_transformation` | How the BRO calculated that point |
| `delivered_location` | The point as delivered, mostly in RD. Use it for distances in meters |
| `delivered_location_epsg` | The CRS of the delivered point |
| `horizontal_positioning_date`, `…_void_reason` | When the point was measured, or why that date is missing |
| `horizontal_positioning_method` | How the point was measured |
| `local_vertical_reference_point` | Where depth 0 is: `maaiveld` (on land) or `waterbodem` (under water). `NAP` for a GMW |
| `ground_level_position` | The height where the ground starts, on land or under water, in m above the vertical datum |
| `vertical_datum` | What that height is relative to: `NAP`, `MSL` or `LAT` |
| `ground_level_positioning_date`, `…_void_reason` | When the height was measured, or why that date is missing |
| `ground_level_positioning_method` | How the height was measured |
| `water_depth` | The depth of the water in m, only under water |

- **The ground level** is `offset` in the XML of a CPT or borehole, and `groundLevelPosition` in
  that of a GMW. A GMW also has an `offset`, which is always 0. It gets no column, and building
  the tables stops if it is ever something else.
- **A GMN, GLD, GAR or FRD has no row.** It names its monitoring wells, so its location is that of those
  GMWs.
- **A GMW may come without a location.** For a CPT or borehole the BRO requires one, and the table
  does too.
- **The operators** who measured the position stay in the tables of their own type, because CPT and
  the boreholes describe them differently.
- **There is no foreign key** between the tables of a type and `bro_location`, because a GMW may have no row there.
  They join on `object_hash`.

### `bro_registration_history`

When an entry was registered, and whether it was corrected or removed since. Every type has this,
with the same 12 fields, so it is one table with `object_hash` as its key, and with the `bro_id`. The types
without a location do have a row here.

## How BRO's values become columns

| Value | What it becomes | Example |
|---|---|---|
| A point | Three columns named after its object. A delivered point keeps its CRS | `deliveredLocation/location` → `delivered_location_x`, `delivered_location_y`, `delivered_location_epsg` |
| A date | Text, because it can be only a year | `2019` |
| A date that can be missing for a reason | Two columns | `researchReportDate` → `research_report_date`, `research_report_date_void_reason` |
| A time | Text, named after its object, because the field is always `timePosition` | `resultTime.timePosition` → `result_time` |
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

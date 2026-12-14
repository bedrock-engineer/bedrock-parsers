# PDOK's CPT GeoPackage

The tables and columns of the full CPT set PDOK publishes as a GeoPackage
(`brocptvolledigeset_v2_0.gpkg`), as a reference for how BRO itself flattens a
CPT. Read from the file, not from documentation.

| Property | Value |
|---|---|
| Title | BRO GeoPackage for CPT objects |
| Version | 2.0.1 |
| Creator | BRO-LV |
| Created | 2025-11-27 |
| Size | 26 GB |

## Tables

Every table has a surrogate key `<table>_pk` (`INTEGER PRIMARY KEY AUTOINCREMENT`)
and, except the root, a foreign key `<parent>_fk` to its parent. Only the root is a
feature table; the others are attribute tables.

```
geotechnical_cpt_survey                       237,297 rows
├── delivered_location
│   └── bro_location
│       └── bro_point
├── delivered_vertical_position
├── cone_penetrometer_survey
│   ├── trajectory
│   ├── processing
│   ├── cone_penetrometer
│   │   └── zero_load_measurement
│   ├── parameters
│   ├── cone_penetration_test
│   │   └── cone_penetration_test_result      325,767,913 rows
│   └── dissipation_test
│       └── dissipation_test_result             9,851,156 rows
├── additional_investigation
│   └── removed_layer                              41,280 rows
└── registration_history
```

### geotechnical_cpt_survey

| Column | Type |
|---|---|
| `bro_id` | TEXT(16) |
| `quality_regime` | TEXT(20) |
| `delivery_accountable_party` | TEXT(8) |
| `delivery_context` | TEXT(120) |
| `survey_purpose` | TEXT(120) |
| `research_report_date` | TEXT(10) |
| `cpt_standard` | TEXT(120) |
| `additional_investigation_performed` | TEXT(8) |
| `applied_transformation` | TEXT(120) |
| `standardized_location` | POINT, EPSG:4258 |

### delivered_location → geotechnical_cpt_survey

| Column | Type |
|---|---|
| `horizontal_positioning_date` | TEXT(10) |
| `horizontal_positioning_method` | TEXT(120) |

### bro_location → delivered_location

| Column | Type |
|---|---|
| `crs` | TEXT(6) |

### bro_point → bro_location

| Column | Type |
|---|---|
| `x_or_lon` | TEXT(15) |
| `y_or_lat` | TEXT(15) |

### delivered_vertical_position → geotechnical_cpt_survey

| Column | Type |
|---|---|
| `local_vertical_reference_point` | TEXT(120) |
| `offset` | DOUBLE |
| `water_depth` | DOUBLE |
| `vertical_datum` | TEXT(120) |
| `vertical_positioning_date` | TEXT(19) |
| `vertical_positioning_method` | TEXT(120) |

### cone_penetrometer_survey → geotechnical_cpt_survey

| Column | Type |
|---|---|
| `dissipation_test_performed` | TEXT(3) |
| `final_processing_date` | TEXT(10) |
| `cpt_method` | TEXT(120) |
| `quality_class` | TEXT(120) |
| `stop_criterion` | TEXT(120) |
| `sensor_azimuth` | INTEGER |

### trajectory → cone_penetrometer_survey

| Column | Type |
|---|---|
| `predrilled_depth` | DOUBLE |
| `final_depth` | DOUBLE |

### processing → cone_penetrometer_survey

| Column | Type |
|---|---|
| `interruption_processing_performed` | TEXT(19) |
| `expert_correction_performed` | TEXT(19) |
| `signal_processing_performed` | TEXT(19) |

### cone_penetrometer → cone_penetrometer_survey

| Column | Type |
|---|---|
| `description` | TEXT(200) |
| `cone_penetrometer_type` | TEXT(200) |
| `cone_surface_area` | INTEGER |
| `cone_diameter` | INTEGER |
| `cone_surface_quotient` | DOUBLE |
| `cone_to_friction_sleeve_distance` | INTEGER |
| `friction_sleeve_surface_area` | INTEGER |
| `friction_sleeve_surface_quotient` | DOUBLE |

### zero_load_measurement → cone_penetrometer

| Column | Type |
|---|---|
| `cone_resistance_before`, `cone_resistance_after` | DOUBLE |
| `electrical_conductivity_before`, `electrical_conductivity_after` | DOUBLE |
| `inclination_ewbefore`, `inclination_ewafter` | INTEGER |
| `inclination_nsbefore`, `inclination_nsafter` | INTEGER |
| `inclination_resultant_before`, `inclination_resultant_after` | INTEGER |
| `local_friction_before`, `local_friction_after` | DOUBLE |
| `pore_pressure_u1before`, `pore_pressure_u1after` | DOUBLE |
| `pore_pressure_u2before`, `pore_pressure_u2after` | DOUBLE |
| `pore_pressure_u3before`, `pore_pressure_u3after` | DOUBLE |

### parameters → cone_penetrometer_survey

One column per result column, each TEXT(3), `ja` or `nee`: whether the test
measured it. The columns are those of `cone_penetration_test_result`.

### cone_penetration_test → cone_penetrometer_survey

| Column | Type |
|---|---|
| `start_time` | TEXT(25) |

### cone_penetration_test_result → cone_penetration_test

One row per CSV row of the cptResult block, in document order.

| Column | Type |
|---|---|
| `penetration_length` | DOUBLE |
| `depth` | DOUBLE |
| `elapsed_time` | DOUBLE |
| `cone_resistance` | DOUBLE |
| `corrected_cone_resistance` | DOUBLE |
| `net_cone_resistance` | DOUBLE |
| `magnetic_field_strength_x` | INTEGER |
| `magnetic_field_strength_y` | INTEGER |
| `magnetic_field_strength_z` | INTEGER |
| `magnetic_field_strength_total` | INTEGER |
| `electrical_conductivity` | DOUBLE |
| `inclination_ew` | INTEGER |
| `inclination_ns` | INTEGER |
| `inclination_x` | INTEGER |
| `inclination_y` | INTEGER |
| `inclination_resultant` | INTEGER |
| `magnetic_inclination` | INTEGER |
| `magnetic_declination` | INTEGER |
| `local_friction` | DOUBLE |
| `pore_ratio` | DOUBLE |
| `temperature` | DOUBLE |
| `pore_pressure_u1` | DOUBLE |
| `pore_pressure_u2` | DOUBLE |
| `pore_pressure_u3` | DOUBLE |
| `friction_ratio` | DOUBLE |

### dissipation_test → cone_penetrometer_survey

| Column | Type |
|---|---|
| `penetration_length` | DOUBLE |
| `start_time` | TEXT(25) |

### dissipation_test_result → dissipation_test

| Column | Type |
|---|---|
| `elapsed_time` | DOUBLE |
| `cone_resistance` | DOUBLE |
| `pore_pressure_u1` | DOUBLE |
| `pore_pressure_u2` | DOUBLE |
| `pore_pressure_u3` | DOUBLE |

### additional_investigation → geotechnical_cpt_survey

| Column | Type |
|---|---|
| `investigation_date` | TEXT(10) |
| `conditions` | TEXT(200) |
| `surface_description` | TEXT(200) |
| `groundwater_level` | DOUBLE |

### removed_layer → additional_investigation

| Column | Type |
|---|---|
| `sequence_number` | INTEGER |
| `upper_boundary` | DOUBLE |
| `lower_boundary` | DOUBLE |
| `description` | TEXT(200) |

### registration_history → geotechnical_cpt_survey

| Column | Type |
|---|---|
| `object_registration_time` | TEXT(25) |
| `registration_status` | TEXT(120) |
| `latest_addition_time` | TEXT(25) |
| `registration_completion_time` | TEXT(25) |
| `corrected` | TEXT(8) |
| `latest_correction_time` | TEXT(25) |
| `under_review` | TEXT(8) |
| `under_review_time` | TEXT(25) |
| `deregistered` | TEXT(8) |
| `deregistration_time` | TEXT(25) |
| `reregistered` | TEXT(8) |
| `reregistration_time` | TEXT(25) |

## What it shows

- **One table per object**, named by its XML element in snake_case. A repeating
  element (a CSV block's rows, removed layers) is a child table.
- **Keys:** surrogate `_pk` and `_fk` only. `bro_id` is on the root alone, so a
  child row reaches its CPT through its parents.
- **No indexes** on the foreign keys: only GeoPackage's own and the spatial index
  on `standardized_location`. Joining the 325M result rows to their CPT is a full
  scan.
- **Types:** codes, booleans (`ja`/`nee`), dates and times are text. Only
  measurements are numbers.
- **Location:** only `standardized_location` (ETRS89) is a geometry. The delivered
  location is text in `bro_point`, with its `crs` in `bro_location`.
- **Result rows** are in document order, which is not always penetration order:
  CPT 1 starts at 2.84 m, then 0.02, 0.04, …. The no-value marker −999999 is NULL.
- **Root name** from BRO's catalogue (`geotechnical_cpt_survey`), not the
  element's (`CPT_O`).
- **Every object is a table, even one-to-one ones.** PDOK merges nothing into
  its parent: `trajectory` (2 columns), `processing` (3) and
  `cone_penetration_test` (1) each have one row per CPT, and the delivered
  location is three tables.
- **Hand renames:** `applied_transformation` for `coordinateTransformation`;
  `processing` for the survey's `procedure`; `cone_penetration_test.start_time`
  for its `phenomenonTime`.
- **Dropped:** `resultTime`, the party and operator fields
  (`deliveryResponsibleParty`, `researchOperator`, the positioning operators), and
  the O&M fields CPT does not use.
- **snake_case** does not split before a digit or inside an acronym:
  `pore_pressure_u1before`, `inclination_ewbefore`. Splitting every capital gives
  `pore_pressure_u1_before`.
- **22 views.** Their names and definitions were not recorded; in the BHR-GT
  GeoPackage they are Dutch (`booronderzoek_vw`, `laag_vw`, …).

## Compared with our CPT schema

By column name, using our snake_case of the schema's leaf names and CSV columns:

- **PDOK has, we don't:**
  - `applied_transformation` and `start_time` (hand renames);
  - `crs`, `x_or_lon`, `y_or_lat` and `standardized_location` (its location
    model);
  - the `pore_pressure_u*before/after` names (its snake_case).
- **We have, PDOK doesn't:**
  - `result_time`;
  - the party and operator fields;
  - the sampling-feature fields CPT inherits;
  - the GML time structure (`time_position`, `begin_position`, `end_position`);
  - our location model (`location`).

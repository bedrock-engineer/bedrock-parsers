# PDOK's BHR-GT GeoPackage

The tables of the full BHR-GT set PDOK publishes as a GeoPackage
(`brobhrgtvolledigeset.gpkg`), as a reference for how BRO itself flattens a BHR-GT.
Read from the file, not from documentation.

**Partial:** all 76 data tables by name, but the columns of only 11. The rest can be
dumped from the file with `sqlite3 -readonly "file:<gpkg>?immutable=1" .schema`.
See [pdok-cpt-gpkg.md](pdok-cpt-gpkg.md) for the CPT GeoPackage, which follows the
same rules.

| Property | Value |
|---|---|
| Title | BRO GeoPackage for BHR_GT objects |
| Version | 2.0.1 |
| Creator | BRO-LV |
| Created | 2026-01-30 |
| BHR-GTs | 39,056 |
| Spatial reference systems | 4258, 4326, 28992; only 4258 is used |

## Tables

Each table has a surrogate key `<table>_pk` and, except the root, a foreign key
`<parent>_fk`. Only the root, `borehole_research`, is a feature table. In the
order of `gpkg_contents`:

- `borehole_research`
- `report_history`
- `intermediate_event`
- `delivered_location`
- `bro_location`
- `bro_point`
- `delivered_vertical_position`
- `boring`
- `excavated_layer`
- `bored_interval`
- `boring_velocity`
- `sampled_interval`
- `sampler`
- `core_recovery`
- `contaminated_interval`
- `completed_interval`
- `site_characteristic`
- `fluid_mud_layer`
- `borehole_sample_description`
- `descriptive_borehole_log`
- `layer`
- `soil`
- `grainshape`
- `rock`
- `weathering_degree`
- `not_described_interval`
- `post_sedimentary_discontinuity`
- `borehole_sample_analysis`
- `investigated_interval`
- `investigated_material`
- `settlement_characteristics_determination`
- `saturation_stage_at_compression`
- `determination_step`
- `height_change_during_settlement`
- `height_at_specific_state`
- `stress_change_during_settlement`
- `stress_at_specific_settlement`
- `maximum_undrained_shear_strength_determination`
- `shear_stress_change_during_loading_determination`
- `membrane_correction`
- `drainage_strip_correction`
- `made_specimen_for_loading`
- `saturation_stage_at_loading`
- `consolidation_stage_at_loading`
- `volume_change_during_consolidation`
- `volume_at_specific_consolidation`
- `load_stage`
- `shear_stress_change_during_loading`
- `shear_stress_at_specific_load`
- `shear_stress_change_during_horizontal_deformation_determination`
- `made_specimen_for_horizontal_deformation`
- `consolidation_stage_at_horizontal_deformation`
- `consolidation_step`
- `height_change_during_consolidation`
- `height_after_specific_consolidation_time`
- `shear_stage`
- `shear_stress_change_during_horizontal_deformation`
- `shear_stress_at_specific_deformation`
- `consistency_limits_determination`
- `plasticity_at_specific_water_content`
- `particle_size_distribution_determination`
- `basic_particle_size_distribution`
- `standard_distribution_fraction_smaller63um`
- `detailed_distribution_fraction_smaller63um`
- `standard_distribution_fraction_larger63um`
- `detailed_distribution_fraction_larger63um`
- `saturated_permeability_determination`
- `saturated_permeability_at_specific_load`
- `saturated_permeability_at_specific_density`
- `water_content_determination`
- `determination_result`
- `organic_matter_content_determination`
- `carbonate_content_determination`
- `volumetric_mass_density_determination`
- `volumetric_mass_density_solids_determination`
- `registration_history`

## Columns of 11 tables

Without the `_pk` and `_fk` columns.

### borehole_research

| Column | Type |
|---|---|
| `bro_id` | TEXT(16) |
| `quality_regime` | TEXT(20) |
| `delivery_accountable_party` | TEXT(8) |
| `delivery_context` | TEXT(120) |
| `survey_purpose` | TEXT(120) |
| `discipline` | TEXT(120) |
| `survey_procedure` | TEXT(120) |
| `research_report_date` | TEXT(10) |
| `site_characteristic_determined` | TEXT(3) |
| `applied_transformation` | TEXT(120) |
| `standardized_location` | POINT, EPSG:4258 |

### boring → borehole_research

| Column | Type |
|---|---|
| `boring_start_date` | TEXT(10) |
| `boring_end_date` | TEXT(10) |
| `preparation` | TEXT(120) |
| `final_depth_preparation` | DOUBLE |
| `trajectory_excavated` | TEXT(3) |
| `final_depth_excavation` | DOUBLE |
| `rock_reached` | TEXT(3) |
| `final_depth_boring` | DOUBLE |
| `stop_criterion` | TEXT(120) |
| `temporary_casing_used` | TEXT(3) |
| `final_depth_temporary_casing` | DOUBLE |
| `flushing_medium_used` | TEXT(19) |
| `flushing_additive` | TEXT(120) |
| `groundwater_level` | DOUBLE |
| `sampling_procedure` | TEXT(120) |
| `final_depth_sampling` | DOUBLE |
| `subsurface_contaminated` | TEXT(19) |
| `borehole_completed` | TEXT(19) |
| `boring_procedure` | TEXT(1000) |

### delivered_location → borehole_research

| Column | Type |
|---|---|
| `horizontal_positioning_date` | TEXT(10) |
| `horizontal_positioning_method` | TEXT(120) |

### layer → descriptive_borehole_log

| Column | Type |
|---|---|
| `upper_boundary` | DOUBLE |
| `upper_boundary_determination` | TEXT(120) |
| `lower_boundary` | DOUBLE |
| `lower_boundary_determination` | TEXT(120) |
| `anthropogenic` | TEXT(19) |
| `activity_type` | TEXT(120) |
| `special_material` | TEXT(120) |
| `slant` | TEXT(3) |
| `internal_structure_intact` | TEXT(3) |
| `bedded` | TEXT(3) |
| `composite_layer` | TEXT(3) |
| `bedding` | TEXT(120) |

### height_at_specific_state → height_change_during_settlement

| Column | Type |
|---|---|
| `elapsed_time` | DOUBLE |
| `vertical_strain` | DOUBLE |

### particle_size_distribution_determination → investigated_interval

| Column | Type |
|---|---|
| `determination_procedure` | TEXT(120) |
| `determination_method` | TEXT(120) |
| `fraction_distribution` | TEXT(120) |
| `dispersion_method` | TEXT(120) |
| `equivalent_mass_determination_method` | TEXT(120) |
| `equivalent_mass` | DOUBLE |
| `used_optical_model` | TEXT(120) |
| `removed_material` | TEXT(1000) |
| `material_irregularity` | TEXT(1000) |
| `performance_irregularity` | TEXT(1000) |

### standard_distribution_fraction_larger63um → basic_particle_size_distribution

| Column | Type |
|---|---|
| `fraction63to90um` | DOUBLE |
| `fraction90to125um` | DOUBLE |
| `fraction125to180um` | DOUBLE |
| `fraction180to250um` | DOUBLE |
| `fraction250to355um` | DOUBLE |
| `fraction355to500um` | DOUBLE |
| `fraction500to710um` | DOUBLE |
| `fraction710to1000um` | DOUBLE |
| `fraction1000to1400um` | DOUBLE |
| `fraction1400umto2mm` | DOUBLE |
| `fraction2to4mm` | DOUBLE |
| `fraction4to8mm` | DOUBLE |
| `fraction8to16mm` | DOUBLE |
| `fraction16to31_5mm` | DOUBLE |
| `fraction31_5to63mm` | DOUBLE |
| `fraction_larger63mm` | DOUBLE |

### registration_history → borehole_research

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

### bro_location → delivered_location

| Column | Type |
|---|---|
| `crs` | TEXT(6) |

### bro_point → bro_location

| Column | Type |
|---|---|
| `x_or_lon` | TEXT(15) |
| `y_or_lat` | TEXT(15) |

### delivered_vertical_position → borehole_research

| Column | Type |
|---|---|
| `local_vertical_reference_point` | TEXT(120) |
| `offset` | DOUBLE |
| `water_depth` | DOUBLE |
| `vertical_datum` | TEXT(120) |
| `vertical_positioning_date` | TEXT(19) |
| `vertical_positioning_method` | TEXT(120) |

## Views

80 views. Each table has one with a Dutch name that renames its columns to Dutch
and keeps the `_pk` and `_fk` columns:

```sql
CREATE VIEW laag_vw AS SELECT layer_pk, descriptive_borehole_log_fk,
  upper_boundary AS bovengrens, upper_boundary_determination AS bepaling_bovengrens,
  lower_boundary AS ondergrens, … FROM layer
```

The other four views are GeoPackage's own (`st_spatial_ref_sys`, `spatial_ref_sys`,
`st_geometry_columns`, `geometry_columns`). One view name has a typo:
`plasiticiteit_bij_bepaald_watergehalte_vw`.

## What it shows

The same rules as the CPT GeoPackage: one table per object, named by its element;
codes, booleans and dates as text; the delivered location as text through
`delivered_location` → `bro_location` (`crs = 'RD'`) → `bro_point`; only
`standardized_location` as a geometry; `applied_transformation` for
`coordinateTransformation`. Also:

- **Names reach Postgres's limit.**
  - The longest table name, `shear_stress_change_during_horizontal_deformation_determination`,
    is exactly 63 characters.
  - Its `_pk` column and its children's `_fk` columns are 66 characters, so
    Postgres would truncate them.
- **snake_case** does not split before a digit: `standard_distribution_fraction_larger63um`,
  `fraction1000to1400um`.
- **`horizontal_positioning_date`** is null in 257 rows. Probably BRO's
  `onbekend`; not checked against the XML.

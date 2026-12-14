# Loading BRO XML into Postgres

How BRO/XML documents become Postgres/PostGIS tables that engineers use through
QGIS, spreadsheets and our own software, why the tables look the way they do, and
the evidence that they are right. CPT is done end to end; the last section says
where the rules hold for the other four types and where they do not.

```
bro-tables load cpt postgresql://… <file or directory>…   # load documents
bro-tables tasks cpt postgresql://…                        # run the tasks, with timings
bro-tables layout cpt                                      # regenerate layout + DDL
```

The code is `bro-xml/tables/` (`bro_xml_tables`).

## 1. What the tables are for

Engineers never write SQL. They reach the data through a tool, and the tables are
right when each of these tasks is simple for that tool. The SQL behind the CPT
tasks is in `tables/tasks/cpt.sql`; the tests run every task.

| # | Who | Task | Through | Status |
|---|---|---|---|---|
| 1 | Geotechnical engineer | See all CPTs of a project area on a map; click one for depth, date, quality | QGIS on the `cpt.cpt` view | CPT, `map` |
| 2 | Dike engineer | List CPTs within 100 m of a dike alignment, by chainage | QGIS / web app | CPT, `near-alignment` |
| 3 | Foundation engineer | Plot qc, fs, Rf and u2 against level for one CPT | web app, notebook | CPT, `profile` |
| 4 | Foundation engineer | Export a CPT as CSV for D-Foundations or a spreadsheet | CSV export | CPT, `csv-export` |
| 5 | Pile designer | Find CPTs in an area that reach the pile tip level and measured u2 | QGIS filter | CPT, `deep-enough` |
| 6 | Geotechnical advisor | Find the top of the first firm layer (qc > 10 MPa over 1 m) per CPT | notebook | CPT, `sand-layer` |
| 7 | Analyst | Compare sites by mean qc and Rf per metre of level | notebook, Excel | CPT, `averages` |
| 8 | Geotechnical engineer | Look up dissipation tests near a site: level, duration, final u2 | QGIS on `cpt.dissipation` | CPT, `dissipation` |
| 9 | Reviewer | Keep only CPTs fit for design: IMBRO, class 1–2, not under review, ≤ 2° inclination | QGIS / web app | CPT, `quality-screen` |
| 10 | Data manager | List CPTs whose dates BRO records as unknown | spreadsheet | CPT, `unknown-dates` |
| 11 | Geotechnical engineer | Read what was dug away before a CPT started | web app | CPT, `removed-layers` |
| 12 | Data manager | See what is loaded: files, XSD releases, deregistrations | psql / spreadsheet | CPT, `provenance` |
| 13 | Geotechnical engineer | Draw a cross-section of borehole layers along a dike stretch | QGIS / web app | BHR-GT, BHR-G: not yet |
| 14 | Geotechnical engineer | Find lab results (water content, shear strength) for a soil layer type in an area | spreadsheet | BHR-GT: not yet |
| 15 | Geologist | Map where a layer of peat occurs at a given level | QGIS | BHR-G: not yet |
| 16 | Hydrologist | Plot groundwater levels of all wells in a polder over 10 years | notebook | GLD + GMW: not yet |
| 17 | Hydrologist | Map wells with their filter levels and status | QGIS | GMW: not yet |
| 18 | Hydrologist | Export the approved time series of one well as CSV | CSV export | GLD: not yet |

## 2. The design

### Tables follow BRO's information model, not the XML

BRO defines each registration object in its catalogue (docs.geostandaarden.nl/bro):
entities, their attributes with cardinality, domain, unit and value range, and the
relations between them. That model is the conceptual model of the tables. The XSD is
how the model travels, with GML and O&M wrappers around it; the object schema says
where each attribute sits in the XML.

`bro_xml_tables.catalogue` reads the catalogue into `bro-xml/catalogue/<type>.json`
with lxml. BRO publishes the entity model only as these catalogue pages; I have not
found a machine-readable form of it (a UML export or the pages' source), and
reading one would replace this step. The code lists do come machine-readable, from
BRO's refcodes API (`bro_xml_schemagen.refcodes`, as the TS spike's `refcodes.ts`):
`bro-xml/schemagen/output/refcodes/<domain>.json`, the 253 lists the object schemas name, each in
the version of its schema's release, with whether IMBRO and IMBRO/A allow each code.

The catalogue makes two kinds of relation:

- an **association** to another entity, and
- a **data group** (*Gegevensgroep*): attributes an entity holds as part of itself.

The rules:

1. **An entity is a table.**
2. **A data group the model gives an entity once (1 or 0..1) is part of that entity:**
   its attributes are columns of the entity's table. A data group that repeats (a
   test's results, 1..*) is a table.
3. **Every table is keyed by `bro_id`**, plus `seq`, the row's position in document
   order, when it can repeat in one document. A table under a repeating table refers
   to its row by `<parent>_seq`. Every foreign key cascades up to `document`.
4. **A column is named after its object-schema field** in snake_case, split before a
   capital, never before a digit (`pore_pressure_u1_before`). A location in a data
   group is named after the group (`delivered_location`). The generator refuses a
   name Postgres reserves or cannot hold (over 63 characters); the choices rename
   it (`offset` → `vertical_offset`).
5. **Types follow the decode:**
   - text, codes, BRO's partial dates and the GML times are `text`, so `onbekend`
     and `2004` keep their meaning;
   - numbers are `double precision`;
   - locations are PostGIS points: the delivered one in its own CRS, the
     standardized one as `geometry(Point, 4258)`.
6. **The model's value ranges become checks**, its definitions and units column
   comments, and its cardinality nullability.

For CPT that gives 10 tables. PDOK's GeoPackage has 17, because it makes a table of
every data group; its tables are the catalogue's entities too, which is where its
names (`processing`, `start_time`) come from.

```
geotechnical_cpt_survey             + registration history, delivered and standardized
│                                     location, delivered vertical position
├── cone_penetrometer_survey        + trajectory, processing
│   ├── cone_penetrometer           + zero load measurement
│   ├── parameters
│   ├── cone_penetration_test
│   │   └── cone_penetration_test_result   (bro_id, seq)
│   └── dissipation_test                   (bro_id, seq)
│       └── dissipation_test_result        (bro_id, seq, dissipation_test_seq)
└── additional_investigation
    └── removed_layer                      (bro_id, seq)
```

### The choices

`tables/input/choices/<type>.json` says, per entity:

- which object it is read from (`at`);
- the field of an attribute where the order of attributes and fields does not say
  it (`attributes`);
- which XSD fields the model lacks, kept as columns (`extra`) or left out (`omit`),
  each with its reason;
- which column to rename (`columns`), and which model-required column may be empty
  (`nullable`), with the reason.

The generator pairs the rest by order and fails when the counts or units disagree.
For CPT that is 17 entity paths and 11 exceptions.

### What is stored besides the tables

Each type has its own Postgres schema (`cpt`) with two more tables:

- **`document`** holds every loaded document as delivered, zstd-compressed (13×:
  1.6 MB for 21 MB of CPT XML), with its SHA-256, the namespace it declares (its XSD
  release), where it came from and when.
  - A reload skips a document whose hash is unchanged.
  - A changed document replaces everything read from it (the delete cascades).
  - A deregistered object (BRO answers with `BRO_DO`) stays a `document` row with
    `deregistered` and its time, and no data.
- **`layout`** records which layout the tables were built with.

### Migration

The tables are derived from `document`, so migrating is rebuilding. When the
generated layout differs from the recorded one, the loader drops the tables, creates
them anew, re-projects every stored document and recreates the views, in one
transaction. Nothing is fetched again.

This covers a new XSD release (regenerate the object schema), a corrected catalogue
and changed choices alike. A failed rebuild rolls back, as the tests show. For
the corpus it takes about 5 s.

### How documents get there

```
XML ─ parser ─► object ─ project ─► Arrow tables ─ ADBC (binary COPY) ─► Postgres
```

- The projector needs nothing but the layout.
- Points travel as EWKB, which PostGIS's binary input reads.
- Arrow keeps the door open to DuckDB and Parquet as further sinks without
  another loader.

Loading the 102-document corpus takes about 4 s.

### Views for the tasks

`tables/views/<type>.sql` holds the views the tasks use. Each map layer is one view
with one geometry column in RD (EPSG:28992), a unique `bro_id` and flat attributes:

- **`cpt.cpt`**: one CPT per row. Its location is the delivered one when in RD,
  else the standardized one transformed. Levels are relative to NAP.
- **`cpt.cpt_profile`**: one measurement per row, with its level relative to NAP.
  `level_from` says whether that level comes from the measured depth or from the
  penetration length.
- **`cpt.dissipation`**: one dissipation test per row.

## 3. The evidence

### The corpus

`bro_xml_tables.corpus` samples BRO's public REST API reproducibly:

- 60 seeded areas across the country and its sea give a pool of 1,326 CPTs.
- From the pool it picks:
  - 35 IMBRO and 35 IMBRO/A;
  - the 10 deepest;
  - 10 with dissipation tests;
  - 10 corrected;
  - 5 deregistered.
- That makes 102 documents, committed as `bro-xml/testdata/corpus/cpt.tar.zst` (1.1 MB).
- Alongside them:
  - the manifest, `cpt.json`, with each document's reasons for being picked;
  - BRO's own summary of each object, `cpt.characteristics.json`.
- Rerunning it gives byte-identical files.

Two gaps:

- **No offshore CPT.** The areas held none: `waterDepth` is empty in all 97.
- **No older XSD releases.** The API serves only the current one; those come from
  `bro-xml/testdata/`.

### The profile decided

`bro-xml/tables/output/profile/cpt.profile.json` summarises every field over the 97 CPTs. The
numbers that shaped the design:

| Finding | Number | Consequence |
|---|---|---|
| `finalProcessingDate` is `onbekend` | 45 of 97 | dates stay text; NULL would hide it |
| horizontal / vertical positioning date `onbekend` | 26 / 22 of 97 | same |
| "yes/no" fields with a third value: `additionalInvestigationPerformed` and the 3 processing flags are `ja`/`nee`/`onbekend` (`onbekend` iff IMBRO/A) | 47 of 97 | text, not boolean |
| GML times: date only vs date-time with offset | 104 / 109 values | text; a timestamp would invent a time |
| result time differs from the start time | 0 of 116 tests | kept as an `extra` column, documented |
| measurements not in penetration order | 76 of 97 CPTs | `seq` keeps document order; views order by length |
| O&M fields (`type`, `sampledFeature`, `relatedObservation`, …) | 0 of 97 | left out; a test fails if one ever holds a value |
| parties and operators (`researchOperator`, …) | 0 of 97 | BRO's public API leaves them out; columns stay for own deliveries |
| `depth` measured | 83 of 97 CPTs | the profile view falls back to penetration length and says so |
| a deregistered object is `BRO_DO` with only its BRO-ID and time | 5 of 5 | the parser refuses it; the loader records it |

### Proofs

None of these rests on our judgment:

| Proof | Result |
|---|---|
| Every non-null value the parser produces lands in exactly one cell (`coverage.py`) | 987,961 values in 97 documents, 0 differences |
| …and the same counts per column in Postgres | equal for every column |
| What the layout leaves out never holds a value | 0 values |
| No constraint rejects a real document (`constraints.py`, then the load) | 0 violations of 141 columns' not-nulls and 52 range checks |
| Agreement with BRO's own summary of each object (`reconcile.py`): locations, depths, offset, dates, codes, flags | 1,740 fields of 97 objects, 0 differences |
| Every code is in its BRO code list (refcodes API) and allowed under the document's quality regime | 1,067 codes, 0 unknown, 0 not allowed; `registrationStatus` (97) has no list in the API |
| The delivered location against BRO's standardized one, transformed to RD | at most 7 mm apart |
| QGIS opens a view as a layer: `qgis_process` ran `native:extractbyexpression` on `cpt.cpt` | 12 features, as SQL gives; names, types, values intact |
| A CSV export of a CPT profile against its XML | 2,883 rows and mean qc 21.094 MPa in both |
| Every task under `EXPLAIN ANALYZE` | 10 of 12 under 20 ms; `averages` 95 ms and `sand-layer` 326 ms, both scans over all 115,875 measurements |
| Reloading the same files | 102 of 102 unchanged |
| A new layout rebuilds from `document` | same row counts, views back |

The constraint check found four violations before the load, each now a documented
decision:

- **`object_id_accountable_party`, `delivery_responsible_party`.** Required by the
  model, empty in 97 of 97: the public API withholds them. They are nullable, with
  that reason in the choices.
- **`cone_resistance_before`/`after`.** Required within the zero-load measurement,
  but that whole group is optional (0..1) and absent in 22 CPTs. This became a
  rule: the attributes of an optional group are nullable.

### Bugs found

- **The parser read a `BRO_DO` as a CPT.** It silently returned `{broId}` and lost
  the deregistration. It now refuses any element other than the schema's
  registration object (`NotTheRegistrationObject`), and READER.md says so for every
  reader.

### Not done

- **Reconciliation with PDOK's GeoPackages.** They are on an external drive that is
  not here. `docs/reference/pdok-cpt-gpkg.md` has their structure; the per-`bro_id`
  comparison of values waits.
- **An engineer doing two tasks without help.** That needs an engineer.

## 4. The other four types

All five catalogues extract (`bro-xml/catalogue/`):

| Type | Entities | Attributes | Data groups / associations | Tables by the rules |
|---|---|---|---|---|
| CPT | 17 | 140 | 9 / 7 | 10 |
| BHR-GT | 93 | 628 | 65 / 27 | 46 |
| BHR-G | 72 | 501 | 50 / 24 | 41 |
| GMW | 17 | 78 | 14 / 1 | 7 |
| GLD | 11 | 43 | 5 / 6 | 7 |

Rules 1, 3, 5 and 6 hold unchanged. Rule 2 and the single-owner assumption do not:

1. **Merging data groups clashes in BHR-GT (32 names) and BHR-G (38).**
   - In *Bepaling korrelgrootteverdeling*, the standard and the detailed grain-size
     distributions both have `fractie63tot90um` and others.
   - In *Laag*, the soil's and the rock's colour, gradings and inhomogeneities
     collide.
   - Proposed: a data group of one whose names clash with its owner's, or with a
     sibling's, becomes its own table, as PDOK does. Both groups of a clashing pair
     become tables, so the result does not depend on order.
2. **An entity with several owners (BHR-G).**
   - *Grond* (soil) belongs to *Laag*, *Laagdeel* and *Laagje*.
   - *Schelpenbestanddeel* belongs to the shell fraction and its archive variant.
   - Proposed: one table with a nullable `<owner>_seq` per owner and a check that
     exactly one is set.
3. **A relation to another registration object (GMW).** A well refers to "a choice
   of Geotechnisch Sondeeronderzoek, Booronderzoek". Those are other registration
   objects, not parts of the well. Proposed: a column holding the referenced BRO-ID.
4. **A self-association (GLD).** *Observatie* refers to an *Observatie*. Proposed:
   a column holding the referenced observation's id.
5. **Bounded repeats (BHR-GT).** Data groups like 0..2, 3..20 and 100..150000 are
   tables under rule 2, which is right. The large ones (100..150000) are lab
   measurement series, the BHR-GT counterpart of CPT's results.

Each type also needs its choices (93 entity paths for BHR-GT) and a sampler: BHR-GT,
BHR-G and GMW have a characteristics search like CPT's; GLD has none, so its sample
goes through the bro-ids of the accountable parties found for GMW.

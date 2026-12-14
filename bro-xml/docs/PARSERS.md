# Parsers: one object schema, a reader per language

How a BRO XML parser in TypeScript, Python, Rust or Julia works off the generated
object schemas, and how schema generation fits into the whole.

## The object schema is the contract

`schemagen` is a dev-time tool. What it produces, `schemagen/output/schemas/<type>.schema.json`, is
the product. Everything downstream depends only on the committed schemas, never on
the XSDs, BRO's supplement or Python:

```
BRO XSDs + supplement ──► schemagen (Python, dev time) ──► schemagen/output/schemas/<type>.schema.json   ← the contract
                                                              │   (+ schemagen/vocabulary/, testdata/)
        ┌──────────────────────┬──────────────────────┬───────┴──────────────┬──────────────────┐
   TypeScript              Python                 Rust                  Relational projection   Refcodes
   codegen: producers      reader interprets      codegen: structs      Parquet + Frictionless
   + inferred types        + generated models     + reader functions    (also from the schema)
        │                      │                      │                       │
     webapp               pipelines, notebooks   speed, wasm, DuckDB    Julia, R, DuckDB, Excel, …
```

Generating schemas in Python is fine because nothing else runs Python: the schema
is plain JSON with a format version (`bro:format`), and READER.md says what a
reader does with it.

## What every language needs

1. **A reader** that does what READER.md says: about nine decodes, the `columns`
   decoder for CSV blocks, and the namespace remap. It's a fixed, small amount of
   code, written once per language and never per BRO type. The Python reference
   reader, `python_parser/src/bro_xml_parser/parser.py`, is about 320 lines.
2. **Types for the output**, generated from the schema.

A language can interpret the schema at runtime or generate code from it at build
time. TypeScript generates code; Python interprets, which suits a dynamic language.

### Paths need no XPath engine

Across all five types the schemas use one path shape: child steps (`./a:b/c:d`),
optionally ending in an attribute (`/@xlink:href`). The only exception is 8
BHR-GT `|` unions that allow two element names for one value. The reader itself
uses `.//gml:pos` and `.//gml:Point/@srsName` for locations, and the string value
of a node.

So a reader needs only "find a child by namespace and local name", not XPath.
That keeps a Rust or Julia reader small and every reader the same. To make this a
guarantee, restrict `bro:at` and `bro:each` to that subset in the meta-schema and
replace the `|` union with a list of alternatives (see Next steps).

## Per language

### TypeScript

Already designed in the TS spike (`bro-xml-parser-ts/spike/ir-to-ts.ts`):

- codegen turns each object schema into producer combinators,
  `object({ fields: { broId: text("./brocom:broId"), … } })`;
- the output types are inferred from those producers, and only the CSV row types
  are emitted, from the columns.

The generator still targets the spike's format. It needs updating to format 1.0:
no `bro:presence`, no `flags` or `sortBy`, the `id` field, and one keyword prefix.

### Python and pydantic

- **Reader:** the interpreter as it is: `Parser(schema).parse(xml)` gives a dict.
- **Types:** generated `models/<type>.py`:
  - objects become `BaseModel`s and arrays become `list[X]`;
  - nullable leaves become `X | None`;
  - `Coded`, `Measure` and `Location` are shared models, and `VoidReason` is a
    `Literal`;
  - each CSV record gets a row model from its `columns`, as TS emits its row
    types.
- **Use:** `CPT.model_validate(parser.parse(xml))`.
- **Generator:** our own, about 150 lines like `ir-to-ts.ts`, rather than
  datamodel-code-generator. The schema subset is small and known, and the hard
  part is naming nested classes, which a generic tool does badly.
- **TypedDict instead:** for editor and type-checker support with no validation
  cost, generate `TypedDict`s instead of, or as well as, the models. Pydantic's
  core is fast enough that a 945 × 25 CPT block is no problem.

The root README puts Pydantic after the *relational* schema. Both can exist:
nested models from the object schema describe what the parser returns, and flat
row models from the relational schema describe the tables.

### Rust

- **Types:** generated `serde` structs, with `#[serde(rename_all = "camelCase")]`
  and `Option<T>` / `Vec<T>`.
- **Reader, simple version:** a generic interpreter builds a `serde_json::Value`,
  which `serde_json::from_value` turns into the structs.
- **Reader, idiomatic version:** a generated read function per struct over
  `roxmltree`, like the TS producers. With the path subset each `bro:at` compiles
  to a few child lookups. Fastest of all, and no runtime XPath.
- **A shared core:** Rust is the only candidate for a single reader used
  everywhere, compiled to wasm for the browser, a PyO3 module for Python, and the
  DuckDB extension. That only pays off if speed becomes a problem (long GLD time
  series, bulk CPT runs). A native reader per language is cheaper than bindings
  while the reader stays this small.

### Julia

- **Reader:** a port of the interpreter, about 300 lines on EzXML.jl (libxml2,
  so XPath is there anyway), giving Dicts or `JSON3` objects.
- **Types:** generated structs are possible but not very idiomatic.
- **More likely:** Julia users want tables, not nested structs, so the relational
  projection is their interface: Parquet through Arrow.jl or DuckDB. No Julia
  reader until someone needs XML → Julia directly.

## Keeping the readers equal

Readers in several languages stay equal only if they're checked against the same
thing:

- each document in `testdata/<type>/` gets `<doc>.expected.json`, written by the
  reference reader and committed;
- every reader must reproduce it exactly;
- a schema change that changes an expected output shows up as a diff, like a new
  XSD shows up in `schemagen/output/schemas/`.

This replaces the TS spike's `golden/` as the cross-language check.

## Next steps

1. Commit the five types (CPT, BHR-GT, BHR-G, GMW, GLD).
2. Commit expected outputs for every testdata document, with a test that the
   Python reader reproduces them.
3. Restrict paths in the meta-schema to the child-step subset, with a list of
   alternatives in place of `|`. This changes the format, so it belongs before
   1.0 is published.
4. Decide the keyword prefix (`bro:` or `bedrock-engineer:`). The spike's
   working tree has already switched.
5. Update the TS codegen to format 1.0 and run it against the expected outputs.
6. The Python models generator.
7. Rust and Julia once there's a consumer.

# bedrock-parsers

Reads ground investigation files into objects and related tables.

| Format | Status |
|---|---|
| BRO-XML | Files into objects and tables, with Python: Arrow tables for any dataframe library, and loaded into Postgres, SQLite or a GeoPackage |
| AGS | Planned |
| GEF | Planned |

[docs/](docs/index.md) says how it works, and what works today.

## Working on the repo

The code needs [uv](https://docs.astral.sh/uv/) and [just](https://just.systems/). `just`
lists the recipes:

| Recipe | What it does |
|---|---|
| `just test` | Runs every test |
| `just lint`, `just format` | Checks or fixes the code style |
| `just schemas [types]` | Generates the object schemas of every BRO type, or only of some: `just schemas cpt`, and copies them into the parser |
| `just relational-schemas [types]` | Generates the relational schemas from the object schemas and the table decisions, and copies them into the parser |
| `just ddl [types]` | Generates the Postgres and SQLite DDL from the relational schemas |
| `just refcodes` | Downloads the code lists that the object schemas name, from BRO's refcodes API |
| `just expected [types]` | Rewrites the expected output of every test document. It records what the parser does, right or wrong, so read the diff before you commit it |

When you change how something works, update its document in the same commit. Each document answers one
question, and [docs/index.md](docs/index.md#documentation-table-of-contents) lists them. A document outside `docs/bro-xml/` only
says things that hold for every format, and uses BRO as an example at most.

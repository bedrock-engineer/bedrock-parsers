# bedrock-parsers

Reads ground investigation files into objects and related tables.

| Format | Status |
|---|---|
| BRO-XML | Works in a first version, with Python: files into objects and related tables. [Fill a database](docs/bro-xml/fill-a-database.md) shows how |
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
| `just schemas [types]` | Generates the object schemas, relational schemas and SQL of every BRO type, or only of some: `just schemas cpt`. Copies them to the parsers |
| `just relational-schemas [types]` | The same, without the object schemas |
| `just refcodes` | Downloads the code lists that the object schemas name, from BRO's refcodes API |
| `just expected [types]` | Rewrites the expected output of every test document. It records what the parser does, right or wrong, so read the diff before you commit it |

The tests that fill a Postgres database only run when `BRO_XML_PARSER_POSTGRES` has the URI of a database with PostGIS.
They only touch the database schema `bro_xml_parser_test`, which they make and drop. One way to get such a database is Docker:

```
docker run --rm -e POSTGRES_PASSWORD=test -p 55432:5432 postgis/postgis:17-3.5
```

The URI is then `postgresql://postgres:test@localhost:55432/postgres`.

When you change how something works, update its document in the same commit. Each document answers one
question, and [docs/index.md](docs/index.md#documentation-table-of-contents) lists them. A document outside `docs/bro-xml/` only
says things that hold for every format, and uses BRO as an example at most.

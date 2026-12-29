# bedrock-parsers

Reads ground investigation files into objects and related tables.

| Format | Status |
|---|---|
| BRO-XML | Works in a first version, with Python (`pip install bro-xml-parser`): files into objects and related tables. [Fill a database](docs/bro-xml/fill-a-database.md) shows how |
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
| `just typecheck` | Checks the types, with mypy |
| `just schemas [types]` | Generates the object schemas, relational schemas and SQL of every BRO registration type, or only of some: `just schemas cpt`. Copies them to the parsers |
| `just relational-schemas [types]` | The same, without the object schemas |
| `just refcodes` | Downloads the code lists that the object schemas name, from BRO's refcodes API |
| `just expected [types]` | Rewrites the expected output of every test document. It records what the parser does, right or wrong, so read the diff before you commit it |

GitHub Actions checks the code style and the types and runs every test on each pull request, also the Postgres ones below.

The tests that fill a Postgres database only run when `BRO_XML_PARSER_POSTGRES` has the URI of a database.
They only touch the database schema `bro_xml_parser_test`, which they make and drop. One way to get such a database is Docker:

```
docker run --rm -e POSTGRES_PASSWORD=test -p 55432:5432 postgres:17
```

The URI is then `postgresql://postgres:test@localhost:55432/postgres`.

When you change how something works, update its document in the same commit. Each document answers one
question, and [docs/index.md](docs/index.md#documentation-table-of-contents) lists them. A document outside `docs/bro-xml/` only
says things that hold for every format, and uses BRO as an example at most.

## Release the Python parser

Releases come from `main`:

1. Set the new version in `bro-xml/python-parser/pyproject.toml`: `uv version --package bro-xml-parser 0.2.0`.
2. Merge `dev` into `main` with a pull request.
3. Tag the commit on `main` with that version, and push the tag: `bro-xml-parser-v0.2.0`.
4. Approve the run in GitHub Actions, once its tests pass. It then publishes to PyPI.

A version can be published only once, also when you delete it from PyPI.

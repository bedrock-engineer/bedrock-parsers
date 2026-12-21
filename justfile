set windows-shell := ["powershell.exe", "-NoLogo", "-NoProfile", "-Command"]

# List the recipes
default:
    @just --list

# Run every test suite
test: test-python

# Lint everything
lint: lint-python

# Format everything
format: format-python

# Regenerate bro-xml/schemagen/output/object-schemas from BRO's XSDs and schemagen/input, and copy them to the parsers
schemas *types:
    uv run python -m bro_xml_schemagen.object_schemas {{types}}
    uv run python -m bro_xml_schemagen.copy_to_parsers

# Regenerate bro-xml/schemagen/output/relational-schemas from the object schemas and the table decisions, and copy them to the parsers
relational-schemas *types:
    uv run python -m bro_xml_schemagen.relational_schemas {{types}}
    uv run python -m bro_xml_schemagen.copy_to_parsers

# Regenerate the Postgres DDL in bro-xml/databases/output/postgres from the relational schemas
ddl *types:
    uv run bro-databases ddl {{types}}

# Rewrite the expected output next to each document in bro-xml/testdata
expected *types:
    uv run python bro-xml/python-parser/tests/test_expected.py {{types}}

# Fetch the code lists the object schemas name into bro-xml/schemagen/output/refcodes
refcodes:
    uv run python -m bro_xml_schemagen.refcodes

[group('python')]
test-python:
    uv run pytest

[group('python')]
lint-python:
    uv run ruff check
    uv run ruff format --check

[group('python')]
format-python:
    uv run ruff check --fix
    uv run ruff format

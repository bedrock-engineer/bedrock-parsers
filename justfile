set windows-shell := ["powershell.exe", "-NoLogo", "-NoProfile", "-Command"]

# List the recipes
default:
    @just --list

# Run every test suite
test: test-python

# Lint everything
lint: lint-python

# Check the types of everything
typecheck: typecheck-python

# Format everything
format: format-python

# Regenerate the object schemas, the relational schemas and the SQL, and copy them to the parsers
schemas *types: (object-schemas types) (relational-schemas types)

# Regenerate bro-xml/schemagen/output/object-schemas from BRO's XSDs and schemagen/input
object-schemas *types:
    uv run python -m bro_xml_schemagen.object_schemas {{types}}
    uv run python -m bro_xml_schemagen.copy_to_parsers

# Regenerate the relational schemas and the SQL from the object schemas and the table decisions
relational-schemas *types:
    uv run python -m bro_xml_schemagen.relational_schemas {{types}}
    uv run python -m bro_xml_schemagen.sql {{types}}
    uv run python -m bro_xml_schemagen.copy_to_parsers
    uv run python bro-xml/python-parser/tests/test_names.py

# Rewrite the names of the BRO registration types and tables, as types, in the Python parser
names:
    uv run python bro-xml/python-parser/tests/test_names.py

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
typecheck-python:
    uv run mypy

[group('python')]
format-python:
    uv run ruff check --fix
    uv run ruff format

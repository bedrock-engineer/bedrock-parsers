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

# Regenerate bro-xml/schemas from BRO's XSDs and bro-xml/schemagen/types.json
schemas *types:
    uv run python -m bro_xml_schemagen {{types}}

# Rewrite the expected output next to each document in bro-xml/testdata
expected *types:
    uv run python bro-xml/python/tests/test_expected.py {{types}}

# Regenerate bro-xml/contracts from bro-xml/manifests
contracts:
    uv run bro-xml/scripts/generate_contracts_mo.py --apply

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

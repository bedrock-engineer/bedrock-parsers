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

# Regenerate bro-xml/schemagen/output/schemas from BRO's XSDs and schemagen/input
schemas *types:
    uv run python -m bro_xml_schemagen.schemas {{types}}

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

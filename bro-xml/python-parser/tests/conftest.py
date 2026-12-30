"""The files the tests read, in bro-xml/testdata/<bro registration type>/: a few examples per BRO
registration type, and for some a corpus of real documents. That is a zstd-compressed tar,
corpus.tar.zst, beside its manifest (corpus.json). A test that takes `corpus_type` runs once per BRO
registration type that has one."""

import io
import tarfile
from functools import cache
from pathlib import Path

import pytest
import zstandard
from bro_xml_parser import to_arrow

TESTDATA = Path(__file__).resolve().parents[2] / "testdata"


def pytest_generate_tests(metafunc):
    if "corpus_type" in metafunc.fixturenames:
        types = sorted(p.parent.name for p in TESTDATA.glob("*/corpus.tar.zst"))
        metafunc.parametrize("corpus_type", types, scope="module")


@cache
def read_corpus(name: str) -> list[tuple[str, bytes]]:
    data = (
        zstandard.ZstdDecompressor()
        .decompressobj()
        .decompress((TESTDATA / name / "corpus.tar.zst").read_bytes())
    )
    with tarfile.open(fileobj=io.BytesIO(data)) as tar:
        return [
            (member.name.removesuffix(".xml"), tar.extractfile(member).read())
            for member in tar.getmembers()
        ]


@pytest.fixture(scope="session")
def documents():
    """The corpus documents of a BRO registration type, as (BRO-ID, XML)."""
    return read_corpus


@pytest.fixture(scope="session")
def examples():
    """The paths of the example documents of a BRO registration type."""
    return lambda name: sorted((TESTDATA / name).glob("*.xml"))


@cache
def tables_of_examples(name: str) -> dict:
    return to_arrow((TESTDATA / name).glob("*.xml"))


@pytest.fixture(scope="session")
def example_tables():
    """The Arrow tables of the example documents of a BRO registration type, read once."""
    return tables_of_examples

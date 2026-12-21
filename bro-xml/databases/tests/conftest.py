"""The corpus of real documents the tests read: a zstd-compressed tar,
bro-xml/testdata/<type>/corpus.tar.zst, beside its manifest (corpus.json). A test
that takes `corpus_type` runs once per type that has one."""

import io
import tarfile
from functools import cache
from pathlib import Path

import pytest
import zstandard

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
    """The corpus documents of a type, as (BRO-ID, XML)."""
    return read_corpus

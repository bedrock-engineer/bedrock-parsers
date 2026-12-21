"""The corpus of real documents the tests read: one zstd-compressed tar per type
in bro-xml/testdata/corpus/. A test that takes `corpus_type` runs once per type
that has one."""

import io
import tarfile
from functools import cache
from pathlib import Path

import pytest
import zstandard

CORPUS = Path(__file__).resolve().parents[2] / "testdata" / "corpus"


def pytest_generate_tests(metafunc):
    if "corpus_type" in metafunc.fixturenames:
        types = sorted(
            p.name.removesuffix(".tar.zst") for p in CORPUS.glob("*.tar.zst")
        )
        metafunc.parametrize("corpus_type", types, scope="module")


@cache
def read_corpus(name: str) -> list[tuple[str, bytes]]:
    data = (
        zstandard.ZstdDecompressor()
        .decompressobj()
        .decompress((CORPUS / f"{name}.tar.zst").read_bytes())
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

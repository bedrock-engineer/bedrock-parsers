"""`characteristics`: BRO's response to a search, from the responses in
bro-xml/testdata/<type>/characteristics/."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from bro_xml_parser import (
    RejectedRequest,
    UnreadableFile,
    characteristics,
    characteristics_schema,
)

TESTDATA = Path(__file__).resolve().parents[2] / "testdata"


def response(bro_registration_type: str, name: str) -> bytes:
    return (
        TESTDATA / bro_registration_type / "characteristics" / f"{name}.xml"
    ).read_bytes()


def test_each_entry_is_an_object_in_the_order_of_the_response():
    found = characteristics(response("gmw", "area"))
    assert len(found) == 8
    first = found[0].object
    assert first["broId"].startswith("GMW")
    assert first["standardizedLocation"]["epsg"] == "EPSG:4258"
    assert first["deliveredLocation"]["epsg"] == "EPSG:28992"
    assert [p.warnings for p in found] == [[]] * 8


def test_a_corrected_entry_has_the_time_of_its_correction():
    found = characteristics(response("cpt", "corrected"))
    assert all(p.object["latestCorrectionTime"] for p in found)


def test_an_entry_without_a_value_that_the_xsd_requires_is_still_there():
    found = characteristics(response("cpt", "without-predrilled-depth"))
    assert len(found) == 3
    (without,) = [p for p in found if p.object["predrilledDepth"] is None]
    assert without.warnings == ["Required value missing: predrilledDepth"]


def test_responses_read_at_the_same_time_give_what_they_give_one_by_one():
    responses = [
        response("cpt", "corrected"),
        response("cpt", "without-predrilled-depth"),
    ] * 20

    def read(xml: bytes) -> list:
        return [(p.object, p.warnings) for p in characteristics(xml)]

    with ThreadPoolExecutor(8) as pool:
        assert list(pool.map(read, responses)) == [read(xml) for xml in responses]


def test_an_entry_taken_out_of_registration_is_left_out_with_a_warning():
    xml = response("cpt", "corrected")
    deregistered = xml.replace(
        b"<dispatchDocument>",
        b"<dispatchDocument><brocom:BRO_DO><brocom:broId>CPT000000000001</brocom:broId>"
        b"</brocom:BRO_DO></dispatchDocument><dispatchDocument>",
        1,
    )
    with pytest.warns(UserWarning, match="left out: CPT000000000001"):
        found = characteristics(deregistered)
    assert [p.object for p in found] == [p.object for p in characteristics(xml)]


def test_a_response_without_entries_gives_none():
    assert characteristics(response("cpt", "empty")) == []


def test_a_rejected_search_raises_with_the_reason_of_bro():
    with pytest.raises(RejectedRequest, match="groter dan 2000"):
        characteristics(response("cpt", "rejected"))


def test_a_file_that_is_no_response_to_a_search_is_refused():
    dossier = min((TESTDATA / "cpt").glob("*.xml")).read_bytes()
    with pytest.raises(UnreadableFile, match="no dispatchCharacteristicsResponse"):
        characteristics(dossier)


def test_a_location_with_another_srs_dimension_gives_a_warning():
    changed = response("bhrgt", "area").replace(
        b'srsDimension="2"', b'srsDimension="3"', 1
    )
    (parsed,) = characteristics(changed)
    assert any("srsDimension 3" in warning for warning in parsed.warnings)


def test_a_response_for_a_bro_registration_type_without_characteristics_is_refused():
    gld = response("cpt", "corrected").replace(b"xsd/dscpt/1.1", b"xsd/dsgld/1.0")
    with pytest.raises(UnreadableFile, match="for a gld, which has no characteristics"):
        characteristics(gld)


def test_a_bro_registration_type_without_characteristics_has_no_schema():
    assert characteristics_schema("cpt")["bro:registrationObjects"] == ["CPT_C"]
    with pytest.raises(ValueError, match="A gld has no characteristics"):
        characteristics_schema("gld")

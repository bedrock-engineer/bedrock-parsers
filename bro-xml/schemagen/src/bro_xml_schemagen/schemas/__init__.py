"""The object schema of each BRO type with a `schemagen/input/<type>-xsd-supplement.json`:
the XSD it names, downloaded once into a cache, through the generator with what BRO
publishes beside it (the rest of that file, and `crs-xsd-supplement.json` next to it),
checked against the bro: keywords and written to `schemagen/output/schemas/`."""

from __future__ import annotations

import json
from pathlib import Path

import xmlschema
from jsonschema import Draft202012Validator
from referencing import Registry, Resource

from ..download import fetch, load_xsd
from ..generator import Supplement, object_schema
from ..paths import (
    BRO_KEYWORDS,
    CRS,
    INPUT,
    OBJECT_SCHEMA_SUFFIX,
    SCHEMAS,
    XSD_SUPPLEMENT_SUFFIX,
)
from ..paths import XSD_CACHE as CACHE

REGISTRATION_OBJECT = "registrationObject"
"""The field that says which registration object the parser read."""


def types() -> dict[str, dict]:
    """Each BRO type: its `schemagen/input/<type>-xsd-supplement.json`, by name. The
    supplement with the CRSs holds for every type, so it is not one."""
    return {
        path.name.removesuffix(XSD_SUPPLEMENT_SUFFIX): json.loads(
            path.read_text(encoding="utf-8")
        )
        for path in sorted(INPUT.glob(f"*{XSD_SUPPLEMENT_SUFFIX}"))
        if path != CRS
    }


def registration_objects(xsd: xmlschema.XMLSchemaBase) -> list[str]:
    """The elements that can hold a BRO entry, sorted by name: the global elements in the
    XSD's own namespace that stand in for BRO's `RegistrationObject`, directly or through
    another element. An XSD has several: `CPT_O`, and `CPT_O_DP` for the
    owner and the party that delivered the data."""

    def stands_in(element) -> bool:
        heads = []
        head = element.substitution_group
        while head is not None and head not in heads:
            if head.endswith("}RegistrationObject"):
                return True
            heads.append(head)
            head = xsd.maps.elements[head].substitution_group
        return False

    found = sorted(e.local_name for e in xsd.elements.values() if stands_in(e))
    if not found:
        raise ValueError(f"No element of {xsd.url} stands in for RegistrationObject")
    return found


def shared_object_schema(schemas: dict[str, dict]) -> dict:
    """The one schema of all registration objects, from the schema of each by name. They
    differ in their title, the name of the element, and their XSD type (`bro:type`), and
    may not differ in anything else."""
    untitled = {
        name: {k: v for k, v in schema.items() if k not in ("title", "bro:type")}
        for name, schema in schemas.items()
    }
    first, *others = untitled
    different = [name for name in others if untitled[name] != untitled[first]]
    if different:
        raise ValueError(f"{', '.join(different)}: other fields than {first}")
    return untitled[first]


def with_registration_object(schema: dict, names: list[str]) -> dict:
    """`schema` with a first field that says which of the elements `names` was read."""
    if REGISTRATION_OBJECT in schema["properties"]:
        raise ValueError(f"The XSD has a field {REGISTRATION_OBJECT} of its own")
    field = {
        "description": "The name of the element in the BRO-XML file that held the BRO entry.",
        "type": "string",
        "enum": names,
        "bro:decode": "elementName",
    }
    return {
        **schema,
        "properties": {REGISTRATION_OBJECT: field, **schema["properties"]},
        "required": [REGISTRATION_OBJECT, *schema["required"]],
    }


def supplement(spec: dict, cache: Path = CACHE) -> Supplement | None:
    """The supplement in a type's file: everything but the URL of the XSD."""
    sections = {k: v for k, v in spec.items() if k != "xsd"}
    if set(sections) <= {"$comment"}:
        return None
    return Supplement.from_json(sections, fetch=lambda url: fetch(url, cache))


def crs() -> dict[str, dict]:
    """The CRSs a BRO location can be in, and what each `gml:pos` value is, in order."""
    return json.loads(CRS.read_text(encoding="utf-8"))["crs"]


def object_schema_validator() -> Draft202012Validator:
    """A validator for object schemas: JSON Schema 2020-12 plus the bro: keywords that
    an object schema can have."""
    keywords = json.loads(BRO_KEYWORDS.read_text(encoding="utf-8"))
    registry = Registry().with_resource(
        keywords["$id"], Resource.from_contents(keywords)
    )
    return Draft202012Validator(
        {"$ref": keywords["$defs"]["objectSchema"]["$id"]}, registry=registry.crawl()
    )


def generate(name: str, cache: Path = CACHE) -> dict:
    """The object schema of one BRO type."""
    spec = types()[name]
    xsd = load_xsd(spec["xsd"], cache)
    names = registration_objects(xsd)
    schema = shared_object_schema(
        {
            element: object_schema(
                xsd, element, supplement=supplement(spec, cache), crs=crs()
            )
            for element in names
        }
    )
    schema = with_registration_object(schema, names)
    document = {
        "$schema": schema.pop("$schema"),
        "$id": f"urn:bro-xml:object-schema:{name}",
        "title": f"{name} object",
        "$comment": f"GENERATED by bro-xml/schemagen from the XSD and schemagen/input/ ({name}{XSD_SUPPLEMENT_SUFFIX}, crs-xsd-supplement.json). Do not edit.",
        "bro:format": schema.pop("bro:format"),
        "bro:source": {
            "xsd": spec["xsd"],
            "version": xsd.version,
            "registrationObjects": names,
        },
        **schema,
    }
    object_schema_validator().validate(document)
    return document


def write(name: str, cache: Path = CACHE, schemas: Path = SCHEMAS) -> Path:
    path = schemas / f"{name}{OBJECT_SCHEMA_SUFFIX}"
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(generate(name, cache), indent=2, ensure_ascii=False) + "\n"
    path.write_text(text, encoding="utf-8", newline="\n")
    return path

"""Emit: an element tree, after the idiom rules, → JSON Schema 2020-12 with `bedrock:` and `bro:` keywords."""

from __future__ import annotations

import re
from typing import Any

from .walk import Element

JSON_SCHEMA = "https://json-schema.org/draft/2020-12/schema"
CLARK = re.compile(r"\{([^}]+)\}([\w.-]+)")
GML_ID = "./@{http://www.opengis.net/gml/3.2}id"

INTEGER_TYPES = {
    "integer",
    "nonNegativeInteger",
    "positiveInteger",
    "nonPositiveInteger",
    "negativeInteger",
    "long",
    "int",
    "short",
    "byte",
    "unsignedLong",
    "unsignedInt",
    "unsignedShort",
    "unsignedByte",
}
NUMBER_TYPES = {"decimal", "double", "float"}
DATE_TYPES = {"date", "dateTime"}

LEAF_VALUES = {
    "text": {"type": "string"},
    "integer": {"type": "integer"},
    "number": {"type": "number"},
    "quantity": {"type": "number"},
    "boolean": {"type": "boolean"},
    "date": {"type": "string", "format": "date"},
    "dateTime": {"type": "string", "format": "date-time"},
    "code": {"$ref": "#/$defs/Coded"},
    "measure": {"$ref": "#/$defs/Measure"},
    "gmlLocation": {"$ref": "#/$defs/Location"},
}


SHARED_DEFS = {
    "Coded": {
        "title": "Coded",
        "type": "object",
        "properties": {"code": {"type": "string"}, "codeSpace": {"type": "string"}},
        "required": ["code", "codeSpace"],
        "additionalProperties": False,
    },
    "Measure": {
        "title": "Measure",
        "type": "object",
        "properties": {"value": {"type": "number"}, "uom": {"type": "string"}},
        "required": ["value", "uom"],
        "additionalProperties": False,
    },
    "Location": {
        "title": "Location",
        "type": "object",
        "properties": {
            "x": {"type": "number"},
            "y": {"type": "number"},
            "epsg": {"type": "string"},
        },
        "required": ["x", "y", "epsg"],
        "additionalProperties": False,
    },
}
DEF_OF_DECODE = {"code": "Coded", "measure": "Measure", "gmlLocation": "Location"}


def builtin_decode(element: Element) -> str:
    """The decode of a leaf by its built-in XSD type alone."""
    if element.simple in INTEGER_TYPES:
        return "integer"
    if element.simple in NUMBER_TYPES:
        return "number"
    if element.simple == "boolean":
        return "boolean"
    if element.simple in DATE_TYPES:
        return element.simple
    return "text"


def object_property_name(element: Element) -> str:
    """The output key: the local name in camelCase, a leading acronym lowercased whole
    (`NITGCode` → `nitgCode`)."""
    local = re.sub(
        r"^[A-Z]+(?=[A-Z][a-z0-9])", lambda m: m.group(0).lower(), element.name
    )
    return local[:1].lower() + local[1:]


def documented(element: Element) -> dict:
    """The XSD documentation as `description`. BRO's annotations (generated from its
    UML model) read "Definition: ... Explanation: ...": the description is the
    definition, then the explanation as a paragraph of its own. Other annotations
    (the OGC profiles') are the description whole."""
    if not element.documentation:
        return {}

    def tidy(text: str) -> str:
        return re.sub(r"\s+", " ", text).strip()

    before, _, definition = element.documentation.partition("Definition:")
    if not definition or tidy(before):
        return {"description": tidy(element.documentation)}
    # Older XSDs start the explanation on a new line, newer ones on the same.
    description, _, explanation = definition.partition("Explanation:")
    paragraphs = [tidy(description), tidy(explanation)]
    return {"description": "\n\n".join(p for p in paragraphs if p)}


def nullable(element: Element) -> bool:
    """The parsed value can be null: the XSD lets the element be absent or nil."""
    return element.min_occurs == 0 or element.nillable


def or_null(schema: dict, null: bool) -> dict:
    """`schema`, or null too."""
    if not null:
        return schema
    if isinstance(schema.get("type"), str) and set(schema) <= {"type", "format"}:
        return {**schema, "type": [schema["type"], "null"]}
    return {"anyOf": [schema, {"type": "null"}]}


def counted(element: Element) -> dict:
    """An array's bounds: the XSD occurrence of the element that repeats. A nil
    occurrence holds no item, so a nillable element sets no minimum."""
    minimum = 0 if element.nillable else element.min_occurs
    return {
        **({"minItems": minimum} if minimum else {}),
        **({"maxItems": element.max_occurs} if element.max_occurs is not None else {}),
    }


class Emitter:
    def __init__(self, prefixes: dict[str, str]):
        self.prefixes = prefixes
        self.defs: dict[str, dict] = {}

    def qualified(self, namespace: str, name: str) -> str:
        return f"{self.prefixes[namespace]}:{name}"

    def qualify(self, value):
        """Write the Clark names (`{uri}local`) in a rule's XPaths with prefixes."""
        if isinstance(value, str):
            return CLARK.sub(lambda m: self.qualified(m.group(1), m.group(2)), value)
        if isinstance(value, dict):
            return {k: self.qualify(v) for k, v in value.items()}
        if isinstance(value, list):
            return [self.qualify(v) for v in value]
        return value

    def step(self, element: Element) -> str:
        return self.qualify(f"./{element.clark}{element.step}")

    def add_defs(self, defs: dict) -> None:
        for name, schema in defs.items():
            if self.defs.get(name, schema) != schema:
                raise ValueError(f"Two different $defs are named {name}")
            self.defs[name] = schema

    def document(self, root: Element) -> dict:
        body = self.object(root, null=False)
        return (
            {"$schema": JSON_SCHEMA, **body, "$defs": self.defs}
            if self.defs
            else {"$schema": JSON_SCHEMA, **body}
        )

    def object(self, element: Element, *, null: bool) -> dict:
        properties: dict[str, dict] = {}
        for child in element.children:
            key = object_property_name(child)
            if key in properties:
                raise ValueError(
                    f"{element.clark}: two object properties are named {key} ({child.clark})"
                )
            properties[key] = self.node(child)
        return {
            "type": ["object", "null"] if null else "object",
            # The XSD type: objects in different places with the same type are
            # the same kind of object (BHR-G's soil in a layer and a thin stratum).
            **(
                {"bedrock:type": self.qualify(element.type_name)}
                if element.type_name
                else {}
            ),
            # The XSD's content is a choice: exactly one object property is there.
            **({"bedrock:choice": True} if element.choice else {}),
            "properties": properties,
            "required": list(properties),
            "additionalProperties": False,
        }

    def node(self, element: Element) -> dict:
        schema = {**documented(element), **self.content(element)}
        if element.read_id:
            if schema["type"] == "array":
                schema["items"] = self.with_id(schema["items"])
            else:
                schema = self.with_id(schema)
        return schema

    def content(self, element: Element) -> dict:
        if element.decoder is not None:
            # The rows of one CSV block; its element's occurrence is not a row count.
            self.add_defs(element.defs)
            return {
                "type": "array",
                "items": {"$ref": f"#/$defs/{element.decoder['record']['name']}"},
                "bedrock:decoder": self.qualify(element.decoder),
            }
        if element.repeats:
            item = (
                self.leaf(element, at=None, null=element.nillable)
                if self.is_leaf(element)
                else self.object(element, null=element.nillable)
            )
            return {
                "type": "array",
                "bedrock:each": self.step(element),
                "items": item,
                **counted(element),
            }
        if self.is_leaf(element):
            return self.leaf(element, at=self.step(element), null=nullable(element))
        return {
            **self.object(element, null=nullable(element)),
            "bedrock:at": self.step(element),
        }

    @staticmethod
    def is_leaf(element: Element) -> bool:
        return element.decode is not None or element.simple is not None

    def leaf(self, element: Element, *, at: str | None, null: bool) -> dict:
        decode = element.decode or builtin_decode(element)
        if decode in DEF_OF_DECODE:
            name = DEF_OF_DECODE[decode]
            self.add_defs({name: SHARED_DEFS[name]})
        self.add_defs(element.defs)
        keywords = self.qualify(element.keywords)
        value: dict[str, Any]
        if "bro:voidReason" in keywords:
            value = {
                "anyOf": [
                    {"type": "string", "format": "bro-partial-date"},
                    {"$ref": "#/$defs/VoidReason"},
                    *([{"type": "null"}] if null else []),
                ]
            }
        else:
            value = dict(LEAF_VALUES[decode])
            if "bedrock:domain" in keywords:
                # The code list the XSD fixes: the codeSpace every value carries.
                value["properties"] = {
                    "codeSpace": {"const": keywords.pop("bedrock:domain")}
                }
            value = or_null(value, null)
        if at is not None:
            value["bedrock:at"] = at
        value["bedrock:decode"] = decode
        return {**value, **keywords}

    def with_id(self, schema: dict) -> dict:
        """The object schema with an `id` object property first, read from its `gml:id`."""
        id_property = {
            "type": ["string", "null"],
            "bedrock:at": self.qualify(GML_ID),
            "bedrock:decode": "text",
        }
        return {
            **schema,
            "properties": {"id": id_property, **schema["properties"]},
            "required": ["id", *schema["required"]],
        }

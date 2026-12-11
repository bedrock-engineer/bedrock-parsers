"""Emit: an element tree, after the idiom rules, → JSON Schema 2020-12 with `bro:` keywords."""

from __future__ import annotations

import re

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
DATE_TYPES = {"date", "dateTime", "gYear", "gYearMonth"}

LEAF_VALUES = {
    "text": {"type": ["string", "null"]},
    "integer": {"type": ["integer", "null"]},
    "number": {"type": ["number", "null"]},
    "quantity": {"type": ["number", "null"]},
    "boolean": {"type": ["boolean", "null"]},
    "date": {"type": ["string", "null"], "format": "bro-date"},
    "code": {"anyOf": [{"$ref": "#/$defs/Coded"}, {"type": "null"}]},
    "measure": {"anyOf": [{"$ref": "#/$defs/Measure"}, {"type": "null"}]},
    "gmlLocation": {"anyOf": [{"$ref": "#/$defs/Location"}, {"type": "null"}]},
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
        return "date"
    return "text"


def field_name(element: Element) -> str:
    """The output key: the local name in camelCase, a leading acronym lowercased whole
    (`NITGCode` → `nitgCode`)."""
    local = re.sub(
        r"^[A-Z]+(?=[A-Z][a-z0-9])", lambda m: m.group(0).lower(), element.name
    )
    return local[:1].lower() + local[1:]


def documented(element: Element) -> dict:
    """The XSD documentation as `description`. BRO's annotations (generated from its
    UML model) read "Definition: ... Explanation: ...": the definition is the
    description and the explanation goes in `bro:explanation`. Other annotations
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
    return {
        "description": tidy(description),
        **({"bro:explanation": tidy(explanation)} if tidy(explanation) else {}),
    }


def cardinality(element: Element) -> str:
    return f"{element.min_occurs}..{'*' if element.max_occurs is None else element.max_occurs}"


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
        body = self.object(root, nullable=False)
        return (
            {"$schema": JSON_SCHEMA, **body, "$defs": self.defs}
            if self.defs
            else {"$schema": JSON_SCHEMA, **body}
        )

    def object(self, element: Element, *, nullable: bool) -> dict:
        properties: dict[str, dict] = {}
        for child in element.children:
            key = field_name(child)
            if key in properties:
                raise ValueError(
                    f"{element.clark}: two fields are named {key} ({child.clark})"
                )
            properties[key] = self.node(child)
        return {
            "type": ["object", "null"] if nullable else "object",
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
            self.add_defs(element.defs)
            return {
                "type": "array",
                "items": {"$ref": f"#/$defs/{element.decoder['record']['name']}"},
                "bro:decoder": self.qualify(element.decoder),
                **self.occurs(element),
            }
        if element.repeats:
            item = (
                self.leaf(element, at=None)
                if self.is_leaf(element)
                else self.object(element, nullable=False)
            )
            return {
                "type": "array",
                "bro:each": self.step(element),
                "items": item,
                **self.occurs(element),
            }
        if self.is_leaf(element):
            return self.leaf(element, at=self.step(element))
        return {
            **self.object(element, nullable=True),
            "bro:at": self.step(element),
            **self.occurs(element),
        }

    @staticmethod
    def is_leaf(element: Element) -> bool:
        return element.decode is not None or element.simple is not None

    def leaf(self, element: Element, *, at: str | None) -> dict:
        decode = element.decode or builtin_decode(element)
        if decode in DEF_OF_DECODE:
            name = DEF_OF_DECODE[decode]
            self.add_defs({name: SHARED_DEFS[name]})
        self.add_defs(element.defs)
        if "bro:voidReason" in element.keywords:
            schema = {
                "anyOf": [
                    {"type": "string", "format": "bro-date"},
                    {"$ref": "#/$defs/VoidReason"},
                    {"type": "null"},
                ]
            }
        else:
            schema = dict(LEAF_VALUES[decode])
        if at is not None:
            schema["bro:at"] = at
        schema["bro:decode"] = decode
        schema.update(self.qualify(element.keywords))
        return {**schema, **self.occurs(element)}

    def with_id(self, schema: dict) -> dict:
        """The object schema with an `id` field first, read from its `gml:id`."""
        id_field = {
            "type": ["string", "null"],
            "bro:at": self.qualify(GML_ID),
            "bro:decode": "text",
        }
        return {
            **schema,
            "properties": {"id": id_field, **schema["properties"]},
            "required": ["id", *schema["required"]],
        }

    def occurs(self, element: Element) -> dict:
        return {
            "bro:occurs": cardinality(element),
            **({"bro:nillable": True} if element.nillable else {}),
        }

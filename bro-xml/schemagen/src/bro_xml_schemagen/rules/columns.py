"""SWE DataArray: BRO's CSV-in-XML blocks.

The XSD types every block as a generic `swe:DataArrayType`. Only the SWE
`DataRecord` BRO publishes next to the XSD says what the columns are, and only the
documents link a block to its record. So `types.json` names the record for each
DataArray type, and the record's columns (name, cell type, unit, nil values) are
copied into the schema: a parser needs nothing else.
"""

from __future__ import annotations

from dataclasses import dataclass

from lxml import etree

from ..walk import Element

SWE = "http://www.opengis.net/swe/2.0"
DATA_ARRAY = f"{{{SWE}}}DataArrayType"
ENCODED_VALUES = f"{{{SWE}}}EncodedValuesPropertyType"

CELL_TYPES = {
    "Quantity": "number",
    "Count": "integer",
    "Boolean": "boolean",
    "Category": "string",
    "Text": "string",
}


@dataclass(frozen=True)
class Record:
    """The SWE `DataRecord` of a DataArray type."""

    href: str
    """Where BRO publishes the record."""
    name: str
    """The record name documents declare (`swe:elementType/@name`)."""
    xml: str | bytes
    """The record document."""


def record_columns(record: Record) -> list[dict]:
    """The record's columns, in CSV order."""
    document = etree.fromstring(
        record.xml.encode() if isinstance(record.xml, str) else record.xml
    )
    columns = []
    for field in document.iter(f"{{{SWE}}}field"):
        component = next((c for c in field if isinstance(c.tag, str)), None)
        cell_type = (
            CELL_TYPES.get(etree.QName(component).localname)
            if component is not None
            else None
        )
        if cell_type is None:
            raise ValueError(f"{record.href}: unsupported field {field.get('name')}")
        column = {"name": field.get("name"), "type": cell_type}
        uom = component.find(f".//{{{SWE}}}uom")
        if uom is not None and uom.get("code"):
            column["unit"] = uom.get("code")
        nil = [(n.text or "").strip() for n in component.iter(f"{{{SWE}}}nilValue")]
        if nil:
            column["nil"] = nil
        columns.append(column)
    return columns


def row_schema(name: str, columns: list[dict]) -> dict:
    return {
        "title": name,
        "type": "object",
        "properties": {
            c["name"]: {
                "type": [c["type"], "null"],
                **({"bro:unit": c["unit"]} if "unit" in c else {}),
            }
            for c in columns
        },
        "required": [c["name"] for c in columns],
        "additionalProperties": False,
    }


def rule_for(records: dict[str, Record]):
    """The rule, with the records `types.json` names, keyed by DataArray type local name."""

    def rule(element: Element) -> Element:
        if DATA_ARRAY not in element.type_ancestry or element.type_name == DATA_ARRAY:
            return element
        type_name = (element.type_name or "").rsplit("}", 1)[-1]
        record = records.get(type_name)
        if record is None:
            raise ValueError(
                f"{element.clark}: no SWE record for DataArray type {type_name} in types.json"
            )
        columns = record_columns(record)
        at = f"./{element.clark}{element.step}"
        values = [c for c in element.children if ENCODED_VALUES in c.type_ancestry]
        encoding = f"{at}/{{{SWE}}}encoding/{{{SWE}}}TextEncoding"
        element.children = []
        element.decoder = {
            "name": "columns",
            "values": " | ".join(f"{at}/{v.clark}" for v in values),
            "record": {
                "href": record.href,
                "name": record.name,
                "at": f"{at}/{{{SWE}}}elementType/@name",
            },
            "rowSeparator": {"attr": f"{encoding}/@blockSeparator", "default": ";"},
            "colSeparator": {"attr": f"{encoding}/@tokenSeparator", "default": ","},
            "decimalSeparator": {
                "attr": f"{encoding}/@decimalSeparator",
                "default": ".",
            },
            "count": f"{at}/{{{SWE}}}elementCount/{{{SWE}}}Count/{{{SWE}}}value",
            "columns": columns,
        }
        element.defs[record.name] = row_schema(record.name, columns)
        return element

    return rule

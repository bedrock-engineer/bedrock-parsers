"""The supplement: what BRO publishes beside its XSD, as data
(the rest of `schemagen/input/<bro type>-source.json`).

Each section holds one kind of fact with the `source` that states it (a
`description`, and a `url` when there is one), and lists the fields it applies to by
their path of output field names in the parsed object
(`conePenetrometerSurvey.conePenetrationTest.phenomenonTime`):

- `records`: the SWE record of each CSV block (a SWE DataArray): `href`, where BRO
  publishes it, and `name`, the name documents give it. The XSD types every block
  as a DataArray, often one type for many blocks; only BRO's records and its
  documents say which record a block holds. A DataArray without one is an error.
- `elements`: the concrete element (`prefix:Name`) BRO puts in a slot the XSD leaves
  open (an abstract head, `xs:any`, an untyped element). The field is read as that
  element, like a GML property is read as the object it wraps.
- `decodes`: the `bedrock:decode` of an untyped leaf.
- `ids`: elements whose `gml:id` BRO registers as an identifier, read into an `id`
  field. Most `gml:id`s are document-local labels.
- `required`: fields that the XSD lets be absent but BRO requires. A parser refuses a file
  without one.
- `notUsed`: fields the XSD allows but BRO says the BRO type does not use; they are left
  out.

A path that matches no field, or a section without a source, is an error, so the
supplement cannot silently go stale when BRO issues a new XSD.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field, replace

from .rules.columns import Record
from .rules.property import unwrap
from .walk import Element

SECTIONS = ("records", "elements", "decodes", "ids", "required", "notUsed")


@dataclass(frozen=True)
class Patch:
    """Everything the supplement says about one field."""

    record: Record | None = None
    element: str | None = None
    decode: str | None = None
    id: bool = False
    required: bool = False


@dataclass
class Supplement:
    patches: dict[str, Patch] = field(default_factory=dict)
    not_used: set[str] = field(default_factory=set)
    matched: set[str] = field(default_factory=set)

    @classmethod
    def from_json(
        cls, data: dict, fetch: Callable[[str], str | bytes] | None = None
    ) -> Supplement:
        """The supplement in `data`; `fetch` downloads the SWE record of each block."""
        unknown = set(data) - set(SECTIONS) - {"$comment"}
        if unknown:
            raise ValueError(f"Unknown supplement sections: {sorted(unknown)}")
        for name in SECTIONS:
            source = data.get(name, {}).get("source", {}) if name in data else None
            if source is not None and not (
                isinstance(source, dict) and source.get("description")
            ):
                raise ValueError(f"Supplement section {name} cites no source")

        def fields(name: str):
            return data.get(name, {}).get("fields", {})

        patches: dict[str, Patch] = {}

        def patch(path: str, **change) -> None:
            patches[path] = replace(patches.get(path, Patch()), **change)

        for path, spec in fields("records").items():
            if fetch is None:
                raise ValueError("A record needs fetch to load it")
            patch(
                path,
                record=Record(
                    href=spec["href"], name=spec["name"], xml=fetch(spec["href"])
                ),
            )
        for path, element in fields("elements").items():
            patch(path, element=element)
        for path, decode in fields("decodes").items():
            patch(path, decode=decode)
        for path in fields("ids"):
            patch(path, id=True)
        for path in fields("required"):
            patch(path, required=True)
        return cls(patches=patches, not_used=set(fields("notUsed")))

    def is_used(self, path: str) -> bool:
        if path in self.not_used:
            self.matched.add(path)
            return False
        return True

    def before_rules(
        self, element: Element, path: str, elements: Callable[[str], Element]
    ) -> Element:
        patch = self.patches.get(path)
        if patch is None:
            return element
        self.matched.add(path)
        element.record = patch.record
        if patch.element is not None:
            # One of the slot's alternatives as walked in place, where the walk knows
            # what is above it; else the global element, for an abstract or open slot.
            inner = elements(patch.element)
            inner = next((c for c in element.children if c.clark == inner.clark), inner)
            element = unwrap(element, inner)
        if patch.decode is not None:
            element.decode = patch.decode
            element.children = []
        return element

    def after_rules(self, element: Element, path: str) -> Element:
        patch = self.patches.get(path)
        if patch is not None:
            if patch.record is not None and element.decoder is None:
                raise ValueError(f"{path}: a record for what is not a DataArray")
            element.read_id = patch.id
            if patch.required:
                if element.min_occurs or element.nillable:
                    raise ValueError(
                        f"{path}: the XSD requires it already, or lets it be nil"
                    )
                element.min_occurs = 1
        return element

    def check(self) -> None:
        """Raise when a field the supplement names matched no field."""
        stale = sorted((set(self.patches) | self.not_used) - self.matched)
        if stale:
            raise ValueError(f"Supplement matches no field: {', '.join(stale)}")

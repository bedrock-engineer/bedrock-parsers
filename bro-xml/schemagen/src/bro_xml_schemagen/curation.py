"""Curation: what the XSD cannot say, as data (`schemagen/curation/<type>.json`).

A patch edits one field, keyed by its path of output field names from the
registration object (`conePenetrometerSurvey.conePenetrationTest.phenomenonTime`):

- `columns`: the SWE record (`record`: its URL, `name`: the name documents give it)
  that defines the columns of a CSV block (a SWE DataArray). The XSD types every
  block as a DataArray, often one type for many blocks, so only a patch can say
  which record a block holds. A DataArray without one is an error.
- `element`: the concrete element (`prefix:Name`) BRO puts in a slot the XSD leaves
  open (an abstract head, `xs:any`, an untyped element). The field is read as that
  element, like a GML property is read as the object it wraps.
- `decode`: the `bro:decode` of an untyped leaf.
- `id`: read the element's `gml:id` into an `id` field. Most `gml:id`s are
  document-local labels; a few are identifiers BRO stores.

`notUsed` lists fields the XSD allows but BRO's documentation says the type does
not use; they are left out. `source` cites where BRO says so.

A patch or `notUsed` field that matches no field is an error, so the curation
cannot silently go stale when BRO issues a new XSD.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field

from .rules.columns import Record
from .rules.property import unwrap
from .walk import Element


@dataclass(frozen=True)
class Patch:
    columns: Record | None = None
    element: str | None = None
    decode: str | None = None
    id: bool = False


@dataclass
class Curation:
    patches: dict[str, Patch] = field(default_factory=dict)
    not_used: set[str] = field(default_factory=set)
    matched: set[str] = field(default_factory=set)

    @classmethod
    def from_json(
        cls, data: dict, fetch: Callable[[str], str | bytes] | None = None
    ) -> Curation:
        """The curation in `data`; `fetch` downloads the SWE record of a `columns` patch."""

        def patch(spec: dict) -> Patch:
            if "columns" in spec:
                columns = spec["columns"]
                if fetch is None:
                    raise ValueError("A columns patch needs fetch to load its record")
                record = Record(
                    href=columns["record"],
                    name=columns["name"],
                    xml=fetch(columns["record"]),
                )
                spec = {**spec, "columns": record}
            return Patch(**spec)

        return cls(
            patches={path: patch(p) for path, p in data.get("patches", {}).items()},
            not_used=set(data.get("notUsed", {}).get("fields", [])),
        )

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
        element.record = patch.columns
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
            if patch.columns is not None and element.decoder is None:
                raise ValueError(f"{path}: a columns patch on what is not a DataArray")
            element.read_id = patch.id
        return element

    def check(self) -> None:
        """Raise when a patch or `notUsed` field matched no field."""
        stale = sorted((set(self.patches) | self.not_used) - self.matched)
        if stale:
            raise ValueError(f"Curation matches no field: {', '.join(stale)}")

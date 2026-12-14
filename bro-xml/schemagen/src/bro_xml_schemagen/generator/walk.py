"""Walk: an XSD element → a neutral element tree. Knows XSD, not BRO or GML.

xmlschema resolves the XSD itself (imports, groups, extension and restriction,
substitution groups); the walk only flattens its content models into `Element`s.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from xmlschema.validators import XsdAnyElement, XsdElement, XsdGroup

if TYPE_CHECKING:
    from .rules.columns import Record

XSD = "http://www.w3.org/2001/XMLSchema"


@dataclass
class Attribute:
    name: str
    namespace: str | None
    fixed: str | None
    required: bool


@dataclass
class Element:
    """One XSD element as it can occur in a document."""

    name: str
    namespace: str
    min_occurs: int
    max_occurs: int | None
    nillable: bool = False
    global_: bool = False
    """A global element, which the content model includes by `ref`."""
    type_name: str | None = None
    """The element's type, in Clark notation (`{uri}local`); None when anonymous."""
    type_ancestry: tuple[str, ...] = ()
    """The named types the element's type derives from, nearest first, itself included."""
    simple: str | None = None
    """For simple content: the nearest built-in XSD type (`decimal`, `date`, ...)."""
    enumeration: tuple[str, ...] = ()
    union: tuple[str, ...] = ()
    """For a union simple type: the built-in XSD types of its members."""
    attributes: dict[str, Attribute] = field(default_factory=dict)
    """Keyed by Clark name."""
    children: list[Element] = field(default_factory=list)
    choice: bool = False
    """The children are alternatives: at most one of them occurs."""
    wildcard: bool = False
    """The content allows any element (`xs:any`)."""
    abstract: bool = False
    """The head of a substitution group, which never occurs itself: `members()` walks
    the elements that may stand in for it."""
    members: Callable[[], list[Element]] | None = field(
        default=None, repr=False, compare=False
    )
    recursive: bool = False
    """The element's type is already being walked above it, so its content is not walked again."""
    documentation: str | None = None

    # Set by the idiom rules; the walk leaves them empty.
    decode: str | None = None
    """Read this element as a leaf with this `bro:decode`."""
    step: str = ""
    """Appended to the element's own XPath step (`/gml:TimeInstant`, `/@xlink:href`)."""
    keywords: dict = field(default_factory=dict)
    """Extra `bro:` keywords for the element's schema (`bro:unit`, ...); `bro:domain`
    becomes the `const` codeSpace of a code.
    XPaths in them, like `step`, name elements in Clark notation; emit qualifies them."""
    defs: dict = field(default_factory=dict)
    """`$defs` the element's schema refers to."""
    decoder: dict | None = None
    """Read the element with this `bro:decoder`, from its parent node."""

    # Set by the supplement.
    record: Record | None = None
    """The SWE record of a DataArray (a CSV block): its columns."""
    read_id: bool = False
    """Read the element's `gml:id` into an `id` field."""

    @property
    def clark(self) -> str:
        return f"{{{self.namespace}}}{self.name}"

    @property
    def repeats(self) -> bool:
        return self.max_occurs is None or self.max_occurs > 1


def walk(xsd_element: XsdElement) -> Element:
    """The element tree under one global XSD element."""
    return _element(xsd_element, 1, 1, ())


def _element(
    xsd_element: XsdElement, min_occurs: int, max_occurs: int | None, path: tuple
) -> Element:
    xsd_type = xsd_element.type
    element = Element(
        name=xsd_element.local_name,
        namespace=xsd_element.target_namespace,
        min_occurs=min_occurs,
        max_occurs=max_occurs,
        nillable=bool(xsd_element.nillable),
        global_=xsd_element.ref is not None or xsd_element.is_global(),
        type_name=xsd_type.name,
        type_ancestry=_ancestry(xsd_type),
        documentation=_documentation(xsd_element),
    )
    if xsd_type.is_complex():
        element.attributes = {
            name: Attribute(
                name=attribute.local_name,
                namespace=attribute.target_namespace or None,
                fixed=attribute.fixed,
                required=attribute.use == "required",
            )
            for name, attribute in xsd_type.attributes.items()
            if name is not None and hasattr(attribute, "use")
        }
    simple = (
        xsd_type
        if xsd_type.is_simple()
        else (xsd_type.content if xsd_type.has_simple_content() else None)
    )
    if simple is not None:
        element.simple, element.enumeration, element.union = _simple(simple)
        return element
    if xsd_element.abstract:
        # Walked only when a rule asks: `gml:AbstractFeature` alone stands for every feature type.
        element.abstract = True
        element.members = lambda: [
            _element(member, 1, 1, path) for member in _substitutes(xsd_element)
        ]
        return element
    if xsd_type.name is not None and xsd_type.name in path:
        element.recursive = True
        return element
    content = xsd_type.content
    if isinstance(content, XsdGroup):
        element.choice = _model(content) == "choice"
        element.children, element.wildcard = _group(
            content, path + ((xsd_type.name,) if xsd_type.name else ())
        )
    return element


def _group(group: XsdGroup, path: tuple) -> tuple[list[Element], bool]:
    """A content model's elements, flattened, with occurs that combine the groups' own."""
    children: list[Element] = []
    wildcard = False
    optional = group.model == "choice" and len(group) > 1
    for item in group:
        if isinstance(item, XsdGroup):
            nested, nested_wildcard = _group(item, path)
            for child in nested:
                child.min_occurs *= 0 if optional else item.min_occurs
                if item.max_occurs is None or item.max_occurs > 1:
                    child.max_occurs = None
            children.extend(nested)
            wildcard = wildcard or nested_wildcard
        elif isinstance(item, XsdAnyElement) and not isinstance(item, XsdElement):
            wildcard = True
        else:
            children.append(
                _element(
                    item, 0 if optional else item.min_occurs, item.max_occurs, path
                )
            )
    if group.max_occurs is None or group.max_occurs > 1:
        for child in children:
            child.max_occurs = None
    return children, wildcard


def _model(group: XsdGroup) -> str:
    """The group's model, looking through groups that hold one other group and
    nothing else: extending a type wraps its content in a sequence, so a type that
    extends a choice (BRO's partial date, with a `nilReason` added) is still a choice.
    A group that repeats is not looked through."""
    while (
        len(group) == 1
        and isinstance(group[0], XsdGroup)
        and group[0].max_occurs is not None
        and group[0].max_occurs <= 1
    ):
        group = group[0]
    return group.model


def _substitutes(head: XsdElement) -> list[XsdElement]:
    """The concrete elements that may stand in for an abstract head, by name: the XSD
    gives them no order."""
    out = []
    for member in sorted(
        head.maps.substitution_groups.get(head.name, ()), key=lambda m: m.name
    ):
        if member.abstract:
            out.extend(_substitutes(member))
        else:
            out.append(member)
    return out


def _ancestry(xsd_type) -> tuple[str, ...]:
    names = []
    while xsd_type is not None:
        if xsd_type.name:
            names.append(xsd_type.name)
        base = getattr(xsd_type, "base_type", None)
        xsd_type = None if base is xsd_type else base
    return tuple(names)


def _builtin(simple_type) -> str:
    """The nearest built-in XSD type a simple type derives from (local name)."""
    for name in _ancestry(simple_type):
        if name.startswith(f"{{{XSD}}}"):
            return name.removeprefix(f"{{{XSD}}}")
    primitive = getattr(simple_type, "primitive_type", None)
    return (
        primitive.local_name
        if primitive is not None and primitive.local_name
        else "string"
    )


def _simple(simple_type) -> tuple[str, tuple[str, ...], tuple[str, ...]]:
    members = getattr(simple_type, "member_types", None)
    if members:
        union = tuple(
            member for m in members for member in (_simple(m)[2] or (_builtin(m),))
        )
        return "union", (), union
    enumeration = tuple(str(value) for value in (simple_type.enumeration or ()))
    return _builtin(simple_type), enumeration, ()


def _documentation(xsd_element: XsdElement) -> str | None:
    """The element's own documentation, else that of the global element it refers to."""
    for declaration in (xsd_element, xsd_element.ref):
        annotation = declaration.annotation if declaration is not None else None
        if annotation is not None and annotation.documentation:
            text = "\n".join(d.text or "" for d in annotation.documentation).strip()
            if text:
                return text
    return None

"""C# parsing on top of tree-sitter.

The output is deliberately shallow: PatchImpact needs *declarations* and
*identifier usage*, not a full semantic model. That keeps the analysis fast
(NFR-1) while still giving real AST data instead of regex guesses.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from tree_sitter import Language, Node, Parser

import tree_sitter_c_sharp

_LANGUAGE = Language(tree_sitter_c_sharp.language())

TYPE_DECLARATIONS = {
    "class_declaration": "class",
    "struct_declaration": "struct",
    "interface_declaration": "interface",
    "record_declaration": "record",
    "record_struct_declaration": "record",
    "enum_declaration": "enum",
}

TEST_ATTRIBUTES = {"Test", "UnityTest", "TestCase", "TestCaseSource", "UnitySetUp"}
SETUP_ATTRIBUTES = {"SetUp", "OneTimeSetUp", "UnitySetUp"}
TEARDOWN_ATTRIBUTES = {"TearDown", "OneTimeTearDown", "UnityTearDown"}


@lru_cache(maxsize=4)
def _parser() -> Parser:
    return Parser(_LANGUAGE)


@dataclass
class CSField:
    name: str
    type: str
    attributes: list[str] = field(default_factory=list)
    is_serialized: bool = False
    line: int = 0


@dataclass
class CSMethod:
    name: str
    attributes: list[str] = field(default_factory=list)
    identifiers: set[str] = field(default_factory=set)
    line: int = 0
    is_test: bool = False
    is_setup: bool = False
    is_teardown: bool = False


@dataclass
class CSType:
    name: str
    kind: str
    namespace: str
    path: str
    bases: list[str] = field(default_factory=list)
    attributes: list[str] = field(default_factory=list)
    fields: list[CSField] = field(default_factory=list)
    methods: list[CSMethod] = field(default_factory=list)
    identifiers: set[str] = field(default_factory=set)
    usings: list[str] = field(default_factory=list)
    line: int = 0
    is_partial: bool = False
    is_abstract: bool = False

    @property
    def full_name(self) -> str:
        return f"{self.namespace}.{self.name}" if self.namespace else self.name

    @property
    def serialized_fields(self) -> list[CSField]:
        return [f for f in self.fields if f.is_serialized]

    @property
    def test_methods(self) -> list[CSMethod]:
        return [m for m in self.methods if m.is_test]


@dataclass
class CSFile:
    path: str
    namespace: str = ""
    usings: list[str] = field(default_factory=list)
    types: list[CSType] = field(default_factory=list)
    has_error: bool = False


# --------------------------------------------------------------------------- #
# helpers
# --------------------------------------------------------------------------- #

def _text(node: Node) -> str:
    return node.text.decode("utf-8", errors="replace") if node.text else ""


def _declared_name(node: Node) -> Node | None:
    try:
        return node.child_by_field_name("name")
    except Exception:  # pragma: no cover - very old bindings
        return None


def _attribute_names(node: Node) -> list[str]:
    names: list[str] = []
    for child in node.children:
        if child.type != "attribute_list":
            continue
        for attr in child.children:
            if attr.type != "attribute":
                continue
            name_node = attr.child_by_field_name("name")
            if name_node is None:
                for sub in attr.children:
                    if sub.type in {"identifier", "qualified_name", "generic_name"}:
                        name_node = sub
                        break
            if name_node is not None:
                names.append(_text(name_node).split(".")[-1])
    return names


def _namespace_of(node: Node) -> str:
    parts: list[str] = []
    current = node.parent
    while current is not None:
        if current.type == "namespace_declaration":
            name_node = current.child_by_field_name("name")
            if name_node is not None:
                parts.append(_text(name_node))
        current = current.parent
    return ".".join(reversed(parts))


def _is_declaration_name(node: Node) -> bool:
    parent = node.parent
    if parent is None:
        return False
    name = _declared_name(parent)
    return name is not None and name.id == node.id


def _collect_identifiers(root: Node, skip_using: bool = True) -> set[str]:
    """All identifier texts used in an expression/type position under `root`."""
    found: set[str] = set()
    stack = [root]
    while stack:
        node = stack.pop()
        if node.type == "using_directive" and skip_using:
            continue
        if node.type == "identifier":
            if not _is_declaration_name(node):
                found.add(_text(node))
            continue
        stack.extend(node.children)
    return found


def _type_references(node: Node) -> set[str]:
    """Identifiers appearing inside type positions (field/property/parameter types)."""
    found: set[str] = set()
    stack = [node]
    while stack:
        current = stack.pop()
        if current.type in {"identifier", "generic_name", "qualified_name"}:
            for ident in _collect_identifiers(current):
                found.add(ident)
            continue
        stack.extend(current.children)
    return found


def _field_from_declaration(node: Node) -> list[CSField]:
    attributes = _attribute_names(node)
    is_serialized = any(a in {"SerializeField", "SerializeReference"} for a in attributes)
    fields: list[CSField] = []
    for child in node.children:
        if child.type != "variable_declaration":
            continue
        type_node = child.child_by_field_name("type")
        type_text = _text(type_node) if type_node is not None else ""
        for declarator in child.children:
            if declarator.type != "variable_declarator":
                continue
            name_node = declarator.child_by_field_name("name")
            if name_node is None:
                continue
            name = _text(name_node)
            fields.append(CSField(
                name=name,
                type=type_text,
                attributes=list(attributes),
                is_serialized=is_serialized or _is_public(node),
                line=node.start_point[0] + 1,
            ))
    return fields


def _is_public(node: Node) -> bool:
    for child in node.children:
        if child.type == "modifier" and _text(child) == "public":
            return True
        if child.type == "modifier" and _text(child) in {"private", "protected", "internal"}:
            return False
    return False


def _method_from_declaration(node: Node) -> CSMethod | None:
    name_node = node.child_by_field_name("name")
    if name_node is None:
        return None
    attributes = _attribute_names(node)
    body_identifiers = _collect_identifiers(node)
    return CSMethod(
        name=_text(name_node),
        attributes=attributes,
        identifiers=body_identifiers,
        line=node.start_point[0] + 1,
        is_test=bool(set(attributes) & TEST_ATTRIBUTES),
        is_setup=bool(set(attributes) & SETUP_ATTRIBUTES),
        is_teardown=bool(set(attributes) & TEARDOWN_ATTRIBUTES),
    )


def _bases_of(node: Node) -> list[str]:
    bases: list[str] = []
    for child in node.children:
        if child.type != "base_list":
            continue
        for part in child.children:
            if part.type in {"identifier", "qualified_name", "generic_name"}:
                bases.append(_text(part))
    return bases


def _type_from_declaration(node: Node, path: str, usings: list[str]) -> CSType | None:
    name_node = node.child_by_field_name("name")
    if name_node is None:
        return None
    modifiers = {_text(c) for c in node.children if c.type == "modifier"}
    cstype = CSType(
        name=_text(name_node),
        kind=TYPE_DECLARATIONS[node.type],
        namespace=_namespace_of(node),
        path=path,
        bases=_bases_of(node),
        attributes=_attribute_names(node),
        usings=list(usings),
        line=node.start_point[0] + 1,
        is_partial="partial" in modifiers,
        is_abstract="abstract" in modifiers or "static" in modifiers,
    )
    body = node.child_by_field_name("body")
    if body is not None:
        for child in body.children:
            if child.type == "field_declaration":
                cstype.fields.extend(_field_from_declaration(child))
            elif child.type == "method_declaration":
                method = _method_from_declaration(child)
                if method is not None:
                    cstype.methods.append(method)
            elif child.type in TYPE_DECLARATIONS:
                nested = _type_from_declaration(child, path, usings)
                if nested is not None:
                    cstype.fields.append(CSField(name=f"<nested:{nested.name}>", type=nested.name))
    # Identifiers used anywhere in the type (fields, methods, base list...).
    cstype.identifiers = _collect_identifiers(node)
    cstype.identifiers.discard(cstype.name)
    return cstype


def _walk_types(root: Node, path: str, usings: list[str], out: list[CSType]) -> None:
    stack = [root]
    while stack:
        node = stack.pop()
        if node.type in TYPE_DECLARATIONS:
            parsed = _type_from_declaration(node, path, usings)
            if parsed is not None:
                out.append(parsed)
        stack.extend(reversed(node.children))


# --------------------------------------------------------------------------- #
# public API
# --------------------------------------------------------------------------- #

def parse_csharp(path: str, source: str | bytes) -> CSFile:
    """Parse one C# file. Never raises: tree-sitter is error tolerant."""
    data = source.encode("utf-8") if isinstance(source, str) else source
    tree = _parser().parse(data)
    root = tree.root_node

    usings: list[str] = []
    for child in root.children:
        if child.type == "using_directive":
            name = child.child_by_field_name("name")
            text = _text(name) if name is not None else ""
            if not text:
                text = _text(child).replace("using", "").replace(";", "").strip()
                if text.startswith("static "):
                    text = text[len("static "):]
            usings.append(text.split("=")[-1].strip())

    types: list[CSType] = []
    _walk_types(root, path, usings, types)
    namespace = types[0].namespace if types else ""
    return CSFile(path=path, namespace=namespace, usings=usings, types=types, has_error=root.has_error)


def parse_csharp_file(path: Path, repo_root: Path) -> CSFile:
    rel = path.relative_to(repo_root).as_posix()
    try:
        source = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return CSFile(path=rel)
    return parse_csharp(rel, source)

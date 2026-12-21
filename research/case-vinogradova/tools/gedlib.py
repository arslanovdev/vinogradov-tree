"""Minimal GEDCOM 5.5.1 reader for the case importer (CONC/CONT aware)."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

LINE = re.compile(r"^(\d+) (?:(@[^@]+@) )?(\S+)(?: (.*))?$")


@dataclass
class Node:
    level: int
    tag: str
    value: str = ""
    xref: str = ""
    children: list["Node"] = field(default_factory=list)

    def first(self, tag: str) -> "Node | None":
        return next((c for c in self.children if c.tag == tag), None)

    def all(self, tag: str) -> list["Node"]:
        return [c for c in self.children if c.tag == tag]

    def val(self, tag: str) -> str:
        node = self.first(tag)
        return node.value if node else ""


def parse(path: Path) -> dict[str, Node]:
    records: dict[str, Node] = {}
    stack: list[Node] = []
    for raw in path.read_text(encoding="utf-8-sig").splitlines():
        match = LINE.match(raw.rstrip("\r"))
        if not match:
            continue
        level, xref, tag, value = int(match[1]), match[2] or "", match[3], match[4] or ""
        if tag in ("CONC", "CONT") and stack:
            parent = stack[level - 1]
            parent.value += ("\n" if tag == "CONT" else "") + value
            continue
        node = Node(level, tag, value, xref)
        del stack[level:]
        if level == 0:
            records[xref or tag] = node
        else:
            stack[level - 1].children.append(node)
        stack.append(node)
    return records

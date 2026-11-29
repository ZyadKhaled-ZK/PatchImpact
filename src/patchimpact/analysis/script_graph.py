"""Script/asset dependency graph and transitive impact closure (FR-8, FR-12).

Edges always mean **"src depends on dst"**. Impact flows the other way, so the
closure walks the *reverse* adjacency: if `CombatResolver` depends on
`DamageCalculator`, then changing `DamageCalculator` affects `CombatResolver`.
Keeping a single, consistent direction is what makes the reasons readable.
"""

from __future__ import annotations

from collections import defaultdict, deque
from dataclasses import dataclass, field
from pathlib import Path

from ..models import GraphEdge, GraphNode
from ..unity.csharp import CSType
from .index import ProjectIndex, node_id

MAX_IDENTIFIER_EDGES = 400


@dataclass
class ClosureResult:
    node_id: str
    confidence: float
    depth: int
    path: list[GraphEdge] = field(default_factory=list)


class ScriptGraph:
    def __init__(self, index: ProjectIndex) -> None:
        self.index = index
        self.nodes: dict[str, GraphNode] = {}
        self.edges: list[GraphEdge] = []
        self.depends_on: dict[str, list[GraphEdge]] = defaultdict(list)   # src -> deps
        self.dependents: dict[str, list[GraphEdge]] = defaultdict(list)   # dst -> users
        self._build()

    # ------------------------------------------------------------------ #
    # construction
    # ------------------------------------------------------------------ #
    def _add_node(self, node: GraphNode) -> None:
        self.nodes.setdefault(node.id, node)

    def _add_edge(self, src: str, dst: str, relation: str, weight: float, detail: str) -> None:
        if src == dst or src not in self.nodes or dst not in self.nodes:
            return
        edge = GraphEdge(src=src, dst=dst, relation=relation, weight=weight, detail=detail)
        self.edges.append(edge)
        self.depends_on[src].append(edge)
        self.dependents[dst].append(edge)

    def _build(self) -> None:
        index = self.index

        for path, csfile in index.scripts.items():
            type_name = csfile.types[0].name if csfile.types else Path(path).stem
            self._add_node(GraphNode(
                id=node_id("script", path), kind="script", name=type_name, path=path,
                guid=index.asset_to_guid.get(path), assembly=index.assembly_for(path),
            ))

        for path, asset in index.assets.items():
            self._add_node(GraphNode(
                id=node_id(asset.kind, path), kind=asset.kind, name=asset.root_name,
                path=path, guid=index.asset_to_guid.get(path),
            ))

        for asm in index.asmdefs.values():
            self._add_node(GraphNode(
                id=node_id("asmdef", asm.path), kind="asmdef", name=asm.name,
                path=asm.path, guid=index.asset_to_guid.get(asm.path),
            ))

        # A prefab/scene depends on every script it serializes (GUID reference).
        for asset_path, scripts in sorted(index.asset_scripts.items()):
            asset = index.assets.get(asset_path)
            if asset is None:
                continue
            asset_node = node_id(asset.kind, asset_path)
            for script_path in sorted(scripts):
                script_node = node_id("script", script_path)
                script_name = self._script_name(script_path)
                self._add_edge(
                    asset_node, script_node, "asset_ref", 0.95,
                    f"{asset.root_name} بيسلسل {script_name} (GUID)",
                )

        # Nested prefabs.
        for asset_path, asset in sorted(index.assets.items()):
            if asset.kind != "prefab":
                continue
            for guid in asset.prefab_guids:
                target = index.guid_to_asset.get(guid)
                if not target:
                    continue
                target_asset = index.assets.get(target)
                if target_asset is None:
                    continue
                self._add_edge(
                    node_id("prefab", asset_path), node_id("prefab", target),
                    "prefab_nested", 0.8,
                    f"{asset.root_name} بيحتوي Prefab فرعي {target_asset.root_name}",
                )

        # Script -> script dependencies.
        for path, cstype in sorted(self._script_types().items()):
            src = node_id("script", path)
            for base in cstype.bases:
                target = index.types.get(base.split("<")[0].split(".")[-1])
                if target is not None and target.path != path:
                    self._add_edge(
                        src, node_id("script", target.path), "inherits", 0.9,
                        f"{cstype.name} بيورث {target.name}",
                    )
            count = 0
            for ident in sorted(cstype.identifiers):
                if count >= MAX_IDENTIFIER_EDGES:
                    break
                target = index.types.get(ident)
                if target is None or target.path == path:
                    continue
                self._add_edge(
                    src, node_id("script", target.path), "uses", 0.85,
                    f"{cstype.name} بيستخدم {target.name}",
                )
                count += 1
            for using in cstype.usings:
                for target in index.types_by_full.values():
                    if target.namespace == using and target.path != path:
                        self._add_edge(
                            src, node_id("script", target.path), "namespace_use", 0.55,
                            f"{cstype.name} في نفس namespace {using}",
                        )

        # A script depends on the assembly that owns it; changing the asmdef
        # therefore reaches every script inside it.
        for asm in index.asmdefs.values():
            asm_node = node_id("asmdef", asm.path)
            for script_path in sorted(index.scripts_in_assembly(asm.name)):
                self._add_edge(
                    node_id("script", script_path), asm_node, "member_of", 1.0,
                    f"{self._script_name(script_path)} عضو في {asm.name}",
                )
            for reference in asm.references:
                target_asm = self._resolve_asmdef_reference(reference)
                if target_asm is None:
                    continue
                self._add_edge(
                    asm_node, node_id("asmdef", target_asm.path), "asmdef_ref", 0.7,
                    f"{asm.name} بيعتمد على {target_asm.name}",
                )

        for edges in self.depends_on.values():
            edges.sort(key=lambda e: (e.dst, e.relation))
        for edges in self.dependents.values():
            edges.sort(key=lambda e: (e.src, e.relation))

    # ------------------------------------------------------------------ #
    # queries
    # ------------------------------------------------------------------ #
    def _script_types(self) -> dict[str, CSType]:
        out: dict[str, CSType] = {}
        for path, csfile in self.index.scripts.items():
            if csfile.types:
                out[path] = csfile.types[0]
        return out

    def _script_name(self, path: str) -> str:
        cstype = self.index.cstype_for_path(path)
        return cstype.name if cstype else Path(path).stem

    def _resolve_asmdef_reference(self, reference: str):
        if reference.startswith("GUID:"):
            asset = self.index.guid_to_asset.get(reference[5:].lower())
            if not asset:
                return None
            for asm in self.index.asmdefs.values():
                if asm.path == asset:
                    return asm
            return None
        return self.index.asmdefs.get(reference)

    def dependencies(self, nid: str) -> list[GraphEdge]:
        return self.depends_on.get(nid, [])

    def closure(self, seeds: dict[str, float], max_depth: int) -> dict[str, ClosureResult]:
        """Everything that *depends* on the seeds, up to `max_depth` hops."""
        results: dict[str, ClosureResult] = {}
        queue: deque[str] = deque()
        for nid, confidence in seeds.items():
            results[nid] = ClosureResult(nid, confidence, 0, [])
            queue.append(nid)

        while queue:
            current = queue.popleft()
            info = results[current]
            if info.depth >= max_depth:
                continue
            for edge in self.dependents.get(current, []):
                candidate = round(info.confidence * edge.weight, 4)
                existing = results.get(edge.src)
                if existing is None or candidate > existing.confidence + 1e-9:
                    results[edge.src] = ClosureResult(
                        edge.src, candidate, info.depth + 1, info.path + [edge]
                    )
                    queue.append(edge.src)
        return results

    def node(self, nid: str) -> GraphNode | None:
        return self.nodes.get(nid)

    def to_dict(self) -> dict:
        return {"nodes": list(self.nodes.values()), "edges": self.edges}

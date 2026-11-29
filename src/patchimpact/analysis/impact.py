"""Change impact analysis: seeds -> transitive closure -> scored impact items (FR-8..FR-13)."""

from __future__ import annotations

from dataclasses import dataclass, field

from ..config import Config
from ..models import ChangedFile, FallbackDecision, ImpactItem
from ..unity.serialization import SerializationIssue
from .index import ProjectIndex, node_id
from .script_graph import ClosureResult, ScriptGraph

MIN_REPORTED_CONFIDENCE = 0.15


@dataclass
class ImpactAnalysis:
    items: list[ImpactItem] = field(default_factory=list)
    fallback: FallbackDecision = field(default_factory=FallbackDecision)
    warnings: list[str] = field(default_factory=list)
    serialization: list[SerializationIssue] = field(default_factory=list)
    seeds: dict[str, float] = field(default_factory=dict)

    def by_node(self) -> dict[str, ImpactItem]:
        return {item.node_id: item for item in self.items}

    def impacted_scripts(self) -> set[str]:
        return {item.path for item in self.items if item.kind == "script"}


def analyze_impact(
    changed: list[ChangedFile],
    index: ProjectIndex,
    graph: ScriptGraph,
    cfg: Config,
) -> ImpactAnalysis:
    result = ImpactAnalysis()
    seeds: dict[str, float] = {}
    extra_reasons: dict[str, list[str]] = {}

    def trigger(rule: str, reason: str) -> None:
        if not result.fallback.triggered:
            result.fallback = FallbackDecision(triggered=True, reason=reason, rule=rule)

    for change in changed:
        if change.ignored:
            continue
        path = change.asset_path
        kind = change.kind

        if cfg.analysis.is_global(change.path):
            trigger("global_change", f"تغيير في ملف عام (`{change.path}`) بيأثر على المشروع كله")
            continue

        if kind == "asmdef":
            trigger("asmdef_change", f"تغيير في Assembly Definition (`{change.path}`) بيغيّر حدود الوحدات")
            if change.status != "deleted":
                seeds[node_id("asmdef", path)] = 1.0
            continue

        if kind == "settings":
            trigger("settings_change", f"تغيير في إعدادات المشروع (`{change.path}`)")
            continue

        if kind == "script":
            if change.status == "deleted":
                users = index.assets_using_script(path) | index.assets_using_script(
                    change.old_path or ""
                )
                if users:
                    trigger(
                        "deleted_script_referenced",
                        f"السكريبت `{path}` اتحذف ولسه فيه أصول بتشاور عليه: "
                        + ", ".join(sorted(users)[:3]),
                    )
                else:
                    result.warnings.append(f"سكريبت محذوف بدون مراجع: {path}")
                continue
            seeds[node_id("script", path)] = 1.0
            csfile = index.scripts.get(path)
            if csfile is not None and csfile.has_error:
                trigger("parse_error", f"الـ parser فشل في قراءة `{path}` فمش ممكن نضمن التحليل")
            continue

        if kind in {"prefab", "scene", "asset"}:
            if change.status == "deleted":
                continue
            node = node_id(kind, path)
            if graph.node(node) is None:
                result.warnings.append(f"أصل غير معروف في الـ graph: {path}")
                continue
            seeds[node] = 1.0
            # Editing serialized data affects the components on the asset, and
            # (heuristic, 0.65) their direct collaborators, whose inputs changed.
            for script_path in sorted(index.asset_scripts.get(path, ())):
                script_node = node_id("script", script_path)
                if graph.node(script_node) is None:
                    continue
                seeds[script_node] = max(seeds.get(script_node, 0.0), 0.95)
                script_name = graph.node(script_node).name
                for edge in graph.dependencies(script_node):
                    if edge.relation not in {"uses", "inherits"} or not edge.dst.startswith("script:"):
                        continue
                    seeds.setdefault(edge.dst, 0.65)
                    extra_reasons.setdefault(edge.dst, []).append(
                        f"بيانات `{script_name}` على الأصل `{path}` اتغيّرت، "
                        f"و`{script_name}` بيعتمد على العنصر ده"
                    )
            issues = index.serialization_issues(path)
            for issue in issues:
                result.serialization.append(issue)
                script_node = node_id("script", issue.script_path)
                if graph.node(script_node) is not None:
                    seeds[script_node] = max(seeds.get(script_node, 0.0), 0.95)
                    extra_reasons.setdefault(script_node, []).append(issue.description_ar)
            continue

        if kind == "other":
            continue

    closure: dict[str, ClosureResult] = graph.closure(seeds, cfg.analysis.max_depth)
    items: list[ImpactItem] = []
    for nid, info in closure.items():
        node = graph.node(nid)
        if node is None or info.confidence < MIN_REPORTED_CONFIDENCE:
            continue
        reasons: list[str] = []
        if info.depth == 0:
            reasons.append(f"ملف متغيّر مباشرة: `{node.path}`")
        else:
            chain = " · ".join(edge.detail for edge in info.path)
            reasons.append(f"متأثر على مسافة {info.depth}: {chain}")
        reasons.extend(extra_reasons.get(nid, []))
        items.append(ImpactItem(
            node_id=nid,
            kind=node.kind,
            name=node.name,
            path=node.path,
            depth=info.depth,
            score=round(info.confidence, 4),
            confidence=round(info.confidence, 4),
            reasons=reasons,
            via=[edge.relation for edge in info.path],
        ))

    items.sort(key=lambda i: (-i.score, i.depth, i.kind, i.path))
    result.items = items
    result.seeds = seeds
    return result

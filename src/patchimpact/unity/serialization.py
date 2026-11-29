"""Detect broken serialized-field contracts between a Prefab/Scene and its C# script.

This is the Unity-specific check behind scenario S2: renaming a `[SerializeField]`
in C# (or a key in the prefab YAML) silently drops data at load time. Unity only
warns in the inspector, so PatchImpact surfaces it as a high-confidence impact.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from .assets import AssetObject, UnityAsset
from .csharp import CSType


@dataclass
class SerializationIssue:
    asset_path: str
    script_path: str
    object_name: str
    kind: str            # orphan_field | missing_field
    field_name: str

    @property
    def description_ar(self) -> str:
        if self.kind == "orphan_field":
            return (
                f"الحقل `{self.field_name}` موجود في الأصل لكنه مش موجود في السكريبت "
                f"`{self.script_path}` (احتمال تغيير اسم الحقل → فقدان بيانات)"
            )
        return (
            f"الحقل `{self.field_name}` معرّف في السكريبت `{self.script_path}` "
            f"لكنه ناقص من الأصل `{self.asset_path}` (هياخد القيمة الافتراضية)"
        )


def _script_field_names(cstype: CSType) -> set[str]:
    names = {f.name for f in cstype.fields if not f.name.startswith("<nested:")}
    return names


def check_object(
    asset_path: str,
    obj: AssetObject,
    script_path: str,
    cstype: CSType,
) -> list[SerializationIssue]:
    issues: list[SerializationIssue] = []
    if obj.type_name != "MonoBehaviour":
        return issues
    declared = _script_field_names(cstype)
    present = set(obj.user_fields)
    for name in sorted(present - declared):
        issues.append(SerializationIssue(asset_path, script_path, obj.name or "?", "orphan_field", name))
    for name in sorted(declared - present):
        issues.append(SerializationIssue(asset_path, script_path, obj.name or "?", "missing_field", name))
    return issues


def check_asset(
    asset: UnityAsset,
    resolve_script: "Callable[[str], tuple[str, CSType] | None]",
) -> list[SerializationIssue]:
    """`resolve_script` maps a script GUID to (script path, parsed type)."""
    issues: list[SerializationIssue] = []
    for obj in asset.objects:
        if not obj.script_guid:
            continue
        resolved = resolve_script(obj.script_guid)
        if resolved is None:
            continue
        script_path, cstype = resolved
        issues.extend(check_object(asset.path, obj, script_path, cstype))
    return issues

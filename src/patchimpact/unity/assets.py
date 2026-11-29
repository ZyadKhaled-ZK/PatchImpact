"""Unity YAML asset parsing (Prefabs, Scenes, .asset) — FR-10.

Unity stores these as YAML documents with `!u!<classID>` tags. A full YAML
loader is unnecessary (and PyYAML chokes on the tags), so we scan documents
line by line, which is both faster and more forgiving on hand-written assets.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

_DOC_HEADER = re.compile(r"^--- !u!(\d+) &(-?\d+)(.*)$")
_TYPE_LINE = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*):\s*$")
_TOP_KEY = re.compile(r"^  ([A-Za-z_][A-Za-z0-9_]*):\s*(.*)$")
_GUID_INLINE = re.compile(r"guid:\s*([0-9a-fA-F]{32})")
_FILEID_INLINE = re.compile(r"fileID:\s*(-?\d+)")

#: Keys Unity itself writes on every component; never treated as user fields.
BUILTIN_KEYS = {
    "m_ObjectHideFlags", "m_CorrespondingSourceObject", "m_PrefabInstance",
    "m_PrefabAsset", "m_GameObject", "m_Enabled", "m_EditorHideFlags",
    "m_Script", "m_Name", "m_EditorClassIdentifier", "m_LocalPosition",
    "m_LocalRotation", "m_LocalScale", "m_Children", "m_Father", "m_RootOrder",
    "m_LocalEulerAnglesHint", "serializedVersion", "m_Component", "m_Layer",
    "m_TagString", "m_Icon", "m_NavMeshLayer", "m_StaticEditorFlags",
    "m_IsActive", "m_SourcePrefab", "m_Modification", "m_TransformParent",
    "m_AddedComponents", "m_AddedGameObjects", "m_RemovedComponents",
    "m_RemovedGameObjects", "m_CorrespondingSourceObject", "m_RootGameObject",
    "m_SceneGUID", "m_Scene", "m_AmbientSkyColor", "m_AmbientEquatorColor",
    "m_AmbientGroundColor", "m_AmbientIntensity", "m_AmbientMode",
    "m_SubtractiveShadowColor", "m_SkyboxMaterial", "m_HaloStrength",
    "m_FlareStrength", "m_FlareFadeSpeed", "m_HaloTexture",
    "m_SpotCookie", "m_DefaultReflectionMode", "m_DefaultReflectionResolution",
    "m_ReflectionBounces", "m_ReflectionIntensity", "m_CustomReflection",
    "m_Sun", "m_IndirectSpecularColor", "m_UseRadianceAmbientProbe",
    "m_OcclusionCullingSettings", "m_RenderSettings", "m_LightmapSettings",
    "m_NavMeshSettings", "m_LightingSettings", "m_SceneRoots",
}


@dataclass
class AssetObject:
    class_id: int
    file_id: str
    type_name: str
    name: str = ""
    script_guid: str | None = None
    source_prefab_guid: str | None = None
    game_object_id: str | None = None
    fields: dict[str, str] = field(default_factory=dict)

    @property
    def user_fields(self) -> dict[str, str]:
        return {k: v for k, v in self.fields.items() if k not in BUILTIN_KEYS}


@dataclass
class UnityAsset:
    path: str
    kind: str                      # prefab | scene | asset
    objects: list[AssetObject] = field(default_factory=list)

    @property
    def script_guids(self) -> set[str]:
        return {o.script_guid for o in self.objects if o.script_guid}

    @property
    def prefab_guids(self) -> set[str]:
        return {o.source_prefab_guid for o in self.objects if o.source_prefab_guid}

    @property
    def names(self) -> set[str]:
        return {o.name for o in self.objects if o.name}

    @property
    def root_name(self) -> str:
        for obj in self.objects:
            if obj.type_name == "GameObject" and obj.name:
                return obj.name
        return Path(self.path).stem


def parse_unity_asset(path: str, text: str, kind: str) -> UnityAsset:
    asset = UnityAsset(path=path, kind=kind)
    current: AssetObject | None = None
    expecting_type = False

    for raw_line in text.splitlines():
        header = _DOC_HEADER.match(raw_line)
        if header:
            current = AssetObject(class_id=int(header.group(1)), file_id=header.group(2), type_name="")
            asset.objects.append(current)
            expecting_type = True
            continue
        if current is None:
            continue
        if expecting_type:
            type_match = _TYPE_LINE.match(raw_line)
            if type_match:
                current.type_name = type_match.group(1)
                expecting_type = False
                continue
            if raw_line.strip() == "":
                continue
        key_match = _TOP_KEY.match(raw_line)
        if not key_match:
            continue
        key, value = key_match.group(1), key_match.group(2).strip()
        current.fields[key] = value
        if key == "m_Name":
            current.name = value.strip("'\"")
        elif key == "m_Script":
            guid = _GUID_INLINE.search(value)
            if guid:
                current.script_guid = guid.group(1).lower()
        elif key == "m_SourcePrefab":
            guid = _GUID_INLINE.search(value)
            if guid:
                current.source_prefab_guid = guid.group(1).lower()
        elif key == "m_GameObject":
            file_id = _FILEID_INLINE.search(value)
            if file_id:
                current.game_object_id = file_id.group(1)
    return asset


def parse_unity_asset_file(path: Path, repo_root: Path) -> UnityAsset:
    rel = path.relative_to(repo_root).as_posix()
    kind = {"prefab": "prefab", "unity": "scene"}.get(path.suffix.lstrip("."), "asset")
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return UnityAsset(path=rel, kind=kind)
    return parse_unity_asset(rel, text, kind)

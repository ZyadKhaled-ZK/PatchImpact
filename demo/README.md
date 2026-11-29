# PatchImpact Demo — Unity 2D mini game

A deliberately small Unity project used to prove the analysis end to end.

## Layout

| Path | Purpose |
|---|---|
| `Assets/Scripts/Core` | Pure C# domain model (no `UnityEngine`) — compiles in the shim runner too |
| `Assets/Scripts/Gameplay` | Combat / AI / loot logic |
| `Assets/Scripts/Unity` | Thin `MonoBehaviour` wrappers (excluded from the shim) |
| `Assets/Tests/EditMode` | 27 NUnit tests |
| `Assets/Prefabs` | `Player`, `Enemy`, `HUD` — each serializes one script via GUID |
| `Assets/Scenes/Main.unity` | One root `GameObject` with `GameBootstrap` |

## Why the split?

Unity's test runner cannot execute without a licensed editor, so the domain model
is plain C# and the tests only touch plain C#. `demo/harness` compiles the same
files with a tiny NUnit shim and emits NUnit3 XML, which means the exact same
selection → run → classify pipeline works locally and inside GameCI.

## Regenerating `.meta` files

```bash
python demo/gen_meta.py            # deterministic GUIDs = md5(asset path)
```

Never edit `.meta` files by hand — the scenario patches depend on stable GUIDs.

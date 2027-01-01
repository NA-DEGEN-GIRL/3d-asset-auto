import json
import os
import shutil
from pathlib import Path

from .models import TripoOptions
from .tripo_credentials import key_configured


def root_path():
    return Path(os.environ.get("ASSET_AUTO_ROOT", Path.cwd())).resolve()


def config(root):
    path = root / "asset-system.local.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def resources(root):
    from .resources import load

    return load(root)


def installed_browser():
    """Chrome, Edge or Chromium as the system installed it. The asset tools never install one."""
    names = ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "microsoft-edge", "chrome", "msedge")
    places = [Path(base) / name for base in map(os.environ.get, ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA")) if base
              for name in ("Google/Chrome/Application/chrome.exe", "Microsoft/Edge/Application/msedge.exe")] if os.name == "nt" else [
        Path("/Applications") / f"{name}.app/Contents/MacOS/{name}" for name in ("Google Chrome", "Microsoft Edge", "Chromium")]
    return next((str(path) for path in places if path.is_file()), None) or next(filter(None, map(shutil.which, names)), None)


def executable(root, kind):
    conf = config(root)
    explicit = os.environ.get(f"ASSET_AUTO_{kind.upper()}") or conf.get(kind)
    if explicit:
        path = Path(explicit).expanduser()
        if not path.is_absolute():
            path = root / path
        if path.is_file():
            return str(path.resolve())
        raise FileNotFoundError(f"Configured {kind} does not exist: {path}")
    if kind == "browser":
        found = installed_browser()
        if found:
            return found
        raise FileNotFoundError("No Chrome, Edge or Chromium found. Install one, or name it as \"browser\" in asset-system.local.json")
    windows = os.name == "nt"
    patterns = {
        "blender": "blender.exe" if windows else "blender",
        "trellis": "trellis-cli.exe" if windows else "trellis-cli",
        "godot": "*console.exe" if windows else "Godot*linux*x86_64",
    }
    found = sorted(path for path in (root / ".runtime" / kind).rglob(patterns[kind]) if path.is_file())
    if found:
        return str(found[0])
    value = shutil.which({"trellis": "trellis-cli", "godot": "godot", "blender": "blender"}[kind])
    if value:
        return value
    raise FileNotFoundError(f"{kind} unavailable. Run python scripts/bootstrap.py --only {kind}")


def model_dir(root):
    value = os.environ.get("ASSET_AUTO_MODELS") or config(root).get("models", ".runtime/models")
    path = Path(value).expanduser()
    return (root / path).resolve() if not path.is_absolute() else path.resolve()


def capabilities(root):
    result = {
        "root": str(root),
        "tools": {},
        "providers": {},
        "multiview_generation": False,
        "default_processing_provider": "local",
    }
    for kind in ("blender", "trellis", "godot", "browser"):
        try:
            result["tools"][kind] = {"available": True, "path": executable(root, kind)}
        except FileNotFoundError as error:
            result["tools"][kind] = {"available": False, "reason": str(error)}
    required = [
        "ss_flow",
        "ss_dec",
        "shape_flow_512",
        "shape_flow_1024",
        "shape_dec",
        "tex_flow_512",
        "tex_flow_1024",
        "tex_dec",
        "dinov3",
        "birefnet",
    ]
    missing = [n for n in required if not (model_dir(root) / f"{n}.gguf").is_file()]
    result["providers"]["procedural"] = result["tools"]["blender"]["available"]
    result["providers"]["script"] = result["tools"]["blender"]["available"]
    result["providers"]["trellis"] = (
        result["tools"]["trellis"]["available"] and result["tools"]["blender"]["available"] and not missing
    )
    from .comfy_bridge import capability as bridge_capability

    result["tools"]["comfy_bridge"] = bridge_capability(root)
    result["providers"]["local"] = (
        result["tools"]["comfy_bridge"]["available"] and result["tools"]["blender"]["available"]
    )
    result["default_generation_provider"] = "local"
    credential_present = key_configured(root)
    result["providers"]["tripo"] = result["tools"]["blender"]["available"] and credential_present
    result["tripo"] = {
        "key_configured": credential_present,
        "authentication_verified": False,
        "explicit_selection_required": True,
        "paid": True,
        "model": TripoOptions().model,
        "default_max_credits": TripoOptions().max_credits,
    }
    result["multiview_generation"] = result["providers"]["local"] or result["providers"]["tripo"]
    result["provider_features"] = {
        "local": {"multiview": True, "local": True, "backend": "comfy-bridge",
                  "engines": ["trellis", "pixal3d"], "default_engine": "trellis", "gateway_checked": False},
        "trellis": {"multiview": False, "local": True, "backend": "direct trellis.cpp"},
        "tripo": {"multiview": True, "local": False},
        "script": {"local": True, "backend": "Blender", "command": "blender-build",
                   "methods": ["artwork", "relief", "rule"]},
    }
    # Rigging, part masks and human motion are bridge tasks, like generation.
    bridge = {"available": result["providers"]["local"], "provider": "local", "through": "comfy-bridge",
              "gateway_checked": False}
    tripo_option = {"available": result["providers"]["tripo"], "explicit_selection_required": True}
    blender_available = result["tools"]["blender"]["available"]
    result["rigging"] = bridge | {
        "backend": "skintokens", "local_character_import": blender_available,
        "local_rig_editing": {"available": blender_available, "command": "blender-edit"}, "tripo_option": tripo_option,
    }
    result["animation"] = {
        "available": blender_available, "provider": "local", "presets": ["idle", "walk", "run"],
        "preset_requires": "biped rig and observed bone map or recognized bone names",
        "preset_clips_per_request": 1,
        "preset_behavior": "add or replace one named clip while preserving other clips",
        "preset_method": "procedural inverse kinematics",
        "human_motion": bridge | {"command": "motion", "plan_command": "motion-plan",
                                  "sources": {"video": "GEM-X", "prompt": "Kimodo", "job_id": "an earlier bridge motion job"},
                                  "requires": "existing humanoid rig and observed SOMA bone map"},
        "custom_authoring": {"available": blender_available, "command": "blender-edit",
                             "supports": ["skeletal animation", "rigid object animation", "multiple clips"]},
        "clip_merge": {"available": blender_available, "command": "merge-animations",
                       "requires": "compatible GLB node hierarchy and skin bind pose", "retargeting": False},
        "clip_comparison": {"available": True, "command": "compare-animations", "read_only": True,
                            "requires": "two GLB files and declared intended clip changes",
                            "automatic_visual_approval": False},
        "tripo_option": tripo_option,
    }
    result["blender_authoring"] = {
        "available": blender_available, "provider": "local", "command": "blender-edit",
        "requires": "completed source revision and agent-authored Blender Python script",
        "supports": ["mesh edits", "rig edits", "skin weights", "custom animation"],
        "preserves_source_revision": True, "preserves_animations_by_default": True,
    }
    result["segmentation"] = bridge | {
        "backends": {"named parts": "geosam2", "by shape": "cpu_shape"}, "semantic_review_required": True,
        "requires": "nothing to split by shape; prepare-segment pictures and marked points for named parts",
        "tripo_option": tripo_option,
    }
    result["models"] = {"directory": str(model_dir(root)), "missing": missing}
    result["assessment"] = {"available": True, "motion_available": blender_available, "command": "assess",
                            "requires": "declared usage and exact completed revision",
                            "checks": ["local transform loop closure", "boundary velocity differences",
                                       "declared low-activity limit", "declared root drift"],
                            "critical_frame_selection": True, "default_views": ["front", "right", "back"],
                            "automatic_visual_approval": False}
    from .resources import describe

    result["resources"] = describe(root)
    return result

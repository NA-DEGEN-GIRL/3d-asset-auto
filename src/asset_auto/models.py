from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, JsonValue, model_serializer, model_validator

AssetId = Annotated[str, Field(pattern=r"^[a-z][a-z0-9-]{0,63}$")]
Vec3 = tuple[float, float, float]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class Material(StrictModel):
    color: tuple[float, float, float, float] = (0.5, 0.5, 0.5, 1)
    metallic: float = Field(0, ge=0, le=1)
    roughness: float = Field(0.5, ge=0, le=1)

    @model_validator(mode="after")
    def valid_color(self):
        if any(not 0 <= c <= 1 for c in self.color):
            raise ValueError("Color channels must be between 0 and 1")
        return self


class Part(StrictModel):
    name: str = Field(pattern=r"^[A-Za-z][A-Za-z0-9_.-]{0,63}$")
    primitive: Literal["box", "cylinder", "sphere", "cone"] = "box"
    dimensions: Vec3
    location: Vec3 = (0, 0, 0)
    rotation_degrees: Vec3 = (0, 0, 0)
    material: str
    bevel: float = Field(0, ge=0, le=1)
    segments: int = Field(16, ge=3, le=64)

    @model_validator(mode="after")
    def positive_dimensions(self):
        if min(self.dimensions) <= 0:
            raise ValueError("Part dimensions must be positive")
        return self


class Recipe(StrictModel):
    materials: dict[str, Material]
    parts: list[Part] = Field(min_length=1, max_length=1000)

    @model_validator(mode="after")
    def valid_parts(self):
        names = [p.name for p in self.parts]
        if len(set(names)) != len(names):
            raise ValueError("Part names must be unique")
        if any(p.material not in self.materials for p in self.parts):
            raise ValueError("All part materials must be defined")
        return self


class TripoOptions(StrictModel):
    # H3.5 is Tripo's current flagship; H3.1 costs 10 credits less per standard model.
    model: Literal["v3.5-20261108", "v3.1-20260211"] = "v3.5-20261108"
    max_credits: int = Field(100, gt=0, le=100000)
    # Part-level generation returns editable untextured parts (Tripo requires texture/pbr off);
    # texture it afterwards with the explicit `texture` processing operation.
    generate_parts: bool = False

    @model_serializer(mode="wrap")
    def _omit_default_parts(self, handler):
        # Keep specs recorded before generate_parts byte-identical; the option is stored only when used.
        data = handler(self)
        if not self.generate_parts:
            data.pop("generate_parts", None)
        return data


# Triangle ceilings for sources that Blender has to reduce after the fact (Tripo,
# import, direct trellis.cpp). The names follow comfy-bridge's presets so one request
# means the same intent everywhere, but the counts are higher: the bridge owns its own
# targets for provider: local and reaches them before UV mapping, without tearing.
DETAIL_TRIANGLE_BUDGETS = {
    "preview": 12000, "low": 12000, "medium": 20000, "high": 40000, "max": 120000, "source": 300000,
}


class AssetSpec(StrictModel):
    asset_id: AssetId
    prompt: str = ""
    # "local" generates on the operator's own machines through comfy-bridge.
    # "trellis" is the direct trellis.cpp runtime for hosts without a gateway.
    # "script" records what blender-build made; generate does not accept it.
    provider: Literal["procedural", "local", "trellis", "tripo", "import", "script"] = "local"
    engine: Literal["trellis", "pixal3d"] | None = None
    # Unset means the provider's default: the bridge's own preset, or "high" below.
    detail: Literal["preview", "low", "medium", "high", "max", "source"] | None = None
    recipe: Recipe | None = None
    image: str | None = None
    views: dict[Literal["front", "left", "back", "right"], str] | None = None
    tripo: TripoOptions | None = None
    source: str | None = None
    asset_kind: Literal["static", "character", "animated"] = "static"
    triangle_budget: int | None = Field(None, ge=12, le=1000000)
    target_height: float | None = Field(None, gt=0, le=10000)
    seed: int = Field(42, ge=0, le=2147483647)
    resolution: Literal[512, 1024, 1536] | None = None
    atlas: Literal[512, 1024, 2048, 4096] | None = None
    # Horizontal camera field of view of the reference, for Pixal3D only. Unset uses the bridge's default.
    fov: float | None = Field(None, ge=1, le=170)

    @model_validator(mode="after")
    def required_input(self):
        # Unset for local: the bridge resolves its preset to a triangle target and reports it.
        if self.triangle_budget is None and self.provider != "local":
            self.triangle_budget = DETAIL_TRIANGLE_BUDGETS[self.detail or "high"]
        if self.image and self.provider not in ("local", "trellis", "tripo"):
            raise ValueError("Reference images require the local or trellis provider, or explicit tripo provider")
        if self.tripo is not None and self.provider != "tripo":
            raise ValueError("Tripo options require explicit provider: tripo")
        if self.views is not None:
            if self.provider not in ("local", "tripo"):
                raise ValueError("Multi-view inputs require the local provider, or explicit tripo provider")
            if self.image:
                raise ValueError("Supply one image or named views, not both")
            if "front" not in self.views or len(self.views) < 2 or any(not v.strip() for v in self.views.values()):
                raise ValueError("views requires front and at least one other nonempty view; use image for a single one")
        if self.engine is not None and self.provider != "local":
            raise ValueError("engine selects the local generation model and requires provider: local")
        if self.fov is not None and self.engine != "pixal3d":
            raise ValueError("fov requires engine: pixal3d")
        if self.provider == "local":
            if not self.image and not self.views:
                raise ValueError("local requires a reference image or named views")
            self.engine = self.engine or "trellis"
            # Unset generation options stay unset: the bridge owns its engine defaults.
            if self.engine == "pixal3d" and (self.atlas is not None or self.resolution not in (None, 1024)):
                raise ValueError("pixal3d runs at resolution 1024 and has no atlas option; omit both")
            if self.views and (self.atlas is not None or self.resolution == 1536):
                raise ValueError("Multi-view trellis accepts resolution 512 or 1024 and has no atlas option")
        if self.provider == "trellis":
            self.resolution = self.resolution or 512
            self.atlas = self.atlas or 1024
            if self.resolution == 1536 or self.atlas == 4096:
                raise ValueError("Direct trellis.cpp supports resolution 512/1024 and atlas up to 2048")
        if self.provider == "tripo":
            if self.tripo is None:
                self.tripo = TripoOptions()
            if not self.image and not self.views:
                raise ValueError("Tripo requires one image or named multi-view inputs")
            if self.recipe is not None or self.source is not None:
                raise ValueError("Tripo requests cannot contain procedural recipes or import sources")
        if self.provider == "procedural" and self.recipe is None:
            raise ValueError("procedural requires recipe")
        if self.provider == "trellis" and not self.image:
            raise ValueError("trellis requires a reference image")
        if self.provider == "import" and not self.source:
            raise ValueError("import requires a GLB or .blend source")
        if self.asset_kind != "static" and self.provider != "import":
            raise ValueError("character/animated import requires provider: import; use processing for an existing asset")
        return self


class SegmentationPart(StrictModel):
    name: str = Field(pattern=r"^[A-Za-z][A-Za-z0-9_.-]{0,63}$")
    positive_points: list[tuple[int, int]] = Field(min_length=1, max_length=64)
    negative_points: list[tuple[int, int]] = Field(default_factory=list, max_length=64)

    @model_validator(mode="after")
    def valid_points(self):
        if any(min(point) < 0 for point in self.positive_points + self.negative_points):
            raise ValueError("Segmentation points are nonnegative image pixel coordinates")
        if any(max(point) >= 1024 for point in self.positive_points + self.negative_points):
            raise ValueError("Segmentation points must be inside the 1024 by 1024 context image")
        return self


LOCAL_ANIMATIONS = ("idle", "walk", "run")


class PostprocessRequest(StrictModel):
    asset_id: AssetId
    revision: str = Field(pattern=r"^[a-zA-Z0-9_-]+$")
    operation: Literal["rig", "animate", "segment", "smartsegment", "texture"]
    provider: Literal["local", "tripo"] = "local"
    max_credits: int = Field(100, gt=0, le=100000)
    # Tripo rig choices. Unset: a current biped rig, and for animate whatever the parent rig recorded.
    rig_type: Literal["biped", "quadruped", "hexapod", "octopod", "avian", "serpentine", "aquatic", "others"] | None = None
    rig_model: Literal["v3.0-20260909", "v1.0-20240301"] | None = None
    # Bone naming of a biped rig.
    rig_spec: Literal["tripo", "mixamo", "actorcore", "unity", "unreal", "vrm"] = "tripo"
    rig_forward_axis: Literal["+x", "-x", "+z", "-z"] = "+z"
    # Local presets are idle, walk and run. Tripo's list depends on the rig; the plan checks it.
    animation: str = Field("walk", pattern=r"^[a-z][a-z0-9_-]{0,63}$")
    animate_in_place: bool = True
    segmentation_granularity: Literal["simple", "balanced", "detailed"] = "balanced"
    segmentation_context: str | None = None
    segmentation_view: int = Field(0, ge=0, le=11)
    segmentation_parts: list[SegmentationPart] | None = Field(None, min_length=1, max_length=32)
    bone_map: dict[str, str] | None = None
    triangle_budget: int | None = Field(None, ge=12, le=1000000)
    # Tripo-only options. Defaults are excluded from paid-task fingerprints so older checkpoints resume.
    segmentation_reference: str | None = Field(None, min_length=1, max_length=4096)
    split_by_connectivity: bool = True
    segmentation_mode: Literal["part", "color"] = "part"
    segmentation_prompt: str | None = Field(None, min_length=1, max_length=1024)
    smartsegment_granularity: Literal["coarse", "medium", "fine"] = "medium"
    smartsegment_hint: str | None = Field(None, min_length=1, max_length=500)
    texture_reference: str | None = Field(None, min_length=1, max_length=4096)
    texture_text: str | None = Field(None, min_length=1, max_length=1000)
    # Tripo runs v3.0 as v3.5 now; the name stays valid so recorded requests still load.
    texture_model: Literal["v3.5-20260815", "S-v1.0-20261209", "v3.0-20250812"] = "v3.5-20260815"
    texture_quality: Literal["standard", "detailed"] = "detailed"
    texture_pbr: bool = True
    # Remove lighting that is baked into the reference image.
    texture_delight: bool = True

    @classmethod
    def for_tripo(cls, payload):
        if not isinstance(payload, dict):
            raise ValueError("Tripo processing requires a request object")  # noqa: TRY004 -- structured CLI validation
        if payload.get("provider", "tripo") != "tripo":
            raise ValueError("A Tripo-specific command requires provider: tripo; use process for local work")
        return cls.model_validate(payload | {"provider": "tripo"})

    @model_validator(mode="after")
    def processing_inputs(self):
        if self.provider == "tripo" and (
            self.segmentation_context is not None or self.segmentation_parts is not None or self.bone_map is not None
        ):
            raise ValueError("Local segmentation prompts and bone maps cannot be sent through Tripo processing")
        if self.provider == "local" and self.operation in ("smartsegment", "texture"):
            raise ValueError(f"{self.operation} is only available through explicit provider: tripo")
        tripo_only = {
            "segmentation_reference": ("segment",), "segmentation_prompt": ("segment",),
            "smartsegment_hint": ("smartsegment",),
            "texture_reference": ("texture",), "texture_text": ("texture",),
        }
        for field, operations in tripo_only.items():
            if getattr(self, field) is not None and (self.provider != "tripo" or self.operation not in operations):
                raise ValueError(f"{field} applies only to Tripo {'/'.join(operations)}")
        if self.provider == "local" and self.operation == "animate" and self.animation not in LOCAL_ANIMATIONS:
            raise ValueError(f"Local animation presets are {', '.join(LOCAL_ANIMATIONS)}; use motion or blender-edit for others")
        # Requests stored before these choices existed carry the old defaults, biped and v1.0, for every operation.
        if self.provider == "local" and (
            self.rig_type not in (None, "biped") or self.rig_model not in (None, "v1.0-20240301") or self.rig_spec != "tripo"
        ):
            raise ValueError("rig_type, rig_model and rig_spec are choices of explicit provider: tripo")
        if self.provider == "local" and self.operation == "segment" and (
            self.segmentation_granularity != "balanced" or not self.split_by_connectivity
            or (self.segmentation_view and not self.segmentation_parts)
        ):
            raise ValueError("segmentation_granularity and split_by_connectivity belong to provider: tripo, and "
                             "segmentation_view needs named points; a plain local split takes none of them")
        if self.texture_text and self.texture_reference:
            raise ValueError("Guide the texture with text or a reference image, not both")
        if self.segmentation_mode != "part" and (self.provider != "tripo" or self.operation != "segment"):
            raise ValueError("segmentation_mode applies only to Tripo segment")
        if self.provider == "tripo":
            self._tripo_choices()
        if self.provider == "local" and self.operation == "segment":
            if bool(self.segmentation_context) != bool(self.segmentation_parts):
                raise ValueError("Named parts need both a prepare-segment context and observed part prompts; "
                                 "leave out both to split the mesh by shape")
            if self.segmentation_parts and len({part.name for part in self.segmentation_parts}) != len(self.segmentation_parts):
                raise ValueError("Segmentation part names must be unique")
        if self.bone_map is not None:
            if self.operation != "animate" or not self.bone_map or any(not k.strip() or not v.strip() for k, v in self.bone_map.items()):
                raise ValueError("bone_map must map motion roles to actual bone names for local animation")
            if len(set(self.bone_map.values())) != len(self.bone_map):
                raise ValueError("Each motion role must address a different bone")
        return self

    def _tripo_choices(self):
        if self.operation == "rig":
            if self.rig_model == "v1.0-20240301" and self.rig_type not in (None, "biped"):
                raise ValueError("Tripo rig v1.0 supports only biped; use v3.0-20260909 for other body types")
            if self.rig_spec != "tripo" and self.rig_type not in (None, "biped"):
                raise ValueError("rig_spec names the bones of a biped rig only")
            if self.rig_model == "v1.0-20240301" and self.rig_spec not in ("tripo", "mixamo"):
                raise ValueError("Tripo rig v1.0 supports rig_spec tripo or mixamo; use v3.0-20260909 for the others")
        if self.operation == "segment":
            # Tripo ignores the text silently when an image is given, so do not accept both.
            if self.segmentation_prompt and self.segmentation_reference:
                raise ValueError("Guide segmentation with a prompt or a reference image, not both")
            if self.segmentation_mode == "color" and not self.segmentation_prompt:
                raise ValueError("segmentation_mode color needs a segmentation_prompt and no reference image")
        if self.operation == "texture" and self.texture_model == "S-v1.0-20261209" and self.texture_quality != "standard":
            raise ValueError("Texture model S-v1.0 supports only texture_quality: standard")


class Edit(StrictModel):
    part: str = Field(min_length=1)
    rename: str | None = Field(None, pattern=r"^[A-Za-z][A-Za-z0-9_.-]{0,63}$")
    scale: Vec3 | None = None
    offset: Vec3 | None = None
    color: tuple[float, float, float, float] | None = None
    metallic: float | None = Field(None, ge=0, le=1)
    roughness: float | None = Field(None, ge=0, le=1)
    merge_distance: float | None = Field(None, gt=0, le=0.01)
    shading: Literal["smooth", "flat"] | None = None

    @model_validator(mode="after")
    def has_change(self):
        if all(
            getattr(self, k) is None
            for k in ("rename", "scale", "offset", "color", "metallic", "roughness", "merge_distance", "shading")
        ):
            raise ValueError("At least one edit is required")
        if self.scale and min(self.scale) <= 0:
            raise ValueError("Scale factors must be positive")
        if self.color and any(not 0 <= c <= 1 for c in self.color):
            raise ValueError("Color channels must be between 0 and 1")
        if self.rename and self.part == "*":
            raise ValueError("Renaming requires one exact part, not a wildcard")
        return self


class EditRequest(StrictModel):
    asset_id: AssetId
    revision: str = Field(pattern=r"^[a-zA-Z0-9_-]+$")
    changes: list[Edit] = Field(min_length=1)
    description: str = ""


RevisionId = Annotated[str, Field(pattern=r"^[a-zA-Z0-9_-]+$")]
ClipName = Annotated[str, Field(min_length=1, pattern=r"^[^\x00]+$")]
# Files a script reads, under names of its own: artwork, height maps, generated parts. Copied and hashed with the request.
ScriptInputs = Annotated[
    dict[Annotated[str, Field(pattern=r"^[a-z][a-z0-9_-]{0,31}$")], Annotated[str, Field(min_length=1)]],
    Field(default_factory=dict, max_length=32),
]
BuildMethod = Literal["artwork", "relief", "rule"]


class BlenderBuildRequest(StrictModel):
    """A new asset made by an agent-authored script in an empty scene."""

    asset_id: AssetId
    # What fixes the form: the picture is the surface, the picture gives outline or height, or rules and numbers do.
    method: list[BuildMethod] = Field(min_length=1, max_length=3)
    # Why code fits this subject better than generation, or that the user asked for it.
    reason: str = Field(min_length=1)
    script: str = Field(min_length=1)
    inputs: ScriptInputs
    parameters: dict[str, JsonValue] = Field(default_factory=dict)
    # The earlier revision of the same asset that this build replaces.
    revision: RevisionId | None = None
    description: str = ""
    require_animation: bool = False
    preview_clips: list[ClipName] | None = Field(None, min_length=1, max_length=8)
    triangle_budget: int = Field(DETAIL_TRIANGLE_BUDGETS["high"], ge=12, le=1000000)

    @model_validator(mode="before")
    @classmethod
    def one_method(cls, data):
        if isinstance(data, dict) and isinstance(data.get("method"), str):
            data = data | {"method": [data["method"]]}
        return data

    @model_validator(mode="after")
    def stated(self):
        if not self.reason.strip():
            raise ValueError("reason must say why code fits this subject better than generation, or that the user asked for it")
        if len(set(self.method)) != len(self.method):
            raise ValueError("Name each method once")
        return self


class BlenderEditRequest(StrictModel):
    asset_id: AssetId
    revision: RevisionId
    script: str = Field(min_length=1)
    description: str = ""
    inputs: ScriptInputs
    parameters: dict[str, JsonValue] = Field(default_factory=dict)
    preserve_animations: bool = True
    require_animation: bool = False
    preview_clips: list[ClipName] | None = Field(None, min_length=1, max_length=8)
    triangle_budget: int | None = Field(None, ge=12, le=1000000)


class AnimationSource(StrictModel):
    asset_id: AssetId | None = None
    revision: RevisionId | None = None
    path: str | None = Field(None, min_length=1)
    clips: list[ClipName] | None = Field(None, min_length=1)
    rename: dict[ClipName, ClipName] = Field(default_factory=dict)

    @model_validator(mode="after")
    def valid_source(self):
        if self.path is not None:
            if self.asset_id is not None or self.revision is not None:
                raise ValueError("Choose a GLB path or an exact asset revision, not both")
        elif self.asset_id is None or self.revision is None:
            raise ValueError("Animation source requires a GLB path or asset_id and revision")
        if self.clips is not None and len(self.clips) != len(set(self.clips)):
            raise ValueError("Selected clip names must be unique")
        return self


class MergeAnimationsRequest(StrictModel):
    asset_id: AssetId
    revision: RevisionId
    sources: list[AnimationSource] = Field(min_length=1, max_length=32)
    on_conflict: Literal["error", "replace"] = "error"
    description: str = ""
    preview_clips: list[ClipName] | None = Field(None, min_length=1, max_length=8)


class TexturePackRequest(StrictModel):
    """A lighter delivery copy of a finished GLB; the revision itself stays as it is."""

    asset_id: AssetId
    revision: RevisionId
    # Longest side of colour and normal pictures; roughness, metalness and occlusion get half. None keeps every size.
    size: int | None = Field(None, ge=64, le=8192)
    quality: int = Field(90, ge=50, le=100)


class AnimationComparisonRequest(StrictModel):
    before: str = Field(min_length=1)
    after: str = Field(min_length=1)
    changed_clips: list[ClipName] = Field(default_factory=list)

    @model_validator(mode="after")
    def unique_changes(self):
        if len(self.changed_clips) != len(set(self.changed_clips)) or any(
            not name.strip() for name in self.changed_clips
        ):
            raise ValueError("Declared changed clips must be unique and nonblank")
        return self


class UsageFeature(StrictModel):
    name: str = Field(min_length=1)
    representation: str = Field(min_length=1)
    intended_behavior: str = Field(min_length=1)
    acceptance: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)


class MotionEvent(StrictModel):
    name: str = Field(min_length=1)
    time_seconds: float = Field(ge=0)


class MotionRules(StrictModel):
    position_tolerance_m: float = Field(0.001, gt=0)
    rotation_tolerance_degrees: float = Field(1, gt=0, le=180)
    scale_tolerance: float = Field(0.001, gt=0)
    morph_tolerance: float = Field(0.001, gt=0)
    max_linear_velocity_jump_mps: float | None = Field(None, ge=0)
    max_angular_velocity_jump_dps: float | None = Field(None, ge=0)
    max_still_seconds: float | None = Field(None, gt=0)
    still_position_speed_mps: float = Field(0.001, ge=0)
    still_rotation_speed_dps: float = Field(0.1, ge=0)
    still_value_speed: float = Field(0.001, ge=0)
    max_root_drift_m: float | None = Field(None, ge=0)


class ClipUsage(StrictModel):
    purpose: str = ""
    playback: Literal["unspecified", "loop", "once", "hold"] = "unspecified"
    motion: Literal["unspecified", "in_place", "root_motion", "none"] = "unspecified"
    root_target: str | None = None
    target_speed_mps: float | None = Field(None, ge=0)
    events: list[MotionEvent] = Field(default_factory=list, max_length=32)
    acceptance: list[str] = Field(default_factory=list)
    rules: MotionRules = Field(default_factory=MotionRules)

    @model_validator(mode="after")
    def valid_motion(self):
        if self.motion == "root_motion" and not self.root_target:
            raise ValueError("Root motion assessment requires an observed root_target")
        if self.rules.max_root_drift_m is not None and not self.root_target:
            raise ValueError("Root drift checks require an observed root_target")
        return self


class AssetUsage(StrictModel):
    purpose: str = ""
    assumptions: list[str] = Field(default_factory=list)
    features: list[UsageFeature] = Field(default_factory=list, max_length=64)
    clips: dict[ClipName, ClipUsage] = Field(default_factory=dict)


class AssessmentRequest(StrictModel):
    asset_id: AssetId
    revision: RevisionId
    usage: AssetUsage | None = None
    clips: list[ClipName] | None = Field(None, min_length=1, max_length=16)
    sample_rate: int = Field(30, ge=2, le=120)
    max_samples_per_clip: int = Field(1201, ge=5, le=10001)
    render: bool = True
    max_render_frames: int = Field(24, ge=0, le=128)
    views: list[Literal["front", "back", "left", "right", "perspective"]] = Field(
        default_factory=lambda: ["front", "right", "back"], min_length=1, max_length=5)

    @model_validator(mode="after")
    def unique_clips(self):
        if self.clips and len(self.clips) != len(set(self.clips)):
            raise ValueError("Assessment clip names must be unique")
        if len(self.views) != len(set(self.views)):
            raise ValueError("Assessment views must be unique")
        return self


BridgeJobId = Annotated[str, Field(pattern=r"^[0-9a-f]{32}$")]


class MotionTransition(StrictModel):
    """Join two finished bridge motion jobs. Unset options keep the bridge's own defaults."""

    from_job: BridgeJobId
    to_job: BridgeJobId
    engine: Literal["kimodo", "motionbricks"]
    end_frame: int | None = Field(None, ge=-1, le=1000000)
    start_frame: int | None = Field(None, ge=0, le=1000000)
    placement: Literal["align", "world"] | None = None
    seconds: float | None = Field(None, ge=0, le=6)
    prompt: str | None = Field(None, min_length=1, max_length=1200)

    @model_validator(mode="after")
    def engine_options(self):
        if self.engine != "kimodo" and (self.seconds is not None or self.prompt is not None):
            raise ValueError("Transition seconds and prompt apply only to engine kimodo")
        return self


class MotionRequest(StrictModel):
    """Human motion for an existing rig, from exactly one of a video, a text prompt, a transition or an earlier job."""

    asset_id: AssetId
    revision: RevisionId
    clip_name: ClipName
    bone_map: dict[str, str] = Field(min_length=1, max_length=77)
    video: str | None = Field(None, min_length=1)
    prompt: str | None = Field(None, min_length=1, max_length=1200)
    transition: MotionTransition | None = None
    job_id: BridgeJobId | None = None
    camera: Literal["static", "background"] = "static"
    duration_seconds: float | None = Field(None, ge=1, le=10)
    seed: int | None = Field(None, ge=0, le=2147483647)
    diffusion_steps: int | None = Field(None, ge=1, le=100)
    forward_axis: Literal["+x", "-x", "+y", "-y"] = "-y"
    # Where the hips point in the first frame, measured from straight ahead; null keeps the source's own angle.
    start_heading_degrees: float | None = Field(0, ge=-180, le=180)
    # Keep the rig's own back, neck, head and foot posture; false straightens them to the source's standing pose.
    keep_posture: bool = True
    in_place: bool = False
    description: str = ""

    @model_validator(mode="after")
    def valid_motion(self):
        if sum(value is not None for value in (self.video, self.prompt, self.transition, self.job_id)) != 1:
            raise ValueError("Choose exactly one motion source: video, prompt, transition or job_id")
        if self.prompt is None and any(v is not None for v in (self.duration_seconds, self.seed, self.diffusion_steps)):
            raise ValueError("duration_seconds, seed and diffusion_steps apply only to a prompt")
        if self.video is None and self.camera != "static":
            raise ValueError("camera applies only to a video")
        if self.prompt is not None and not self.prompt.strip() or not self.clip_name.strip():
            raise ValueError("Motion prompt and clip_name must not be blank")
        if any(not key.strip() or not value.strip() for key, value in self.bone_map.items()):
            raise ValueError("Map SOMA joint names to observed target bone names")
        if len(set(self.bone_map.values())) != len(self.bone_map):
            raise ValueError("Target bones must be unique in the motion mapping")
        if "Hips" not in self.bone_map:
            raise ValueError("Motion mapping requires SOMA Hips as the translation root")
        return self

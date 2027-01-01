"""Small conveniences for trusted agent-authored Blender scripts.

This is an authoring API, not a sandbox. Scripts may use the full local bpy API.
"""

from copy import deepcopy
from pathlib import Path

import blender_character_worker as character
import bpy
import numpy as np
from blender_build_tools import WEATHER, BuildTools, point_colours, shows_weather


def action_curves(action):
    """Iterate both current slotted and legacy action curves."""
    if action.is_action_layered:
        for layer in action.layers:
            for strip in layer.strips:
                for bag in getattr(strip, "channelbags", ()):
                    for curve in bag.fcurves:
                        yield bag.slot_handle, curve
    else:
        for curve in action.fcurves:
            yield 0, curve


def make_exportable():
    """Turn what a build script left in the scene into meshes a GLB can carry, and name what it cannot.

    Curves, text and metaballs become meshes and modifiers are applied, except armatures. Hidden shapes are
    helpers, such as the cutter of a Boolean, and are left out. Shader nodes that have no glTF counterpart only
    get a warning: their look has to be computed into an image by the script.
    """
    scene, changed, lost, shapes = bpy.context.scene, {}, [], {"MESH", "CURVE", "SURFACE", "FONT", "META"}
    helpers = {obj for obj in scene.objects
               if obj.type in shapes and (obj.hide_render or obj.hide_viewport or obj.hide_get())}
    armatures = [(modifier, modifier.show_viewport) for obj in scene.objects for modifier in obj.modifiers
                 if modifier.type == "ARMATURE"]
    for modifier, _ in armatures:
        modifier.show_viewport = False  # The pose belongs to the rig, not to the applied shape.
    # Evaluate everything first: modifiers may point at other objects that change too.
    graph, applied, others = bpy.context.evaluated_depsgraph_get(), [], []
    scattered = sorted({each.parent.original.name for each in graph.object_instances if each.is_instance
                        and each.parent.type in {"MESH", "EMPTY"} and each.parent.original not in helpers})
    if scattered:
        raise ValueError(f"{scattered}: instances do not reach the GLB; make them real, such as with a Realize Instances node")
    for obj in scene.objects:
        stack = [modifier.type for modifier in obj.modifiers if modifier.type != "ARMATURE"]
        if obj.type not in shapes or obj in helpers or obj.type == "MESH" and not stack:
            continue
        if obj.type == "MESH" and obj.data.shape_keys:
            raise ValueError(f"{obj.name}: apply its modifiers {stack} before adding shape keys")
        evaluated = obj.evaluated_get(graph)
        if obj.type != "MESH":
            mesh = evaluated.to_mesh()
            if mesh is not None and mesh.polygons:  # Otherwise a bare line, such as the path of a motion.
                others.append(obj)
            evaluated.to_mesh_clear()
            continue
        mesh = bpy.data.meshes.new_from_object(evaluated, preserve_all_data_layers=True, depsgraph=graph)
        if not mesh.polygons:
            raise ValueError(f"{obj.name}: its modifiers {stack} leave no faces")
        applied.append((obj, mesh, stack))
    for modifier, shown in armatures:
        modifier.show_viewport = shown
    for obj, mesh, stack in applied:
        mesh.name, obj.data = obj.data.name, mesh
        for modifier in [m for m in obj.modifiers if m.type != "ARMATURE"]:
            obj.modifiers.remove(modifier)
        changed[obj.name] = stack
    if others:  # In place, so that keyframes, constraints and children stay with the object.
        changed.update((obj.name, [obj.type]) for obj in others)
        bpy.ops.object.select_all(action="DESELECT")
        for obj in others:
            obj.select_set(True)
        bpy.context.view_layer.objects.active = others[0]
        bpy.ops.object.convert(target="MESH")
    for obj in helpers:
        if obj.type != "MESH":  # Left in the scene, for it does not reach the GLB by itself.
            continue
        if obj.children:
            raise ValueError(f"{obj.name} is hidden but has children; use an Empty as their parent")
        changed[obj.name] = ["hidden, left out"]
        bpy.data.objects.remove(obj, do_unlink=True)
    bpy.context.view_layer.update()
    for obj in character.meshes():  # A weathered material reads point colours; without any, Blender would show it black.
        if obj.data.color_attributes.get(WEATHER) is None and any(shows_weather(slot.material) for slot in obj.material_slots):
            point_colours(obj, np.ones((len(obj.data.vertices), 3)))
    for material in {slot.material for obj in character.meshes() for slot in obj.material_slots if slot.material}:
        nodes = material.node_tree.nodes if material.use_nodes else ()
        missing = sorted({node.bl_label for node in nodes if node.bl_idname in {"ShaderNodeBump", "ShaderNodeValToRGB"}
                          or node.bl_idname.startswith("ShaderNodeTex")
                          and node.bl_idname not in {"ShaderNodeTexImage", "ShaderNodeTexCoord"}})
        if missing:
            lost.append(f"Material {material.name!r}: {', '.join(missing)} nodes do not reach the GLB; "
                        "compute the result into an image")
    return {"changed": changed, "lost": sorted(lost)}


def stash_action(owner, name=None):
    """Bind an active action/slot to a muted NLA track for clip export."""
    animation = owner.animation_data
    if animation is None or animation.action is None:
        return None
    action, slot = animation.action, animation.action_slot
    label = name or action.name
    if name is not None:
        action.name = name
        if action.name != name:
            raise ValueError(f"Action name already exists: {name!r}")
    action.use_fake_user = True
    existing = next((track for track in animation.nla_tracks
                     if any(strip.action == action and strip.action_slot == slot for strip in track.strips)),
                    None)
    if existing is None:
        existing = animation.nla_tracks.new()
        strip = existing.strips.new(label, int(action.frame_range[0]), action)
        if slot is not None:
            strip.action_slot = slot
    existing.name, existing.mute, existing.is_solo = label, True, False
    animation.action_slot = None
    animation.action = None
    return action


class AuthoringContext(BuildTools):
    """Injected as the global ``context`` in the snapshotted authoring script.

    Coordinates are Blender Z-up meters. ``objects`` maps actual scene names to
    bpy objects, and ``armatures`` lists current armatures. ``parameters`` is the
    request's JSON dictionary, ``inputs`` its named files as Paths. Source/output
    are absolute pathlib Paths; a build from an empty scene has no source.

    Call ``capture_rest`` after deliberate object rest-transform or default morph
    edits and before keyframing them. Rig edit-mode changes, mesh coordinates,
    weights and materials do not need that call. ``reset_pose`` returns animated
    objects/morphs/bones to captured defaults without deleting their clips.
    ``new_action`` avoids name collisions and stores prior clips. Direct bpy is
    also supported; scripts must retain correctly bound actions/slots themselves.
    BuildTools adds shapes from pictures and rules.
    """

    def __init__(self, source, output, parameters, inputs=None):
        self.source = Path(source).resolve() if source is not None else None
        self.output = Path(output).resolve()
        self.parameters = deepcopy(parameters)
        self.inputs = {name: Path(path) for name, path in (inputs or {}).items()}

    @property
    def objects(self):
        return {obj.name: obj for obj in bpy.context.scene.objects}

    @property
    def armatures(self):
        return [obj for obj in bpy.context.scene.objects if obj.type == "ARMATURE"]

    def capture_rest(self):
        """Record current node/default morph values as the intended rest state."""
        character.capture_preview_defaults(use_imported_rest=False)
        # glTF's old import snapshot must not override these defaults when the
        # newly saved source.blend is reopened for a later authoring revision.
        for obj in bpy.context.scene.objects:
            if obj.is_property_set("gltf2_animation_rest"):
                obj.property_unset("gltf2_animation_rest")
            if hasattr(obj, "gltf2_animation_weight_rest"):
                obj.gltf2_animation_weight_rest.clear()

    def reset_pose(self):
        for owner in character.animation_owners():
            stash_action(owner)
        # A script may deliberately remove scene objects. Their old RNA handles
        # must not be dereferenced while resetting surviving objects.
        current = set(bpy.context.scene.objects)
        character._preview_defaults = {obj: defaults for obj, defaults in character._preview_defaults.items()
                                       if obj in current}
        character.select_preview_clip(None)
        for rig in self.armatures:
            rig.data.pose_position = "POSE"
        bpy.context.view_layer.update()

    def stash_action(self, owner, name=None):
        return stash_action(owner, name)

    def new_action(self, owner, name):
        """Start a unique named clip on an object or mesh shape-key datablock, or on a list of them."""
        if not isinstance(name, str) or not name.strip():
            raise ValueError("A nonempty action name is required")
        if bpy.data.actions.get(name) is not None:
            raise ValueError(f"Action name already exists: {name!r}; use a new name or explicitly edit that action")
        previous = character._preview_defaults.copy()
        character.capture_preview_defaults(use_imported_rest=False)
        # New pivot/control objects need a rest snapshot before their first key.
        # Existing objects retain their explicit/source rest defaults.
        character._preview_defaults.update(previous)
        self.reset_pose()
        action = bpy.data.actions.new(name)
        action.use_fake_user = True
        for each in owner if isinstance(owner, (list, tuple)) else [owner]:
            animation = each.animation_data_create()
            animation.action = action
            animation.action_slot = action.slots.new(each.id_type, each.name)
        return action

    def bake_action(self, owner, name, frame_start, frame_end, *, only_selected=False, clear_constraints=True):
        """Bake evaluated constraints/retarget motion to a named object/pose clip.

        Set up constraints and source playback first. This keeps the evaluated
        scene alive while bpy bakes, then stashes the resulting action. By default
        constraints are removed from the target after their motion is baked.
        """
        if frame_end <= frame_start:
            raise ValueError("Baking needs an increasing frame interval")
        if bpy.data.actions.get(name) is not None:
            raise ValueError(f"Action name already exists: {name!r}")
        if owner.animation_data and owner.animation_data.action:
            previous, slot = owner.animation_data.action, owner.animation_data.action_slot
            stash_action(owner)
            # Keep its evaluated motion while baking, but bind the old clip to a
            # track before bpy replaces the owner's active action.
            owner.animation_data.action = previous
            owner.animation_data.action_slot = slot
        if bpy.context.object and bpy.context.object.mode != "OBJECT":
            bpy.ops.object.mode_set(mode="OBJECT")
        bpy.ops.object.select_all(action="DESELECT")
        owner.select_set(True)
        bpy.context.view_layer.objects.active = owner
        bpy.ops.nla.bake(frame_start=int(frame_start), frame_end=int(frame_end), step=1,
                         only_selected=only_selected, visual_keying=True, clear_constraints=clear_constraints,
                         clear_parents=False, use_current_action=False, clean_curves=False,
                         bake_types={"POSE", "OBJECT"} if owner.type == "ARMATURE" else {"OBJECT"})
        if owner.animation_data is None or owner.animation_data.action is None:
            raise ValueError("Baking produced no target action")
        return stash_action(owner, name)

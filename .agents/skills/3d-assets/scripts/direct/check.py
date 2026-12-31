"""Blender side of direct.py: measure a round's asset.glb and render it next to the reference.

blender --background --factory-startup --python check.py -- WORK_FOLDER ROUND_FOLDER [quick] [shape] [earlier=rNN]
Writes check.json, compare.png, details.png, around.png and, when asked for, landmarks_N.png and extra.png.
shape renders everything untextured; earlier puts that round beside this one.
"""

import json
import math
import sys
from pathlib import Path

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.dont_write_bytecode = True
import pictures

args = sys.argv[sys.argv.index("--") + 1:]
work, out, flags = Path(args[0]), Path(args[1]), args[2:]
quick, shape = "quick" in flags, "shape" in flags
earlier = next((work / flag[8:] for flag in flags if flag.startswith("earlier=")), None)
cfg = json.loads((work / "direct.json").read_text(encoding="utf-8-sig"))
views = out / "views.json"
extra = json.loads(views.read_text(encoding="utf-8-sig")) if views.is_file() else []
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=str(out / "asset.glb"))
scene = bpy.context.scene
bpy.context.view_layer.update()
meshes = [o for o in scene.objects if o.type == "MESH"]
if not meshes:
    raise SystemExit("asset.glb contains no mesh")
if (out / "author.json").is_file() and not (out / "source.blend").exists():
    # Keep a convenience import of the untouched Three.js GLB, before review lights or clay overrides.
    bpy.ops.wm.save_as_mainfile(filepath=str(out / "source.blend"))


def components(bm):
    """Count connected vertex sets inside one mesh, after welding export seams."""
    remaining = set(bm.verts)
    count = 0
    while remaining:
        count += 1
        stack = [remaining.pop()]
        while stack:
            vertex = stack.pop()
            for edge in vertex.link_edges:
                other = edge.other_vert(vertex)
                if other in remaining:
                    remaining.remove(other)
                    stack.append(other)
    return count


# Numbers first: they come from the exported file, not from the scene that built it.
corners = [o.matrix_world @ v.co for o in meshes for v in o.data.vertices]
low = Vector([min(p[i] for p in corners) for i in range(3)])
high = Vector([max(p[i] for p in corners) for i in range(3)])
report = {"size_m": [round(v, 4) for v in high - low], "lowest_z": round(low.z, 4),
          "centre_xy": [round((low[i] + high[i]) / 2, 4) for i in (0, 1)], "triangles": 0, "open_edges": 0,
          "components": 0, "non_manifold_edges": 0,
          "materials": len({s.material.name for o in meshes for s in o.material_slots if s.material}),
          "images": [[i.name, *i.size] for i in bpy.data.images if i.size[0]], "without_uv": [], "parts": {}}
for obj in meshes:
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    triangles = sum(len(f.verts) - 2 for f in bm.faces)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)  # The export splits vertices along UV seams.
    part = {"triangles": triangles, "open_edges": sum(e.is_boundary for e in bm.edges),
            "non_manifold_edges": sum(not e.is_manifold for e in bm.edges), "components": components(bm)}
    bm.free()
    report["parts"][obj.name] = part
    for metric, total in part.items():
        report[metric] += total
    if not obj.data.uv_layers:
        report["without_uv"].append(obj.name)
report["shape"], report["view"] = shape, {"camera": cfg["camera"], "crops": cfg["crops"]}
report["children"] = {o.name: [c.name for c in o.children] for o in scene.objects if o.children}

# Side views of two rounds compare only at one scale, so keep the earlier frame while the model fits into it.
before = json.loads((earlier / "check.json").read_text(encoding="utf-8")) if earlier else None
aim, span = (low + high) / 2, max(high - low) * 1.12
same_frame = bool(before) and span > before["frame"][1] * .6 and all(
    abs(p[i] - before["frame"][0][i]) <= before["frame"][1] / 2 for p in (low, high) for i in range(3))
if same_frame:
    aim, span = Vector(before["frame"][0]), before["frame"][1]
report["frame"] = [list(aim), span]

k, middle = cfg["height"] / 2.6, Vector((0, 0, cfg["height"] / 2))
scene.render.engine = "CYCLES"
scene.cycles.device = "CPU"
scene.cycles.samples = 20 if quick else 64
scene.cycles.use_denoising = True
scene.cycles.max_bounces = 6
scene.cycles.transparent_max_bounces = 48  # Layered cut-out cards such as fur turn black with the default.
scene.view_settings.view_transform = "Standard"
scene.render.film_transparent = True
scene.render.image_settings.file_format = "PNG"
scene.render.image_settings.color_mode = "RGBA"
scene.world = bpy.data.worlds.new("w")
scene.world.use_nodes = True
scene.world.node_tree.nodes["Background"].inputs[0].default_value = (.32, .32, .32, 1)
for direction, energy, size in (((-3, -5, 6), 330, 3), ((5, -4, 3), 170, 4), ((1, 6, 5), 160, 4)):
    light = bpy.data.lights.new("l", "AREA")
    light.energy, light.size = energy * k * k, size * k
    lamp = bpy.data.objects.new("l", light)
    scene.collection.objects.link(lamp)
    lamp.location = Vector(direction) * k
    lamp.rotation_euler = (middle - lamp.location).to_track_quat("-Z", "Y").to_euler()
camera = bpy.data.objects.new("c", bpy.data.cameras.new("c"))
scene.collection.objects.link(camera)
scene.camera = camera
camera.data.clip_start = .001 * k
width, height = cfg["size"]
eye = cfg["camera"]


def shoot(name):
    scene.render.filepath = str(out / name)
    bpy.ops.render.render(write_still=True)
    return name


def stand():
    """Put the camera where the reference was seen from."""
    lens = camera.data
    lens.type, lens.sensor_fit, lens.angle = "PERSP", "HORIZONTAL", math.radians(eye["fov"])
    lens.shift_x, lens.shift_y = eye["shift"]
    camera.location = eye["location"]
    camera.rotation_euler = (math.radians(90 - eye["pitch"]), 0, math.radians(eye["yaw"]))


def match(name, pixels, crop=None):
    """Render with the reference camera; crop is a box in reference pixels."""
    stand()
    factor = pixels / (crop[2] - crop[0] if crop else width)
    render = scene.render
    render.resolution_x, render.resolution_y = round(width * factor), round(height * factor)
    render.use_border = render.use_crop_to_border = bool(crop)
    if crop:
        render.border_min_x, render.border_max_x = crop[0] / width, crop[2] / width
        render.border_min_y, render.border_max_y = 1 - crop[3] / height, 1 - crop[1] / height
    return shoot(name)


def ortho(name, azimuth, elevation=0.0, target=None, wide=None):
    """Azimuth 0 looks at the -Y front, 90 at the +X side."""
    scene.render.use_border = False
    camera.data.type, camera.data.shift_x, camera.data.shift_y = "ORTHO", 0, 0
    a, e = math.radians(azimuth), math.radians(elevation)
    centre = Vector(target) if target else aim
    camera.data.ortho_scale = wide or span
    toward = Vector((math.sin(a) * math.cos(e), -math.cos(a) * math.cos(e), math.sin(e)))
    camera.location = centre + toward * (high - low).length * 1.5
    camera.rotation_euler = (centre - camera.location).to_track_quat("-Z", "Y").to_euler()
    scene.render.resolution_x = scene.render.resolution_y = 560 if quick else 900
    return shoot(name)


def grey():
    """Plain grey material: it shows form that colour hides."""
    scene.cycles.samples = 20  # Form needs no fine sampling, also in the final pass.
    for material in bpy.data.materials:
        for node in material.node_tree.nodes if material.use_nodes else ():
            if node.type == "BSDF_PRINCIPLED":
                for key, new in (("Base Color", (.5, .5, .5, 1)), ("Normal", None), ("Metallic", 0),
                                 ("Roughness", .7), ("Emission Strength", 0)):
                    for link in list(node.inputs[key].links):
                        material.node_tree.links.remove(link)
                    if new is not None:
                        node.inputs[key].default_value = new


def pixels(path, box=None):
    return pictures.pixels(path, box, BACK)


def sheet(name, rows, tall):
    pictures.sheet(out / name, rows, tall)


BACK = np.array([.74, .74, .74])
reference = None
if cfg["reference"]:
    reference = pixels(work / cfg["reference"])
    BACK = np.median(np.concatenate([reference[:8, :8], reference[:8, -8:]]).reshape(-1, 3), axis=0)
if shape:
    grey()
full, near = (min(width, 800), 640) if quick else (width, 1000)
match("match.png", full)
boxes = list(cfg["crops"].values())
for index, box in enumerate(boxes, 1):
    match(f"crop_{index}.png", near, box)
around = [ortho("front.png", 0), ortho("side.png", 90), ortho("back.png", 180), ortho("other_side.png", -90)]
moving = cfg.get("moving")
if moving:
    part = scene.objects.get(moving["object"])
    if part is None:
        report["moving_error"] = f"no object named {moving['object']}"
    else:
        rest, origin = part.matrix_world.copy(), part.matrix_world.translation.copy()
        report["moving_pivot"] = [round(v, 4) for v in origin]
        part.matrix_world = (Matrix.Translation(origin) @ Matrix.Rotation(math.radians(moving["degrees"]), 4, moving["axis"])
                             @ Matrix.Translation(-origin) @ rest)
        bpy.context.view_layer.update()
        around.append(match("moved.png", full))
        part.matrix_world = rest
        bpy.context.view_layer.update()
shots = []
for index, item in enumerate(extra[:6], 1):
    try:
        shots.append(match(f"extra_{index}.png", 700, item["crop"]) if "crop" in item else
                     ortho(f"extra_{index}.png", item.get("azimuth", 0), item.get("elevation", 0),
                           item.get("target"), item.get("width")))
    except (KeyError, TypeError, ValueError, RuntimeError, ZeroDivisionError) as error:  # A wrong extra view must not lose the round.
        report.setdefault("view_errors", []).append(f"{index}: {str(error)[:200]}")
if not shape:  # Last, because it changes the materials.
    grey()
    match("clay.png", full)
    for index, box in enumerate(boxes, 1):
        match(f"clay_crop_{index}.png", near, box)

# Each sheet is described in check.json, because the pictures themselves carry no text.
told = report["pictures"] = {}
now = "this round" + (", untextured" if shape else "")
bare = [] if shape else ["this round without textures"]
views = [reference] if reference is not None else []
sheet("compare.png", [[*views, pixels(out / "match.png"), *([] if shape else [pixels(out / "clay.png")])]],
      760 if height > width else 520)
told["compare.png"] = "left to right: " + ", ".join([*(["the reference"] if views else []), now, *bare])
if boxes:
    same_view = bool(before) and before["view"] == report["view"]
    rows = [[*([pixels(work / cfg["reference"], box)] if views else []),
             *([pixels(earlier / f"crop_{index}.png")] if same_view else []), pixels(out / f"crop_{index}.png"),
             *([] if shape else [pixels(out / f"clay_crop_{index}.png")])] for index, box in enumerate(boxes, 1)]
    sheet("details.png", rows, 520)
    told["details.png"] = f"rows: {', '.join(cfg['crops'])}; left to right: " + ", ".join(
        [*(["the reference"] if views else []), *([f"round {earlier.name}"] if same_view else []), now, *bare])
rows = [[pixels(out / name) for name in around]]
if same_frame:
    rows.append([pixels(earlier / name) for name in around if (earlier / name).is_file()])
sheet("around.png", rows, 520)
told["around.png"] = (f"{now}, left to right: front, +X side, back, -X side" + (", moved part" if len(around) > 4 else "")
                      + (f"; second row the same views of round {earlier.name}" if same_frame else ""))
# Every landmark appears once: in the first close-up that holds it, otherwise in the whole picture.
left = dict(enumerate(cfg["landmarks"].values(), 1)) if reference is not None else {}
for index, box in enumerate(pictures.closeups(cfg), 1):
    inside = {i: p for i, p in left.items() if box[0] <= p[0] < box[2] and box[1] <= p[1] < box[3]}
    if inside:
        left = {i: p for i, p in left.items() if i not in inside}
        name = f"landmarks_{len([n for n in told if n.startswith('landmarks_')]) + 1}.png"
        source = pixels(out / (f"crop_{index}.png" if index <= len(boxes) else "match.png"))
        mine = pictures.ruled(source, box, pictures.height_for(box))
        sheet(name, [[pictures.crossed(pixels(work / cfg["reference"], box), box, inside, mine.shape[0]), mine]], mine.shape[0])
        told[name] = f"points {', '.join(map(str, inside))}: the reference with crosses, this round under a grid"
if shots:
    sheet("extra.png", [[pixels(out / name) for name in shots[i:i + 3]] for i in range(0, len(shots), 3)], 520)
    told["extra.png"] = f"{now}, the extra views"
(out / "check.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
print("CHECK ok")

"""Build assets by script with real Blender: pictures, rules, clips, recovery, refusals and a packed copy. Synthetic fixtures, no inference."""

import json
import math
import struct
import sys
import textwrap
import uuid
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SIZE, OUTER, INNER = 256, 110, 60  # The badge: a ring in a square picture, in pixels.

SIGN = """
    import math
    import bpy

    marker = context.output / "script-count.txt"
    assert not marker.exists(), "The build script was executed more than once"
    marker.write_text("1", encoding="utf-8")
    assert context.source is None and not context.objects, "A build starts from an empty scene"

    badge, ramp = context.picture("badge"), context.picture("ramp")
    assert abs(badge[0, 0, 1] - 40 / 255) < .01, "The colour below transparent pixels must come from the drawing"
    assert abs(ramp[0, 128, 0] - 128 / 255) < 1e-3, "A 16-bit height map must keep its numbers"
    brass = context.material("brass", "#b08030", metallic=1, roughness=.3)

    ring = context.plate("ring", badge[..., 3], context.parameters["width"], .02, bevel=.004, material=brass)
    ring.location.z = 1

    # The faces stay flat up to their edge, however narrow the rim: here less than a pixel, and three pixels.
    down, along = np.mgrid[:256, :256] - 127.5
    star = (np.hypot(down, along) < 70 + 40 * np.cos(9 * np.arctan2(down, along))).astype(float)
    for rim, share in ((.0003, .97), (.003, .73)):
        spiky = context.plate("spiky", star, .256, .02, bevel=rim)
        face = [polygon for polygon in spiky.data.polygons if abs(polygon.center.y) > .01 - 1e-6]
        assert sum(polygon.area for polygon in face) / 2 > share * star.sum() * 1e-6
        assert all(abs(spiky.data.corner_normals[i].vector.y) > .9999 for polygon in face for i in polygon.loop_indices)
        assert {i for polygon in spiky.data.polygons for i in polygon.vertices} == set(range(len(spiky.data.vertices)))
        bpy.data.objects.remove(spiky)

    # The drawing itself, bent, on two bones.
    banner, uv = context.sheet("banner", badge, lambda u, v: (u - .5, .1 * math.sin(math.pi * u), v), cells=(16, 16))
    rig = bpy.data.objects.new("rig", bpy.data.armatures.new("rig"))
    bpy.context.scene.collection.objects.link(rig)
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")
    for name, low in (("lower", 0), ("upper", .5)):
        bone = rig.data.edit_bones.new(name)
        bone.head, bone.tail = (0, 0, low), (0, 0, low + .5)
    rig.data.edit_bones["upper"].parent = rig.data.edit_bones["lower"]
    bpy.ops.object.mode_set(mode="OBJECT")
    for name, share in (("lower", 1 - uv[:, 1]), ("upper", uv[:, 1])):
        group = banner.vertex_groups.new(name=name)
        for index, weight in enumerate(share.tolist()):
            group.add([index], weight, "REPLACE")
    banner.parent = rig
    banner.modifiers.new("rig", "ARMATURE").object = rig

    # A curve, a text and a Boolean with a hidden cutter: Blender's own tools must arrive as meshes.
    path = bpy.data.curves.new("handle", "CURVE")
    path.dimensions, path.bevel_depth, path.use_fill_caps = "3D", .02, True
    line = path.splines.new("POLY")
    line.points.add(2)
    for point, at in zip(line.points, ((0, 0, 0), (.3, 0, .1), (.6, 0, 0)), strict=True):
        point.co = (*at, 1)
    handle = bpy.data.objects.new("handle", path)
    text = bpy.data.objects.new("text", bpy.data.curves.new("text", "FONT"))
    text.data.body, text.data.extrude, text.data.size = "IV", .01, .3
    text.location, text.rotation_euler = (-.2, -.6, 0), (math.pi / 2, 0, 0)
    for obj in (handle, text):
        obj.data.materials.append(brass)
        bpy.context.scene.collection.objects.link(obj)
    bpy.ops.mesh.primitive_cube_add(size=1, location=(2, 0, .5))
    box = bpy.context.object
    box.name = "box"
    bpy.ops.mesh.primitive_cube_add(size=.5, location=(2, -.5, .5))
    cutter = bpy.context.object
    cutter.name, cutter.hide_render = "cutter", True
    cut = box.modifiers.new("niche", "BOOLEAN")
    cut.object, cut.solver = cutter, "EXACT"
    noisy = context.material("noisy", "#808080")
    noisy.node_tree.links.new(noisy.node_tree.nodes.new("ShaderNodeTexNoise").outputs[0],
                              noisy.node_tree.nodes["Principled BSDF"].inputs["Roughness"])
    box.data.materials.append(noisy)
    plank = context.mesh("plank", [(x, y, z) for z in (0, 1) for y in (0, .1) for x in (0, 2)],
                         [(0, 1, 5, 4), (3, 2, 6, 7), (2, 0, 4, 6), (1, 3, 7, 5), (4, 5, 7, 6), (2, 3, 1, 0)], material=brass)
    plank.location = (4, 0, 0)
    context.tile_uv(plank, .5)
    grain = np.random.default_rng(1).random((64, 64, 3))
    ramp = context.tileable(np.linspace(.2, .8, 100)[:, None, None].repeat(100, 1).repeat(3, 2))  # Dark above, bright below.
    assert ramp.shape == (88, 88, 3) and abs(ramp[0] - ramp[-1]).max() < .06 and abs(context.tileable(grain).std() / grain.std() - 1) < .03
    slope = context.normals(np.linspace(0, 1, 101)[None].repeat(9, 0), 100)[4, 50] * 2 - 1  # Rising to the right: tilted to the left.
    assert np.allclose(slope, (-.5 ** .5, 0, .5 ** .5)) and context.normals(ramp)[40, 40, 1] > .5
    for i, shade in enumerate((None, "#804020")):  # Two shades of one picture.
        tile = context.mesh(f"tile_{i}", [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0)], [(0, 1, 2, 3)], uv=[(0, 0), (1, 0), (1, 1), (0, 1)],
                            material=context.material(f"tile_{i}", shade, image=grain, normal=np.full((8, 8, 3), (.5, .5, 1))))
        tile.location = (7 + i, 0, 0)
    cells = np.zeros((3, 3, 3, 4))
    cells[..., :3], cells[..., 3] = (.8, .2, .1), 1
    cells[1, 1, 2, :3] = (.1, .7, .2)
    context.blocks("cubes", cells, .1).location = (-2, 0, 0)

    # A finished form in cubes: filled, in its own colour and at its own place, and nothing thinner than a cube is lost.
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=4, radius=.5, location=(-4, 0, .5))
    ball = bpy.context.object
    ball.name, ball.hide_render = "ball", True
    ball.data.materials.append(context.material("red", "#c02010", image=np.ones((4, 4, 3))))
    cells, corner = context.voxels(ball, .05)
    assert abs(cells[..., 3].sum() * .05 ** 3 / (4 / 3 * math.pi * .5 ** 3) - 1) < .04
    assert np.abs(cells[cells[..., 3] > 0][:, :3] - np.array([0xc0, 0x20, 0x10]) / 255).max() < .01
    context.blocks("ball in cubes", cells, .05).location = corner
    bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 5, .5))
    sheet = bpy.context.object
    sheet.name, sheet.hide_render, sheet.scale = "thin", True, (.6, .02, .6)
    assert context.voxels(sheet, .05)[0][..., 3].sum() >= 12 * 12

    # The same form in flat faces of one colour each.
    fewer = context.facets("ball in facets", ball, 300)
    assert 280 <= len(fewer.data.polygons) <= 300 and not any(face.use_smooth for face in fewer.data.polygons)
    paint = next(node.image for node in fewer.data.materials[0].node_tree.nodes if node.type == "TEX_IMAGE")
    assert tuple(paint.size) == (1, 1) and max(abs(a - b / 255) for a, b in zip(paint.pixels, (0xc0, 0x20, 0x10))) < .04
    fewer.location.y = 3

    # Generated models often have slits in the skin and a second skin behind it. Both ways still give a full, closed form.
    skin = np.array([[ball.data.vertices[index].co for index in face.vertices] for face in ball.data.polygons])
    skin[..., 0] += np.sign(skin.mean(1)[:, :1]) * .012
    skin, faces = skin.reshape(-1, 3), np.arange(3 * len(skin)).reshape(-1, 3)
    leaky = context.mesh("leaky", np.concatenate([skin, skin * .9]), np.concatenate([faces, faces[:, ::-1] + len(skin)]), material=ball.data.materials[0])
    leaky.location, leaky.hide_render = (-4, 6, .5), True
    assert abs(context.voxels(leaky, .05)[0][..., 3].sum() * .05 ** 3 / (4 / 3 * math.pi * .5 ** 3) - 1.03) < .04
    whole = context.facets("leaky in facets", leaky, 300).data
    assert len(whole.vertices) - len(whole.edges) + len(whole.polygons) == 2, "The slit goes through the ball"

    # Cloth, a surface without a body, gets one as thin as the grain.
    cloth, _ = context.sheet("cloth", np.ones((8, 8, 4)), lambda u, v: (u, .2 * math.sin(3 * u), v), cells=(24, 24))
    cloth.location, cloth.hide_render = (-4, 9, 0), True
    context.facets("cloth in facets", cloth, 200)

    # An eye, smaller than a face and not in line with the cubes: painted on the faces, and one colour or the other in a cube.
    skin, iris = np.array((.9, .5, .1)), np.array((.1, .1, .2))
    look = np.full((60, 60, 3), skin)
    look[25:35, 25:35] = iris
    head = context.mesh("head", [(x, y, z) for z in (0, 1) for y in (0, .5) for x in (0, 1)],
                        [(0, 1, 5, 4), (3, 2, 6, 7), (2, 0, 4, 6), (1, 3, 7, 5), (4, 5, 7, 6), (2, 3, 1, 0)],
                        uv=[(x, z) for z in (0, 1) for _ in (0, 1) for x in (0, 1)], material=context.material("skin", image=look, nearest=True))
    head.location, head.hide_render = (-8, 0, 0), True
    plain, seeing = (context.facets(f"face_{i}", head, 60, grain=40, detail=detail) for i, detail in enumerate((2, .25)))
    pictures = [[next(node.image for node in slot.node_tree.nodes if node.type == "TEX_IMAGE") for slot in obj.data.materials]
                for obj in (plain, seeing)]
    assert [len(each) for each in pictures] == [1, 2]
    drawn = np.unique(np.array(pictures[1][1].pixels).reshape(-1, 4)[:, :3].round(2), axis=0)
    drawn = drawn[drawn.min(1) < 1]  # Without the squares nobody uses.
    assert len(drawn) == 2 and max(abs(drawn - colour).max(1).min() for colour in (skin, iris)) < .01, drawn
    cells = context.voxels(head, 1 / 14)[0].reshape(-1, 4)
    cells = cells[cells[:, 3] > 0][:, :3]
    assert np.minimum(*(abs(cells - colour).max(1) for colour in (skin, iris))).max() < .01
    assert 2 * 2 * 2 <= (abs(cells - iris).max(1) < .01).sum() <= 2 * 4 * 4
    for obj in (plain, seeing):
        bpy.data.objects.remove(obj)

    # Plain solids as one old body, and its weather as point colours that share the material with a clean neighbour.
    def block(name, size, at):
        bpy.ops.mesh.primitive_cube_add(size=1, location=at)
        bpy.context.object.name, bpy.context.object.scale = name, size
        return bpy.context.object

    rock = context.material("rock", "#a0a0a0", image=context.tileable(np.kron(grain[:16, :16], np.ones((12, 12, 1)))))
    grave = context.worn("grave", [block("slab", (.6, .2, 1), (-12, 0, .6)), block("plinth", (.8, .4, .2), (-12, 0, .1))], 1500,
                         cut=[block("niche", (.3, .1, -.4), (-12, -.1, .7))], grain=.02, material=rock)
    context.tile_uv(grave, .5)
    assert not {"slab", "plinth", "niche"} & set(bpy.data.objects.keys()) and 1400 <= len(grave.data.polygons) <= 1500
    mask = grave.data.color_attributes.new("mask", "BYTE_COLOR", "CORNER")
    mask.data.foreach_set("color", [0] * 4 * len(mask.data))
    copies = [context.mesh("slope", [(0, 0, 0), (1, 0, 0), (1, 1, 1), (0, 1, 1)], [(0, 1, 2, 3)], uv=[(0, 0), (1, 0), (1, 1), (0, 1)], material=rock)]
    copies.append(bpy.data.objects.new("slope twin", copies[0].data))
    bpy.context.scene.collection.objects.link(copies[1])
    copies[0].location, copies[1].location, copies[1].scale.z = (-14, 0, 0), (-16, 0, 3), .2
    copies[0].modifiers.new("finer", "SUBSURF").subdivision_type = "SIMPLE"
    context.weathered([grave], moss=.5)
    context.weathered(copies)  # Without moss, which would darken the slope that faces up.
    assert "mask" in grave.data.color_attributes and len(copies[0].data.polygons) == 4 and len(copies[1].data.polygons) == 1
    shade = [np.mean([point.color[0] for point in obj.data.color_attributes["Weather"].data]) for obj in copies]
    assert shade[0] < shade[1], "The copy far above the ground stays cleaner"
    context.mesh("clean", [(-10, 0, 0), (-9, 0, 0), (-9, 0, 1)], [(0, 1, 2)], uv=[(0, 0), (1, 0), (1, 1)], material=rock)

    # One clip moves an object made from a curve and a rig.
    context.new_action([handle, rig], "open")
    for frame, turn in ((0, 0), (12, 1), (24, 0)):
        handle.rotation_euler = (0, turn, 0)
        handle.keyframe_insert("rotation_euler", frame=frame)
        bone = rig.pose.bones["upper"]
        bone.rotation_mode, bone.rotation_euler = "XYZ", (turn, 0, 0)
        bone.keyframe_insert("rotation_euler", frame=frame)
"""
REFUSED = {
    "empty": ("pass", "left no mesh objects"),
    "instances": ("""
        import bpy
        plate = context.mesh("tile", [(0, 0, 0), (1, 0, 0), (1, 1, 0)], [(0, 1, 2)])
        group = bpy.data.collections.new("tiles")
        group.objects.link(plate)
        many = bpy.data.objects.new("field", None)
        many.instance_type, many.instance_collection = "COLLECTION", group
        bpy.context.scene.collection.objects.link(many)
    """, "instances do not reach the GLB"),
    "keys-and-modifier": ("""
        obj = context.mesh("tile", [(0, 0, 0), (1, 0, 0), (1, 1, 0)], [(0, 1, 2)])
        obj.shape_key_add(name="Basis")
        obj.modifiers.new("thick", "SOLIDIFY")
    """, "before adding shape keys"),
    "invalid-faces": ("context.mesh('tile', [(0, 0, 0), (1, 0, 0), (1, 1, 0)], [(0, 1, 2), (2, 1, 0)])", "faces repeat"),
    "open-part": ("context.worn('old', [context.mesh('tile', [(0, 0, 0), (1, 0, 0), (1, 1, 0)], [(0, 1, 2)])], 100)", "closed solid"),
    "open-cutter": ("""
        import bpy
        bpy.ops.mesh.primitive_cube_add(size=1)
        context.worn('old', [bpy.context.object], 100, cut=[context.mesh('tile', [(0, 0, 0), (1, 0, 0), (1, 1, 0)], [(0, 1, 2)])])
    """, "closed solid"),
    "colours-twice": ("""
        tile = context.mesh("tile", [(0, 0, 0), (1, 0, 0), (1, 1, 0)], [(0, 1, 2)], material=context.material("stone"))
        tile.data.materials[0].node_tree.nodes.new("ShaderNodeVertexColor").layer_name = "Color"
        context.weathered([tile])
    """, "point colours already"),
    "no-material": ("context.weathered([context.mesh('tile', [(0, 0, 0), (1, 0, 0), (1, 1, 0)], [(0, 1, 2)])])", "before weathering"),
    "script-error": ("raise RuntimeError('intentional failure')", "intentional failure"),
}


def png(path, rows, bits=8):
    """A PNG with exact numbers, also below transparent pixels."""
    channels = len(rows[0][0])
    raw = b"".join(b"\0" + b"".join(struct.pack(f">{channels}{'H' if bits == 16 else 'B'}", *pixel) for pixel in row)
                   for row in rows)
    head = struct.pack(">IIBBBBB", len(rows[0]), len(rows), bits, {1: 0, 3: 2, 4: 6}[channels], 0, 0, 0)
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + b"".join(
        struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
        for kind, data in ((b"IHDR", head), (b"IDAT", zlib.compress(raw)), (b"IEND", b""))))


def point_colours(path, document, index):
    """The red, green and blue numbers of one COLOR_0 accessor, from 0 to 1."""
    from asset_auto.texture_pack import piece, read_glb

    accessor = document["accessors"][index]
    code, full = {5121: ("B", 255), 5123: ("H", 65535), 5126: ("f", 1)}[accessor["componentType"]]
    width = {"VEC3": 3, "VEC4": 4}[accessor["type"]]
    values = struct.unpack_from(f"<{accessor['count'] * width}{code}", piece(*read_glb(path), accessor["bufferView"]))
    return [value / full for start in range(0, len(values), width) for value in values[start:start + 3]]


def verify(sandbox, revision, width):
    """The delivered GLB: outline, hole, closed solids, applied tools and a clip that moves both owners."""
    import bpy
    from mathutils import Vector

    sys.path.insert(0, str(ROOT / "src" / "asset_auto"))
    import blender_character_worker as character

    character.load_character(sandbox / ".assets" / "sign" / revision / "asset.glb")
    character.select_preview_clip(None)
    bpy.context.view_layer.update()
    objects = bpy.data.objects

    def solid(name):
        """Volume of a closed mesh; vertices at one place count as one."""
        mesh, places = objects[name].data, {}
        ids = [places.setdefault(tuple(round(value, 5) for value in vertex.co), len(places)) for vertex in mesh.vertices]
        mesh.calc_loop_triangles()
        edges, volume = set(), 0
        for triangle in mesh.loop_triangles:
            a, b, c = (mesh.vertices[index].co for index in triangle.vertices)
            volume += a.dot(b.cross(c)) / 6
            corner = [ids[index] for index in triangle.vertices]
            edges |= {(corner[i], corner[(i + 1) % 3]) for i in range(3)}
        assert all((b, a) in edges for a, b in edges), f"{name} is not closed"
        return volume

    def reach(name):
        graph = bpy.context.evaluated_depsgraph_get()
        obj = objects[name].evaluated_get(graph)
        corners = [obj.matrix_world @ vertex.co for vertex in obj.data.vertices]
        return [(min(p[axis] for p in corners), max(p[axis] for p in corners)) for axis in range(3)]

    scale = width / SIZE
    area = math.pi * (OUTER ** 2 - INNER ** 2) * scale ** 2
    rim = 2 * math.pi * (OUTER + INNER) * scale * .004 * .004  # What the slanted rims of both faces take away.
    assert abs(solid("ring") / (area * .02 - rim) - 1) < .02, (solid("ring"), area * .02 - rim)
    (left, right), (front, back), (low, high) = reach("ring")
    for value, wanted in ((right - left, 2 * OUTER * scale), (high - low, 2 * OUTER * scale), (back - front, .02),
                          (low, 1 + (SIZE / 2 - OUTER) * scale)):
        assert abs(value - wanted) < 1.5 * scale, (value, wanted)
    ring = objects["ring"]
    through = [ring.ray_cast(ring.matrix_world.inverted() @ Vector((x * scale, -1, 1 + width / 2)), Vector((0, 1, 0)))[0]
               for x in (0, INNER - 3, INNER + 3, OUTER - 3, OUTER + 3)]
    assert through == [False, False, True, True, False], through
    assert abs(solid("box") - (1 - .5 * .5 * .25)) < 1e-4 and "cutter" not in objects
    assert solid("handle") > 0 and solid("text") > 0
    assert abs(solid("cubes") - .027) < 1e-6 and len(objects["cubes"].data.polygons) == 2 * 54
    assert all(abs(low + 4.5) < .051 and abs(high + 3.5) < .051 for low, high in reach("ball in cubes")[:1])
    assert all(.9 < solid(f"{name} in facets") / (4 / 3 * math.pi * .5 ** 3) < 1.05 for name in ("ball", "leaky"))
    assert all(abs(low + 4.5) < .02 and abs(high + 3.5) < .02 for low, high in reach("ball in facets")[:1])
    assert .5 < solid("cloth in facets") * 160 / 1.06 < 3 and all(abs(high - low - 1) < .02 for low, high in reach("cloth in facets")[::2])
    # Merged without the inner walls: two boxes that overlap by nothing, less the niche, and worn by a few per cent.
    whole = .6 * .2 + .8 * .4 * .2 - .6 * .2 * .1 - .3 * .05 * .4
    assert .9 < solid("grave") / whole < 1.03, (solid("grave"), whole)
    plank = objects["plank"].data  # Its front runs from 4 m to 6 m along X and up to 1 m; the picture covers half a metre.
    front = [plank.uv_layers[0].data[loop].uv for face in plank.polygons if face.normal.y < -.9 for loop in face.loop_indices]
    for axis, wanted in ((0, (8, 12)), (1, (0, 2))):
        found = min(uv[axis] for uv in front), max(uv[axis] for uv in front)
        assert max(abs(a - b) for a, b in zip(found, wanted, strict=True)) < 1e-4, (axis, found)
    rest = {name: reach(name) for name in ("handle", "banner", "ring")}
    assert character.select_preview_clip("open")
    bpy.context.scene.frame_set(12)
    bpy.context.view_layer.update()
    moved = {name: max(abs(a - b) for now, was in zip(reach(name), before, strict=True) for a, b in zip(now, was, strict=True))
             for name, before in rest.items()}
    assert moved["handle"] > .3 and moved["banner"] > .3 and moved["ring"] < 1e-5, moved
    (sandbox / "verified.json").write_text(json.dumps({"passed": True, "moved": moved}), encoding="utf-8")


def main():
    from smoke_character import document

    from asset_auto import authoring, settings
    from asset_auto.models import BlenderBuildRequest, BlenderEditRequest, TexturePackRequest
    from asset_auto.pipeline import run_logged
    from asset_auto.store import Store, write_json
    from asset_auto.texture_pack import pack, piece, read_glb

    sandbox = ROOT / ".work" / f"smoke-build-{uuid.uuid4().hex[:8]}"
    sandbox.mkdir(parents=True)
    write_json(sandbox / "asset-system.local.json", {"blender": settings.executable(ROOT, "blender")})
    middle = (SIZE - 1) / 2
    inside = [[INNER < math.hypot(x - middle, y - middle) < OUTER for x in range(SIZE)] for y in range(SIZE)]
    png(sandbox / "badge.png", [[(200, 40, 30, 255) if solid else (0, 255, 0, 0) for solid in row] for row in inside])
    png(sandbox / "ramp.png", [[(257 * x,) for x in range(SIZE)] for _ in range(4)], bits=16)
    width = .5

    def request(name, code, **changes):
        (sandbox / f"{name}.py").write_text("import numpy as np\n" + textwrap.dedent(code), encoding="utf-8")
        return {"asset_id": name, "script": f"{name}.py"} | changes

    def build(name, code, **changes):
        payload = {"method": "rule", "reason": "Fixed sizes"} | request(name, code, **changes)
        return authoring.start(sandbox, BlenderBuildRequest.model_validate(payload), "blender-build")

    sign = {"method": ["artwork", "relief", "rule"], "reason": "The badge is the drawing", "parameters": {"width": width},
            "inputs": {"badge": "badge.png", "ramp": str(sandbox / "ramp.png")}, "require_animation": True}
    first = build("sign", SIGN, **sign)
    folder = Store(sandbox).revision("sign", first["revision"])
    made = first["local_processing"]
    assert first["provider"] == "script" and first["parent"] is None and first["inspection"]["passed"]
    assert made["method"] == sign["method"] and made["reason"] == sign["reason"]
    assert [item["file"] for item in made["inputs"]] == ["script.py", "input-badge.png", "input-ramp.png"]
    assert made["made_exportable"] == {"box": ["BOOLEAN"], "handle": ["CURVE"], "text": ["FONT"],
                                       **{name: ["hidden, left out"] for name in ("cutter", "ball", "thin", "leaky", "cloth", "head")}}
    assert [text for text in first["inspection"]["warnings"] if "'noisy'" in text and "Noise Texture" in text]
    exported = document(folder / "asset.glb")
    assert [clip["name"] for clip in exported["animations"]] == ["open"]
    nodes = {exported["nodes"][channel["target"]["node"]]["name"] for channel in exported["animations"][0]["channels"]}
    assert {"handle", "upper"} <= nodes, nodes
    banner = next(item for item in exported["materials"] if item["name"] == "banner")
    assert banner["alphaMode"] == "MASK" and banner["doubleSided"]
    plain, tinted = (next(item for item in exported["materials"] if item["name"] == f"tile_{i}") for i in range(2))
    colours, normals = ({exported["textures"][used["index"]]["source"] for used in both} for both in (
        [item["pbrMetallicRoughness"]["baseColorTexture"] for item in (plain, tinted)], [plain["normalTexture"], tinted["normalTexture"]]))
    assert len(colours) == len(normals) == 1 and "baseColorFactor" not in plain["pbrMetallicRoughness"]
    factor = tinted["pbrMetallicRoughness"]["baseColorFactor"]
    assert max(abs(a - b) for a, b in zip(factor, (.2159, .0513, .0144, 1), strict=True)) < 1e-3, factor
    shades = {}
    for name in ("grave", "clean"):
        mesh = exported["meshes"][next(node["mesh"] for node in exported["nodes"] if node.get("name") == name)]
        shades[name] = point_colours(folder / "asset.glb", exported, mesh["primitives"][0]["attributes"]["COLOR_0"])
    assert min(shades["clean"]) > .999 and min(shades["grave"]) < .5 and max(shades["grave"]) > .8
    rock = next(item for item in exported["materials"] if item["name"] == "rock")["pbrMetallicRoughness"]
    assert "baseColorTexture" in rock and "baseColorFactor" in rock

    # A lighter copy beside the finished files: other pictures, the same geometry and clips.
    report = pack(sandbox, TexturePackRequest(asset_id="sign", revision=first["revision"], size=64))
    (light, light_bytes), (heavy, heavy_bytes) = read_glb(folder / "packed/asset.glb"), read_glb(folder / "asset.glb")
    assert report["bytes"] < report["bytes_before"] and all(max(item["pixels"]) <= 64 for item in report["pictures"])
    smaller = {item["name"]: item for item in report["pictures"]}
    assert smaller["rock colour"]["type"] == "image/jpeg" and smaller["banner colour"]["type"] == "image/png"
    assert smaller["banner colour"]["pixels"] == [64, 64] and smaller["cubes colour"]["bytes"] == smaller["cubes colour"]["bytes_before"]
    assert {key: light[key] for key in light if key not in ("images", "bufferViews", "buffers")} == {
        key: heavy[key] for key in heavy if key not in ("images", "bufferViews", "buffers")}
    assert all(piece(light, light_bytes, item["bufferView"]) == piece(heavy, heavy_bytes, item["bufferView"]) for item in heavy["accessors"])
    assert all((folder / "packed" / f"{side}{view}.png").is_file() for side in ("before-", "") for view in report["views"])
    run_logged([settings.executable(ROOT, "blender"), "--background", "--factory-startup", "--disable-autoexec",
                "--python-exit-code", "1", "--python", str(Path(__file__).resolve()), "--", str(sandbox), first["revision"],
                str(width)], sandbox / "verify.log", cwd=ROOT, runtime="blender")

    # As after an interruption between the script and the delivery: the script must not run a second time.
    (folder / "manifest.json").unlink()
    (folder / "asset.glb").unlink()
    again = authoring.resume_authoring(sandbox, "sign", first["revision"], operation="blender-build")
    assert (folder / "script-count.txt").read_text(encoding="utf-8") == "1"
    assert again["local_processing"]["made_exportable"] == made["made_exportable"]
    assert again["inspection"]["warnings"] == first["inspection"]["warnings"]

    second = build("sign", SIGN, **sign | {"revision": first["revision"], "parameters": {"width": .8}})
    assert second["parent"] == first["revision"] and second["revision"] != first["revision"]

    # An edit reads files too, and keeps what the build made.
    edited = authoring.start(sandbox, BlenderEditRequest.model_validate(request("sign", """
        badge = context.picture("badge")
        context.sheet("sticker", badge, lambda u, v: (2 + (u - .5) * .4, -.51, .2 + v * .4), cells=(8, 8))
    """, revision=second["revision"], inputs={"badge": "badge.png"})), "blender-edit")
    assert edited["provider"] == "script" and edited["parent"] == second["revision"]
    assert "sticker" in {part["name"] for part in edited["inspection"]["parts"]}
    assert edited["inspection"]["animations"]["count"] == 1

    # A finished part from the library in a new build.
    part = f".assets/sign/{first['revision']}/asset.glb"
    stand = build("stand", """
        import bpy
        sign = context.model("sign")
        assert list(context.objects) == ["sign"] and not bpy.data.actions and not sign.modifiers
        assert len({slot.material.name for slot in sign.material_slots}) > 5
        context.mesh("foot", [(-1, -1, 0), (1, -1, 0), (1, 1, 0), (-1, 1, 0)], [(0, 1, 2, 3)]).location.y = 1
    """, inputs={"sign": part})
    origin = stand["local_processing"]["inputs"][1]["origin"]
    assert origin == {"asset_id": "sign", "revision": first["revision"], "file": "asset.glb"}
    assert {item["name"] for item in stand["inspection"]["parts"]} == {"foot", "sign"}
    assert all(abs(a - b) < 1e-3 for end in ("min", "max")  # One object, but nothing has moved.
               for a, b in zip(stand["inspection"]["bounds"][end], first["inspection"]["bounds"][end], strict=True))

    for name, (code, message) in REFUSED.items():
        try:
            build(name, code)
        except RuntimeError as error:
            assert message in str(error), (name, str(error))
        else:
            raise AssertionError(f"{name} was accepted")
        assert not list((sandbox / ".assets" / name).glob("*/manifest.json"))
    result = {"passed": True, "sandbox": str(sandbox), "revisions": [m["revision"] for m in (first, second, edited, stand)],
              "visual_review": "Not asserted by smoke; inspect the rendered views separately."}
    write_json(sandbox / "result.json", result)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    if "--" in sys.argv:
        folder, revision, width = sys.argv[sys.argv.index("--") + 1:]
        verify(Path(folder), revision, float(width))
    else:
        main()

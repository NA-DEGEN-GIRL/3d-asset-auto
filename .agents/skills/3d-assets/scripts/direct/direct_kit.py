"""Helpers for a build.py run by direct.py, which copies this file beside it:

    import sys
    args = sys.argv[sys.argv.index("--") + 1:]   # params.json, output folder and, when refining, the base GLB
    sys.path.insert(0, args[1])
    import direct_kit as kit

Repairing and re-texturing one part of a generated model:

    body = kit.load(args[2])[0]
    kit.cut(body, (.17, -.24, .93), .03)                 # remove a broken part and close the wound
    head = lambda c: c.y < -.3 and c.z > .8              # which faces, by their centre
    kit.unwrap(body, head)                               # own layout, while the mesh is still coarse
    kit.densify(body, head)                              # rounder outline; the layouts follow
    t = kit.texels(body, own=True)                       # what each texel shows and where it lies
    t.colour[...], t.rough[...], t.height[...]           # change them with numpy, using t.at, t.normal, t.known
    kit.paint(body, t, "head")                           # images, material and layout for those faces

texels(obj) without own=True does the same for a mesh with an ordinary layout, such as a new part. Metres, Z up. Colours are
sRGB values from 0 to 1.
"""

import math
from types import SimpleNamespace

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

OWN, WOUND = "own", "wound"


def load(path):
    """Import a GLB; returns its meshes, largest first, welded, unparented and with their transforms applied."""
    bpy.ops.import_scene.gltf(filepath=str(path))
    bpy.context.view_layer.update()
    found = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    for obj in found:
        world = obj.matrix_world.copy()
        obj.parent = None
        obj.data = obj.data.copy()
        obj.data.transform(world)
        obj.matrix_world = Matrix()
        bm = bmesh.new()
        bm.from_mesh(obj.data)
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)  # The export splits vertices along texture seams.
        bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 3])
        bm.to_mesh(obj.data)
        bm.free()
    for other in [o for o in bpy.context.scene.objects if o.type == "EMPTY"]:
        bpy.data.objects.remove(other)
    return sorted(found, key=lambda o: -len(o.data.polygons))


def surface(objects, origin, direction, reach=100.0):
    """First point and normal hit from origin along direction, or (None, None). Aim at the model to place parts on it."""
    best = (None, None, reach)
    for obj in objects if isinstance(objects, list | tuple) else [objects]:
        tree = BVHTree.FromPolygons([obj.matrix_world @ v.co for v in obj.data.vertices], [p.vertices for p in obj.data.polygons])
        at, normal, _, away = tree.ray_cast(Vector(origin), Vector(direction).normalized(), reach)
        if at is not None and away < best[2]:
            best = (at, normal, away)
    return best[:2]


def cut(obj, centre, reach):
    """Delete the vertices within reach of a point and close the wound. Unwrap and paint that place too: texels then
    blends the colours around it, while an unpainted wound only borrows single colours."""
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    layers, mark = list(bm.loops.layers.uv.values()), bm.faces.layers.int.get(WOUND) or bm.faces.layers.int.new(WOUND)
    gone = {v for v in bm.verts if (v.co - Vector(centre)).length < reach}
    rim = {e for v in gone for f in v.link_faces for e in f.edges if not any(w in gone for w in e.verts)}
    bmesh.ops.delete(bm, geom=list(gone), context="VERTS")
    fresh = bmesh.ops.holes_fill(bm, edges=[e for e in rim if e.is_valid and e.is_boundary], sides=0)["faces"]
    fresh = set(bmesh.ops.triangulate(bm, faces=fresh)["faces"])
    edge = {v for f in fresh for v in f.verts}
    for face in {f for v in edge for e in v.link_edges for f in e.other_vert(v).link_faces} - {f for v in edge for f in v.link_faces}:
        face[mark] = 2  # Close by and unharmed: texels takes the colour for the wound from here.
    for face in fresh:
        face[mark] = 1
        # The rim still shows the shadow of the removed part, so take the colour one step further out.
        near = [l for v in face.verts for l in v.link_loops if l.face not in fresh]
        old = next((o for l in near for o in l.face.loops if o.vert not in edge), near[0] if near else None)
        for loop in face.loops:
            for layer in layers if old else ():
                loop[layer].uv = old[layer].uv
        if old:
            face.material_index, face.smooth = old.face.material_index, True
    bm.normal_update()
    bm.to_mesh(obj.data)
    bm.free()
    return len(gone), len(fresh)


def unwrap(obj, test, margin=.0015):
    """Give the faces whose centre passes test their own texture layout. Call it before densify: islands stay large."""
    mesh = obj.data
    if OWN in mesh.uv_layers:
        raise ValueError("Paint the first region before unwrapping another one.")
    first = mesh.uv_layers.active_index
    mesh.uv_layers.new(name=OWN, do_init=True)
    mesh.uv_layers.active_index = len(mesh.uv_layers) - 1
    bpy.context.view_layer.update()
    for other in bpy.context.view_layer.objects:
        other.select_set(other == obj)
    bpy.context.view_layer.objects.active = obj
    bpy.context.tool_settings.mesh_select_mode = (False, False, True)
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="DESELECT")
    bm = bmesh.from_edit_mesh(mesh)
    mark = bm.faces.layers.int.get(OWN) or bm.faces.layers.int.new(OWN)
    count = 0
    for face in bm.faces:
        chosen = bool(test(face.calc_center_median()))
        face.select_set(chosen)
        face[mark] = chosen
        count += chosen
    bmesh.update_edit_mesh(mesh)
    bpy.ops.uv.smart_project(angle_limit=math.radians(80), island_margin=margin, area_weight=.5, correct_aspect=True)
    bpy.ops.object.mode_set(mode="OBJECT")
    obj.data.uv_layers.active_index = first
    if not count:
        raise ValueError("No face passes the test.")
    return count


def densify(obj, test, relax=.25):
    """Split every edge of the faces that pass test (four times the triangles there) and round the result a little."""
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    edges = {e for f in bm.faces if test(f.calc_center_median()) for e in f.edges}
    bmesh.ops.subdivide_edges(bm, edges=list(edges), cuts=1, use_grid_fill=True, smooth=.6)
    bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 3])
    if relax:
        bmesh.ops.smooth_vert(bm, verts=[v for v in bm.verts if test(v.co)], factor=relax,
                              use_axis_x=True, use_axis_y=True, use_axis_z=True)
    bm.normal_update()
    bm.to_mesh(obj.data)
    bm.free()
    obj.data.polygons.foreach_set("use_smooth", [True] * len(obj.data.polygons))
    return len(obj.data.polygons)


def picture(material, socket="Base Color"):
    """The image behind a Principled input, or None."""
    for link in material.node_tree.links if material and material.use_nodes else ():
        if link.to_node.type == "BSDF_PRINCIPLED" and link.to_socket.name == socket and link.from_node.type == "TEX_IMAGE":
            return link.from_node.image
    return None


def values(image):
    """An image as rows from the bottom, RGB."""
    data = np.empty(len(image.pixels), np.float32)
    image.pixels.foreach_get(data)
    return data.reshape(image.size[1], image.size[0], -1)[..., :3]


def sample(data, u, v):
    """Bilinear lookup in an image array."""
    h, w = data.shape[:2]
    x, y = u * w - .5, v * h - .5
    x0, y0 = np.floor(x).astype(int), np.floor(y).astype(int)
    fx, fy = (x - x0)[..., None], (y - y0)[..., None]
    return sum(data[(y0 + j) % h, (x0 + i) % w] * (fx if i else 1 - fx) * (fy if j else 1 - fy) for i in (0, 1) for j in (0, 1))


def texels(obj, own=False, size=2048):
    """Arrays of size x size: known, at, normal, colour, rough, height; and texel, the side of one texel in metres."""
    mesh = obj.data
    if any(len(p.vertices) != 3 for p in mesh.polygons):
        bm = bmesh.new()
        bm.from_mesh(mesh)
        bmesh.ops.triangulate(bm, faces=bm.faces)
        bm.to_mesh(mesh)
        bm.free()
    count = len(mesh.polygons)

    def read(source, name, width, kind=np.float32):
        data = np.empty(len(source) * width, kind)
        source.foreach_get(name, data)
        return data.reshape(-1, width) if width > 1 else data

    index, co = read(mesh.polygons, "vertices", 3, np.int32), read(mesh.vertices, "co", 3)
    nor, slot = read(mesh.vertices, "normal", 3), read(mesh.polygons, "material_index", 1, np.int32)
    old = read(mesh.uv_layers[0].data, "uv", 2).reshape(count, 3, 2)
    layout = read(mesh.uv_layers[OWN].data, "uv", 2).reshape(count, 3, 2) if own else old
    chosen = read(mesh.attributes[OWN].data, "value", 1, np.int32) > 0 if own else np.ones(count, bool)
    face, weight = np.full((size, size), -1, np.int32), np.zeros((size, size, 3), np.float32)
    for f in np.flatnonzero(chosen):
        a, b, c = layout[f].astype(np.float64) * size - .5
        x0, y0 = np.maximum(np.floor(np.min((a, b, c), 0)).astype(int) - 1, 0)
        x1, y1 = np.minimum(np.ceil(np.max((a, b, c), 0)).astype(int) + 2, size)
        area = (b[0] - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (b[1] - a[1])
        if abs(area) < 1e-9 or x1 <= x0 or y1 <= y0:
            continue
        x, y = np.meshgrid(np.arange(x0, x1), np.arange(y0, y1))
        w1 = ((x - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (y - a[1])) / area
        w2 = ((b[0] - a[0]) * (y - a[1]) - (x - a[0]) * (b[1] - a[1])) / area
        w = np.stack([1 - w1 - w2, w1, w2], -1)
        least = w.min(-1)
        hit = (least >= 0) | ((least >= -.9 / math.sqrt(abs(area))) & (face[y0:y1, x0:x1] < 0))  # No gap between triangles.
        face[y0:y1, x0:x1][hit], weight[y0:y1, x0:x1][hit] = f, w[hit]
    known = face >= 0
    f = np.where(known, face, 0)
    mix = lambda table: (table[f] * weight[..., None]).sum(-2)
    at, normal = mix(co[index]), mix(nor[index])
    normal /= np.maximum(np.linalg.norm(normal, axis=-1, keepdims=True), 1e-6)
    colour, rough = np.full((size, size, 3), .5, np.float32), np.full((size, size), .6, np.float32)
    u, v = np.moveaxis(mix(old), -1, 0)
    for number, material in enumerate(mesh.materials):
        here = known & (slot[f] == number)
        image, shine = picture(material), None
        if image and here.any():
            colour[here] = sample(values(image), u[here], v[here])
        bsdf = material and next((n for n in material.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None) if material else None
        if bsdf and here.any():
            if not image:
                linear = np.array(bsdf.inputs["Base Color"].default_value[:3])
                colour[here] = np.where(linear < .0031308, linear * 12.92, 1.055 * np.maximum(linear, 0) ** (1 / 2.4) - .055)
            shine = bsdf.inputs["Roughness"].default_value
            rough[here] = shine
    if WOUND in mesh.attributes:
        wound = read(mesh.attributes[WOUND].data, "value", 1, np.int32)
        inside, ring = known & (wound[f] == 1), np.argwhere(known & (wound[f] == 2))
        if inside.any() and len(ring):
            pick = tuple(ring[::max(1, len(ring) // 600)].T)
            here = np.argwhere(inside)
            for part in np.array_split(here, max(1, len(here) // 20000)):  # Nearer surroundings weigh more.
                part = tuple(part.T)
                w = 1 / (np.linalg.norm(at[part][:, None] - at[pick][None], axis=-1) + 1e-4) ** 3
                w /= w.sum(1, keepdims=True)
                colour[part], rough[part] = w @ colour[pick], w @ rough[pick]
    a, b, c = (co[index[chosen, i]] for i in range(3))
    space = np.linalg.norm(np.cross(b - a, c - a), axis=1).sum() / 2
    return SimpleNamespace(known=known, at=at, normal=normal, colour=colour, rough=rough, height=np.zeros((size, size), np.float32),
                           texel=math.sqrt(space / max(1, known.sum())), size=size, own=own, chosen=chosen)


def paint(obj, t, name, metallic=0.0):
    """Turn the arrays into colour, roughness and normal images on a new material for those faces."""
    mesh, known = obj.data, t.known
    raised = spread(t.height[..., None], known, 3)[..., 0]
    inner = known & np.roll(known, 1, 0) & np.roll(known, -1, 0) & np.roll(known, 1, 1) & np.roll(known, -1, 1)
    slope = np.stack([-(np.roll(raised, -1, i) - np.roll(raised, 1, i)) / (2 * t.texel) * inner for i in (1, 0)]
                     + [np.ones_like(raised)], -1)
    slope[..., :2] = np.clip(slope[..., :2], -1.5, 1.5)
    slope /= np.linalg.norm(slope, axis=-1, keepdims=True)
    orm = np.stack([np.ones_like(t.rough), t.rough, np.full_like(t.rough, metallic)], -1)
    made = material(name, image(f"{name} colour", spread(t.colour, known)), roughness=image(f"{name} orm", spread(orm, known), True),
                    normal=image(f"{name} normal", slope * .5 + .5, True) if t.height.any() else None, metallic=metallic)
    slots = np.empty(len(mesh.polygons), np.int32)
    mesh.polygons.foreach_get("material_index", slots)
    if not t.own:
        mesh.materials.clear()
    mesh.materials.append(made)
    slots[t.chosen] = len(mesh.materials) - 1
    mesh.polygons.foreach_set("material_index", slots)
    if t.own:  # The GLB keeps one layout, so the region moves into the first one.
        first, extra = mesh.uv_layers[0], mesh.uv_layers[OWN]
        flat, own = (np.empty(len(mesh.loops) * 2, np.float32) for _ in range(2))
        first.data.foreach_get("uv", flat)
        extra.data.foreach_get("uv", own)
        loops = np.repeat(t.chosen, 6)
        flat[loops] = own[loops]
        first.data.foreach_set("uv", flat)
        mesh.uv_layers.remove(extra)
        mesh.attributes.remove(mesh.attributes[OWN])
    return made


def image(name, data, plain=False):
    """RGB array to a packed image; plain for roughness and normals."""
    made = bpy.data.images.new(name, data.shape[1], data.shape[0], alpha=False)
    if plain:
        made.colorspace_settings.name = "Non-Color"
    made.pixels.foreach_set(np.dstack([np.clip(data, 0, 1), np.ones(data.shape[:2])]).astype(np.float32).ravel())
    made.pack()
    return made


def material(name, colour, roughness=.6, metallic=0.0, normal=None):
    """Principled material; colour and roughness are values or images. A colour value is linear."""
    made = bpy.data.materials.new(name)
    made.use_nodes = True
    tree, bsdf = made.node_tree, made.node_tree.nodes["Principled BSDF"]

    def node(source):
        added = tree.nodes.new("ShaderNodeTexImage")
        added.image = source
        return added.outputs[0]

    bsdf.inputs["Metallic"].default_value = metallic
    if isinstance(colour, bpy.types.Image):
        tree.links.new(node(colour), bsdf.inputs["Base Color"])
    else:
        bsdf.inputs["Base Color"].default_value = (*colour[:3], 1)
    if isinstance(roughness, bpy.types.Image):
        split = tree.nodes.new("ShaderNodeSeparateColor")
        tree.links.new(node(roughness), split.inputs[0])
        tree.links.new(split.outputs[1], bsdf.inputs["Roughness"])
    else:
        bsdf.inputs["Roughness"].default_value = roughness
    if normal:
        bump = tree.nodes.new("ShaderNodeNormalMap")
        tree.links.new(node(normal), bump.inputs["Color"])
        tree.links.new(bump.outputs[0], bsdf.inputs["Normal"])
    return made


def spread(data, known, times=12):
    """Continue the known texels outwards, so that no seam shows."""
    data, known = np.array(data, np.float32), known.copy()
    for _ in range(times):
        total, count = np.zeros_like(data), np.zeros(known.shape, np.float32)
        for shift, axis in ((1, 0), (-1, 0), (1, 1), (-1, 1)):
            near = np.roll(known, shift, axis)
            total += np.roll(data, shift, axis) * near[..., None]
            count += near
        new = ~known & (count > 0)
        data[new] = total[new] / count[new][:, None]
        known |= new
    return data


def blur(data, mask, times=20):
    """Average over the masked texels only; also fills gaps in the mask. Texels without a masked neighbour become 0."""
    share = mask.astype(np.float32)[..., None]
    data = data * share
    for _ in range(times):
        for axis in (0, 1):
            data = (np.roll(data, 1, axis) + 2 * data + np.roll(data, -1, axis)) / 4
            share = (np.roll(share, 1, axis) + 2 * share + np.roll(share, -1, axis)) / 4
    return data / np.maximum(share, 1e-6)


def smoothstep(low, high, x):
    x = np.clip((x - low) / (high - low), 0, 1)
    return x * x * (3 - 2 * x)


LATTICE = np.random.default_rng(7).random((64, 64, 64), np.float32) * 2 - 1


def noise(points):
    """Smooth noise from -1 to 1 for an array of points; multiply them to set the grain: 400 gives about 2.5 mm."""
    cell = np.floor(points).astype(np.int64)
    t = smoothstep(0, 1, points - cell)
    total = np.zeros(points.shape[:-1], np.float32)
    for corner in np.ndindex(2, 2, 2):
        part = np.prod([t[..., i] if on else 1 - t[..., i] for i, on in enumerate(corner)], axis=0)
        total += part * LATTICE[tuple((cell[..., i] + on) & 63 for i, on in enumerate(corner))]
    return total

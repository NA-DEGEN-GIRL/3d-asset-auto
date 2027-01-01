"""Shapes from pictures and rules, for scripts that make new parts.

AuthoringContext inherits these, so a script calls ``context.sheet(...)``. Metres, Z up, front towards -Y. Pictures are
float arrays: rows from the top, columns, RGBA from 0 to 1. Colours are as painted (sRGB), as three numbers or "#a03010".
"""

import hashlib
import math

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector, noise
from mathutils.bvhtree import BVHTree
from mathutils.geometry import delaunay_2d_cdt


def linear(colour):
    if isinstance(colour, str):
        colour = [int(colour.lstrip("#")[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    colour = np.asarray(colour, float)[..., :3]
    return np.where(colour <= .04045, colour / 12.92, ((np.maximum(colour, 0) + .055) / 1.055) ** 2.4)


def painted(colour):
    """Linear colours as the numbers a painter sees, the reverse of ``linear``."""
    colour = np.maximum(np.asarray(colour, float)[..., :3], 0)
    return np.where(colour <= .0031308, colour * 12.92, 1.055 * colour ** (1 / 2.4) - .055)


def paint_of(material):
    """The colour picture of a material as rows from the bottom, or its plain colour as a single pixel."""
    shader = next((node for node in material.node_tree.nodes if node.type == "BSDF_PRINCIPLED"), None) if material and material.use_nodes else None
    if shader is None:
        return painted(material.diffuse_color if material else (.8, .8, .8)).reshape(1, 1, 3)
    base, tint = shader.inputs["Base Color"], np.ones(3)
    todo = [link.from_node for link in base.links]
    while todo:
        node = todo.pop()
        if node.type == "MIX" and node.data_type == "RGBA" and node.blend_type == "MULTIPLY":
            for value in node.inputs[6:8]:
                tint = tint if value.is_linked else tint * value.default_value[:3]
        if node.type == "TEX_IMAGE" and node.image:
            width, height = node.image.size
            pixels = np.empty(width * height * 4, np.float32)
            node.image.pixels.foreach_get(pixels)
            pixels = pixels.reshape(height, width, 4)[..., :3]
            return pixels if (tint == 1).all() else painted(linear(pixels) * tint)
        todo += [link.from_node for value in node.inputs for link in value.links]
    return painted(base.default_value).reshape(1, 1, 3)


def continued(pixels, solid):
    """Colours of the solid pixels, carried on under all others, coarse to fine."""
    colour, weight = pixels[..., :3] * solid[..., None], solid.astype(np.float32)[..., None]
    steps = []
    while max(weight.shape[:2]) > 1:
        steps.append((colour, weight))
        rows, columns = (n + n % 2 for n in weight.shape[:2])
        colour, weight = (np.pad(a, ((0, rows - a.shape[0]), (0, columns - a.shape[1]), (0, 0)))
                          .reshape(rows // 2, 2, columns // 2, 2, -1).sum((1, 3)) for a in (colour, weight))
    fill = colour / np.maximum(weight, 1e-6)
    for colour, weight in reversed(steps):
        coarse = fill.repeat(2, 0).repeat(2, 1)[:colour.shape[0], :colour.shape[1]]
        fill = np.where(weight > 0, colour / np.maximum(weight, 1e-6), coarse)
    return fill


def simplified(points, tolerance):
    """Douglas-Peucker for one closed outline."""
    first = int(np.argmax(((points - points[0]) ** 2).sum(1)))
    keep, ring = np.zeros(len(points) + 1, bool), np.vstack([points, points[:1]])
    keep[[0, first, len(points)]] = True
    todo = [(0, first), (first, len(points))]
    while todo:
        a, b = todo.pop()
        if b - a < 2:
            continue
        along, rest = ring[b] - ring[a], ring[a + 1:b] - ring[a]
        length = math.hypot(*along)
        away = np.abs(along[0] * rest[:, 1] - along[1] * rest[:, 0]) / length if length > 1e-9 else np.hypot(*rest.T)
        far = int(np.argmax(away))
        if away[far] > tolerance:
            keep[a + 1 + far] = True
            todo += [(a, a + 1 + far), (a + 1 + far, b)]
    return ring[:-1][keep[:-1]]


def outlines(mask, tolerance=.4, least=16):
    """Closed outlines (x, y in pixels from the top left) around the area above one half, holes included.

    The edge runs between pixels, not along their steps. Areas and holes below ``least`` pixels are dropped.
    """
    field = np.pad(np.asarray(mask, np.float32), 2)
    for axis in (0, 1):
        field = (np.roll(field, 1, axis) + 2 * field + np.roll(field, -1, axis)) / 4
    inside = field > .5
    around = inside[:-1, :-1].astype(int) + inside[:-1, 1:] + inside[1:, 1:] + inside[1:, :-1]
    links = {}
    for r, c in np.argwhere((around > 0) & (around < 4)).tolist():
        corner = [inside[r, c], inside[r, c + 1], inside[r + 1, c + 1], inside[r + 1, c]]
        edge = [(0, r, c), (1, r, c + 1), (0, r + 1, c), (1, r, c)]  # 0 runs along a row, 1 along a column.
        for i in range(4):
            if corner[i] and not corner[(i + 1) % 4]:
                j = i
                while corner[(j - 1) % 4]:
                    j -= 1
                links[edge[i]] = edge[(j - 1) % 4]
    found = []
    while links:
        start = here = next(iter(links))
        ring = []
        while here in links:
            down, r, c = here
            a, b = field[r, c], field[r + down, c + 1 - down]
            t = (.5 - a) / (b - a)
            ring.append((c + (0 if down else t) - 1.5, r + (t if down else 0) - 1.5))
            here = links.pop(here)
        if here != start:
            raise ValueError("Broken outline")
        ring = np.array(ring)
        x, y = ring.T
        if abs((x * np.roll(y, -1) - y * np.roll(x, -1)).sum()) / 2 >= least:
            found.append(simplified(ring, tolerance))
    return found


def inset(rings, shape, pixels, tolerance):
    """Outlines moved inwards by the given number of pixels, a fraction too. A part too thin for that gets none."""
    away, crossed = np.full(shape, pixels + 2, np.float32), np.zeros((shape[0], shape[1] + 1), np.int32)
    x, y = np.arange(shape[1]) + .5, np.arange(shape[0]) + .5
    for ring in rings:
        for a, b in zip(ring, np.roll(ring, -1, 0)):
            along = b - a
            left, top = np.maximum(np.minimum(a, b) - pixels - 2, 0).astype(int)
            right, low = np.maximum(np.maximum(a, b) + pixels + 3, 0).astype(int)
            dx, dy = x[left:right] - a[0], y[top:low, None] - a[1]
            share = np.clip((dx * along[0] + dy * along[1]) / max(along @ along, 1e-12), 0, 1)
            near = away[top:low, left:right]
            np.minimum(near, np.hypot(dx - share * along[0], dy - share * along[1]), out=near)
            rows = np.arange(*np.clip(np.ceil(np.sort([a[1], b[1]]) - .5), 0, shape[0]).astype(int))
            if len(rows):
                cut = np.ceil(a[0] + (y[rows] - a[1]) / along[1] * along[0] - .5)
                np.add.at(crossed, (rows, np.clip(cut, 0, shape[1]).astype(int)), 1)
    inside = np.cumsum(crossed, 1)[:, :-1] % 2 == 1
    # Simplified by less than the distance, the new outlines never meet the old ones.
    return outlines(np.clip(np.where(inside, away, -away) - pixels, -.5, .5) + .5, min(tolerance, pixels * .4))


def within(points, rings):
    """Which points lie inside the outlines and outside their holes."""
    a = np.concatenate(rings)
    b = np.concatenate([np.roll(ring, -1, 0) for ring in rings])
    found = []
    for part in np.array_split(points, max(1, len(points) * len(a) // 4_000_000)):
        x, y = part[:, :1], part[:, 1:]
        cut = (a[:, 1] > y) != (b[:, 1] > y)
        rise = np.where(b[:, 1] == a[:, 1], 1, b[:, 1] - a[:, 1])
        found.append((cut & (x < a[:, 0] + (y - a[:, 1]) / rise * (b[:, 0] - a[:, 0]))).sum(1) % 2 == 1)
    return np.concatenate(found)


def swatches(colours):
    """A small picture that holds every colour once, and for each given colour its (u, v) there."""
    palette, index = np.unique(np.round(colours.reshape(-1, 3), 4), axis=0, return_inverse=True)
    index, side = index.reshape(-1), math.ceil(math.sqrt(len(palette)))
    picture = np.zeros((side, side, 3))
    picture[np.arange(len(palette)) // side, np.arange(len(palette)) % side] = palette
    return picture, np.stack([(index % side + .5) / side, 1 - (index // side + .5) / side], 1)


def grown(cells, axes=(0, 1, 2)):
    """Cells together with their neighbours on all six sides, or only along the given axes."""
    new = cells.copy()
    for axis in axes:
        for step in (-1, 1):
            new |= np.roll(cells, step, axis)
    return new


def beyond(crossed, reach):
    """The cells outside a surface, from the cells that it crosses.

    Generated models often have gaps, and a second skin behind them, so the outside must not run in through every hole. A
    ball of ``reach`` cells comes as near as it can; from there on only that is outside which one can look into along an
    axis, and not through a slit of one or two cells.
    """
    crossed = np.pad(crossed, reach + 2)
    seen, wall, outside = np.zeros_like(crossed), crossed, np.zeros_like(crossed)
    for axis in range(3):
        for way in (1, -1):
            side, across = (slice(None),) * axis + (slice(None, None, way),), ((axis + 1) % 3, (axis + 2) % 3)
            hidden = np.logical_or.accumulate(crossed[side], axis)
            seen[side] |= grown(~grown(hidden, across), across)
    for _ in range(reach):
        wall = grown(wall)
    outside[0] = True
    for free, most in ((~wall, None), (~crossed, reach + 1), (seen, None)):
        while most != 0 and ((new := outside | grown(outside) & free) != outside).any():
            outside, most = new, most and most - 1
    return outside[(slice(reach + 2, -reach - 2),) * 3]


def sides(filled):
    """The free sides of filled cells: four corners each, counted in cells, and the cell that each belongs to."""
    filled, corners, owners = np.pad(filled, 1), [], []
    for axis in range(3):
        for step in (-1, 1):
            shown = np.argwhere((filled & ~np.roll(filled, -step, axis))[1:-1, 1:-1, 1:-1])
            square = np.repeat(shown[:, None], 4, 1)
            square[..., axis] += step > 0
            square[..., (axis + 1) % 3] += (0, 1, 1, 0) if step > 0 else (0, 0, 1, 1)
            square[..., (axis + 2) % 3] += (0, 0, 1, 1) if step > 0 else (0, 1, 1, 0)
            corners.append(square)
            owners.append(shown)
    return np.concatenate(corners), np.concatenate(owners)


def settled(obj, kind=None, **values):
    """Keep what the object's modifiers make, with one more of this kind, as the object's own mesh."""
    if kind:
        tool = obj.modifiers.new(kind, kind)
        for key, value in values.items():
            setattr(tool, key, value)
    graph, old = bpy.context.evaluated_depsgraph_get(), obj.data
    obj.data = bpy.data.meshes.new_from_object(obj.evaluated_get(graph), depsgraph=graph)
    obj.modifiers.clear()
    if not old.users:
        bpy.data.meshes.remove(old)
    obj.data.calc_loop_triangles()


def solids(name, objects):
    """Closed objects as one mesh in scene coordinates, each with its faces outwards. The objects disappear."""
    whole, graph = bmesh.new(), bpy.context.evaluated_depsgraph_get()
    for obj in objects:
        mesh = bpy.data.meshes.new_from_object(obj.evaluated_get(graph), depsgraph=graph)
        mesh.transform(obj.matrix_world)
        whole.from_mesh(mesh)
        bpy.data.meshes.remove(mesh)
    closed = all(edge.is_manifold for edge in whole.edges)
    bmesh.ops.recalc_face_normals(whole, faces=whole.faces)
    made = bpy.data.meshes.new(name)
    whole.to_mesh(made)
    whole.free()
    if not closed or not made.polygons:
        raise ValueError(f"{name}: every part has to be a closed solid")
    for obj in objects:
        bpy.data.objects.remove(obj)
    obj = bpy.data.objects.new(name, made)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def places(mesh, field="co"):
    values = np.empty(len(mesh.vertices) * 3, np.float32)
    mesh.vertices.foreach_get(field, values)
    return values.reshape(-1, 3)


# Directions in which a point looks for what shades it: mostly up, some to the sides.
AROUND = [Vector(way).normalized() for way in (
    (0, 0, 1), (.7, 0, .7), (-.7, 0, .7), (0, .7, .7), (0, -.7, .7), (.9, .5, .3), (-.9, .5, .3), (.9, -.5, .3),
    (-.9, -.5, .3), (.3, .95, .15), (-.3, -.95, .15), (.6, .2, .9))]
MOSS = np.array((.36, .60, .17))
WEATHER = "Weather"  # The colour layer of the points.


def shows_weather(material):
    return bool(material and material.use_nodes) and any(
        node.bl_idname == "ShaderNodeVertexColor" and node.layer_name == WEATHER for node in material.node_tree.nodes)


def takes_weather(material):
    """Let the colours of the points multiply the material's own colour or picture. glTF carries that as COLOR_0."""
    if shows_weather(material):
        return
    nodes, links = material.node_tree.nodes, material.node_tree.links
    shader = next((node for node in nodes if node.type == "BSDF_PRINCIPLED"), None)
    if shader is None:
        raise ValueError(f"{material.name}: weathering needs a Principled BSDF material")
    if any(node.bl_idname == "ShaderNodeVertexColor" for node in nodes):
        raise ValueError(f"{material.name}: this material shows point colours already, and glTF carries one layer")
    base = shader.inputs["Base Color"]
    mix, points = nodes.new("ShaderNodeMix"), nodes.new("ShaderNodeVertexColor")
    mix.data_type, mix.blend_type, mix.inputs[0].default_value, points.layer_name = "RGBA", "MULTIPLY", 1, WEATHER
    if base.links:
        links.new(base.links[0].from_socket, mix.inputs[6])
    else:
        mix.inputs[6].default_value = base.default_value
    links.new(points.outputs[0], mix.inputs[7])
    links.new(mix.outputs[2], base)


def point_colours(obj, colours):
    """One RGB row per point as the colour layer that weathered materials read. Other layers stay."""
    mesh = obj.data
    if WEATHER in mesh.color_attributes:
        mesh.color_attributes.remove(mesh.color_attributes[WEATHER])
    layer, corner = mesh.color_attributes.new(WEATHER, "BYTE_COLOR", "CORNER"), np.empty(len(mesh.loops), np.int32)
    mesh.loops.foreach_get("vertex_index", corner)
    layer.data.foreach_set("color", np.c_[np.clip(colours[corner], 0, 1), np.ones(len(corner))].astype(np.float32).ravel())
    mesh.color_attributes.active_color = layer


class Surface:
    """A finished shape as triangles at their place in the scene, with what its textures show there."""

    def __init__(self, obj):
        bpy.context.view_layer.update()
        solid = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
        mesh, world = solid.to_mesh(), np.array(solid.matrix_world)
        mesh.calc_loop_triangles()

        def read(items, field, width, kind=np.float32):
            values = np.empty(len(items) * width, kind)
            items.foreach_get(field, values)
            return values.reshape(-1, width)

        self.at = (read(mesh.vertices, "co", 3) @ world[:3, :3].T + world[:3, 3])[read(mesh.loop_triangles, "vertices", 3, np.int32)]
        layer = mesh.uv_layers.active
        self.uv = read(layer.data, "uv", 2)[read(mesh.loop_triangles, "loops", 3, np.int32)] if layer else np.zeros((len(self.at), 3, 2))
        self.owner = read(mesh.loop_triangles, "material_index", 1, np.int32)[:, 0]
        self.paints = [paint_of(slot.material) for slot in solid.material_slots] or [paint_of(None)]
        solid.to_mesh_clear()
        self.tree = BVHTree.FromPolygons(self.at.reshape(-1, 3).tolist(), np.arange(len(self.at) * 3).reshape(-1, 3).tolist())

    def scattered(self, size, density):
        """Points all over the surface, ``density`` of them along the side of a cell.

        Returns the lowest cell of a grid around it, the grid's shape, and for every point its cell as one number, its
        triangle, its share of the three corners and the area it stands for.
        """
        low = np.floor(self.at.min((0, 1)) / size) - 1
        shape = tuple((np.ceil(self.at.max((0, 1)) / size) - low + 1).astype(int))
        area = np.linalg.norm(np.cross(self.at[:, 1] - self.at[:, 0], self.at[:, 2] - self.at[:, 0]), axis=1) / 2
        steps, found = np.linalg.norm(self.at - np.roll(self.at, 1, 1), axis=2).max(1) / size * density, []
        steps = np.ceil(steps).astype(int).clip(1)
        for step in np.unique(steps):
            part = np.flatnonzero(steps == step)
            i, j = np.mgrid[:step, :step].reshape(2, -1)
            share = np.stack([i + 1 / 3, j + 1 / 3, step - i - j - 2 / 3], 1)[i + j < step] / step
            place = np.floor(np.einsum("mc,tcd->tmd", share, self.at[part]) / size - low).astype(int).reshape(-1, 3)
            found.append((np.ravel_multi_index(place.T, shape), part.repeat(len(share)), np.tile(share, (len(part), 1)),
                          (area[part] / len(share)).repeat(len(share))))
        return low, shape, *map(np.concatenate, zip(*found, strict=True))

    def colour(self, triangle, share):
        """Colours of points that are given by their triangle and their share of its three corners."""
        where, seen = np.einsum("pc,pcd->pd", share, self.uv[triangle]) % 1, np.empty((len(share), 3))
        for number, paint in enumerate(self.paints):
            mine = self.owner[triangle] == number
            seen[mine] = paint[(where[mine, 1] * paint.shape[0]).astype(int), (where[mine, 0] * paint.shape[1]).astype(int)]
        return seen

    def colour_near(self, points):
        """Colours of the places on the surface that are nearest to the points."""
        near, _, triangle, _ = zip(*(self.tree.find_nearest(point) for point in points.tolist()), strict=True)
        triangle = np.array(triangle)
        a, b, c = self.at[triangle].transpose(1, 0, 2)
        along, up, to = b - a, c - a, np.array(near) - a
        aa, ab, bb, ta, tb = ((x * y).sum(1) for x, y in ((along, along), (along, up), (up, up), (to, along), (to, up)))
        area = np.maximum(aa * bb - ab ** 2, 1e-20)
        second, third = np.clip((bb * ta - ab * tb) / area, 0, 1), np.clip((aa * tb - ab * ta) / area, 0, 1)
        return self.colour(triangle, np.stack([1 - second - third, second, third], 1))


class BuildTools:
    def picture(self, name, edge=.95):
        """An input picture as an array. Pixels less opaque than ``edge`` take their colour from the opaque ones beside
        them, so that a cut-out shows no dark or coloured rim."""
        loaded = bpy.data.images.load(str(self.inputs[name]))
        loaded.colorspace_settings.name, loaded.alpha_mode = "Non-Color", "CHANNEL_PACKED"  # The stored numbers, also of 16-bit files.
        width, height = loaded.size
        pixels = np.empty(width * height * 4, np.float32)
        loaded.pixels.foreach_get(pixels)
        bpy.data.images.remove(loaded)
        pixels = pixels.reshape(height, width, 4)[::-1].copy()
        solid = pixels[..., 3] >= edge
        if solid.any() and not solid.all():
            pixels[..., :3] = continued(pixels, solid)
        return pixels

    def model(self, name):
        """A GLB from the inputs as one plain object, named like the input and with its origin in the scene's: all parts at
        rest and at their place, with their materials, without bones, shape keys and clips."""
        before, clips = set(bpy.data.objects), set(bpy.data.actions)
        bpy.ops.import_scene.gltf(filepath=str(self.inputs[name]), disable_bone_shape=True)
        new = [obj for obj in bpy.data.objects if obj not in before]
        for obj in new:
            obj.animation_data_clear()
            if obj.is_property_set("gltf2_animation_rest"):  # The importer shows a moving part as its clip begins.
                obj.matrix_basis = Matrix(obj.gltf2_animation_rest)
                obj.property_unset("gltf2_animation_rest")
        bpy.context.view_layer.update()
        parts = [(obj, obj.matrix_world.copy()) for obj in new if obj.type == "MESH"]
        if not parts:
            raise ValueError(f"Input {name!r} holds no mesh")
        for obj, world in parts:
            obj.data = obj.data.copy()
            obj.shape_key_clear()
            obj.modifiers.clear()
            obj.data.transform(world)
            if world.determinant() < 0:
                obj.data.flip_normals()
            obj.parent, obj.matrix_world = None, Matrix()
        whole, parts = parts[0][0], [obj for obj, _ in parts]
        for other in [obj for obj in new if obj not in parts]:
            bpy.data.objects.remove(other)
        for clip in set(bpy.data.actions) - clips:
            bpy.data.actions.remove(clip)
        if len(parts) > 1:
            with bpy.context.temp_override(active_object=whole, selected_editable_objects=parts):
                bpy.ops.object.join()
        whole.name = name
        return whole

    def tileable(self, pixels, share=.12):
        """A surface picture whose opposite borders run into each other, so that it repeats without a seam. A little smaller."""
        for axis in (0, 1):
            whole = np.moveaxis(pixels, axis, 0)
            count, middle = max(1, round(len(whole) * share)), whole.mean((0, 1))
            start, end = whole[:count] - middle, whole[-count:] - middle
            fade = ((np.arange(count) + .5) / count).reshape(-1, *[1] * (whole.ndim - 1))
            # Where the borders have nothing in common a plain blend would look flat: keep the contrast.
            common = np.clip((start * end).mean() / max((start ** 2 + end ** 2).mean() / 2, 1e-9), 0, 1)
            both = (start * fade + end * (1 - fade)) / np.sqrt(fade ** 2 + (1 - fade) ** 2 + 2 * common * fade * (1 - fade))
            pixels = np.moveaxis(np.concatenate([both + middle, whole[count:-count]]), 0, axis)
        return np.clip(pixels, 0, 1)

    def normals(self, height, strength=2.):
        """A normal map from heights, white being high; also from a surface picture, whose brightness then stands for them.

        It repeats like its source. Neighbouring pixels of 0 and 1 make a slope of ``strength``.
        """
        height = np.asarray(height, float)
        height = height if height.ndim == 2 else height[..., :3].mean(2)
        right, down = ((np.roll(height, -1, axis) - np.roll(height, 1, axis)) / 2 * strength for axis in (1, 0))
        slope = np.stack([-right, down, np.ones_like(height)], 2)
        return slope / np.linalg.norm(slope, axis=2, keepdims=True) / 2 + .5

    def image(self, name, pixels, *, data=False):
        """A packed image from an array of 1, 3 or 4 channels. ``data`` for roughness, metalness and normal maps.

        The same picture given twice is one image, so that the file holds it once.
        """
        pixels = np.asarray(pixels, np.float32)
        pixels = pixels[..., None].repeat(3, 2) if pixels.ndim == 2 else pixels
        height, width, channels = pixels.shape
        full = np.ones((height, width, 4), np.float32)
        full[..., :channels] = np.clip(pixels, 0, 1)
        key, known = (data, full.shape, hashlib.sha256(full).digest()), vars(self).setdefault("pictures", {})
        if key in known:
            return known[key]
        made = known[key] = bpy.data.images.new(name, width, height, alpha=channels == 4)
        if data:
            made.colorspace_settings.name = "Non-Color"
        made.pixels.foreach_set(full[::-1].ravel())
        made.pack()
        return made

    def material(self, name, colour=None, *, image=None, cutoff=None, roughness=.6, metallic=0., normal=None, glow=0., nearest=False):
        """A material that survives the export. ``image``, ``roughness`` and ``normal`` (OpenGL) take arrays or images.

        ``colour`` tints an ``image``: several shades of one picture take no more room in the file than one.
        ``cutoff`` cuts the surface out where the picture's alpha is lower: it stays solid, sorts correctly and is visible
        from both sides. ``glow`` lets the colour shine by itself. ``nearest`` keeps the pixels of small pictures sharp.
        """
        made = bpy.data.materials.new(name)
        made.use_nodes = True
        nodes, links = made.node_tree.nodes, made.node_tree.links
        shader = nodes["Principled BSDF"]

        def texture(source, kind, data):
            node = nodes.new("ShaderNodeTexImage")
            node.image = source if isinstance(source, bpy.types.Image) else self.image(f"{name} {kind}", source, data=data)
            node.interpolation = "Closest" if nearest else "Linear"
            return node

        shader.inputs["Metallic"].default_value = metallic
        plain = (*linear((.8, .8, .8) if colour is None else colour), 1)
        shader.inputs["Base Color"].default_value = made.diffuse_color = plain
        if image is not None:
            paint = texture(image, "colour", False)
            seen = paint.outputs["Color"]
            if colour is not None:  # The exporter reads picture times plain colour as a glTF colour factor.
                tint = nodes.new("ShaderNodeMix")
                tint.data_type, tint.blend_type, tint.inputs[0].default_value = "RGBA", "MULTIPLY", 1
                links.new(seen, tint.inputs[6])
                tint.inputs[7].default_value, seen = plain, tint.outputs[2]
            links.new(seen, shader.inputs["Base Color"])
            if cutoff is not None:  # The exporter reads 1 - (alpha < cutoff) as a glTF alpha mask.
                below, keep = nodes.new("ShaderNodeMath"), nodes.new("ShaderNodeMath")
                below.operation, below.inputs[1].default_value = "LESS_THAN", cutoff
                keep.operation, keep.inputs[0].default_value = "SUBTRACT", 1
                links.new(paint.outputs["Alpha"], below.inputs[0])
                links.new(below.outputs[0], keep.inputs[1])
                links.new(keep.outputs[0], shader.inputs["Alpha"])
        if glow:
            shader.inputs["Emission Strength"].default_value = glow
            shader.inputs["Emission Color"].default_value = plain
            if image is not None:
                links.new(seen, shader.inputs["Emission Color"])
        if isinstance(roughness, (int, float)):
            shader.inputs["Roughness"].default_value = roughness
        else:  # glTF keeps roughness in the green channel.
            split = nodes.new("ShaderNodeSeparateColor")
            links.new(texture(roughness, "roughness", True).outputs["Color"], split.inputs[0])
            links.new(split.outputs[1], shader.inputs["Roughness"])
        if normal is not None:
            bump = nodes.new("ShaderNodeNormalMap")
            links.new(texture(normal, "normal", True).outputs["Color"], bump.inputs["Color"])
            links.new(bump.outputs[0], shader.inputs["Normal"])
        return made

    def mesh(self, name, vertices, faces, *, uv=None, by_corner=False, material=None, smooth=False):
        """A linked object from plain lists; ``uv`` has one row per vertex, or ``by_corner`` one per face corner in face order."""
        mesh = bpy.data.meshes.new(name)
        mesh.from_pydata([tuple(map(float, v)) for v in vertices], [], [tuple(map(int, f)) for f in faces])
        if uv is not None:
            uv = np.asarray(uv, np.float32)
            corners = np.empty(len(mesh.loops), np.int32)
            mesh.loops.foreach_get("vertex_index", corners)
            mesh.uv_layers.new(name="uv").data.foreach_set("uv", (uv if by_corner else uv[corners]).ravel())
        mesh.polygons.foreach_set("use_smooth", [smooth] * len(mesh.polygons))
        if material:
            mesh.materials.append(material)
        mesh.update()
        if mesh.validate():
            raise ValueError(f"{name}: faces repeat, collapse or use vertices that do not exist")
        obj = bpy.data.objects.new(name, mesh)
        bpy.context.scene.collection.objects.link(obj)
        return obj

    def sheet(self, name, pixels, place, *, cells=(40, 40), cutoff=.5, material=None):
        """The picture as a bent surface. ``place(u, v)`` returns x, y, z; u runs 0 to 1 from left to right, v from bottom to top.

        Cells without visible pixels are left out. Returns the object and one (u, v) row per vertex, for example for weights.
        """
        (columns, rows), (height, width) = cells, pixels.shape[:2]
        seen, faces, number = pixels[..., 3] >= cutoff, [], {}
        for r in range(rows):
            top, bottom = height * (rows - r - 1) // rows, height * (rows - r) // rows
            for c in range(columns):
                part = seen[max(0, top - 2):bottom + 2, max(0, width * c // columns - 2):width * (c + 1) // columns + 2]
                if part.mean() > .004:  # A few stray pixels are no part of the drawing.
                    faces.append([number.setdefault(key, len(number)) for key in ((c, r), (c + 1, r), (c + 1, r + 1), (c, r + 1))])
        if not faces:
            raise ValueError(f"{name}: the picture has no pixels above the cutoff; check its alpha")
        uv = np.array([(c / columns, r / rows) for c, r in number])
        material = material or self.material(name, image=pixels, cutoff=cutoff, roughness=.85)
        return self.mesh(name, [place(u, v) for u, v in uv.tolist()], faces, uv=uv, material=material, smooth=True), uv

    def plate(self, name, mask, width, thickness, *, bevel=0., tolerance=.4, material=None):
        """A closed solid with the outline and holes of a picture, such as its alpha. ``width`` metres for the picture's whole width.

        It stands upright facing -Y, centred on X and Y, with the picture's lower edge at Z = 0; the layout follows the picture.
        ``bevel`` slants the rim on both faces.
        """
        height, scale = mask.shape[0], width / mask.shape[1]
        rim = outlines(mask, tolerance)
        if not rim:
            raise ValueError(f"{name}: the picture has no closed area")
        core = inset(rim, mask.shape, bevel / scale, tolerance) if bevel else []
        points, edges, raised = [], [], []
        for ring, up in [(r, False) for r in rim] + [(r, True) for r in core]:
            edges += [(len(points) + i, len(points) + (i + 1) % len(ring)) for i in range(len(ring))]
            points += ring.tolist()
            raised += [up] * len(ring)
        flat, _, faces, came_from, _, _ = delaunay_2d_cdt([Vector(p) for p in points], edges, [], 1, 1e-4)
        flat, faces = np.array([tuple(p) for p in flat]), np.array([tuple(f) for f in faces])
        used, faces = np.unique(faces[within(flat[faces].mean(1), rim)], return_inverse=True)
        flat, faces, came_from = flat[used], faces.reshape(-1, 3), [came_from[i] for i in used]
        x, z = flat[:, 0] * scale - width / 2, (height - flat[:, 1]) * scale
        a, b, c = faces.T
        faces = np.where(((x[b] - x[a]) * (z[c] - z[a]) - (x[c] - x[a]) * (z[b] - z[a]) > 0)[:, None], faces, faces[:, ::-1])
        level = np.array([not bevel or not origin or any(raised[i] for i in origin) for origin in came_from])
        level |= within(flat, core) if core else False  # The tip of a narrow notch can reach into the face.
        depth = thickness / 2 - np.where(level, 0, bevel)
        sides = np.concatenate([faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]]])
        paired = {tuple(e) for e in sides.tolist()}
        sides = [(e[1], e[0], e[0] + len(flat), e[1] + len(flat)) for e in sides.tolist() if (e[1], e[0]) not in paired]
        vertices = np.concatenate([np.stack([x, -depth, z], 1), np.stack([x, depth, z], 1)])
        obj = self.mesh(name, vertices, [*faces.tolist(), *(faces[:, ::-1] + len(flat)).tolist(), *sides],
                        uv=np.stack([vertices[:, 0] / width + .5, vertices[:, 2] / (height * scale)], 1), material=material, smooth=True)
        solid = obj.data
        solid.set_sharp_from_angle(angle=math.radians(35))
        # The two faces stay flat to their edge, also where the slanted rim meets them at a small angle.
        plain = np.tile(level[faces].all(1), 2).repeat(3)
        edge, sharp = np.empty(len(solid.loops), np.int32), np.zeros(len(solid.edges), bool)
        solid.loops.foreach_get("edge_index", edge)
        solid.edges.foreach_get("use_edge_sharp", sharp)
        inner, every = (np.bincount(e, minlength=len(sharp)) for e in (edge[:len(plain)][plain], edge))
        solid.edges.foreach_set("use_edge_sharp", sharp | (inner > 0) & (inner < every))
        return obj

    def blocks(self, name, colours, size, *, material=None):
        """One cube per filled cell of an array (x, y, z, RGBA), alpha above one half meaning filled; hidden sides are left out.

        The array's first cell touches the origin; ``size`` is the side of a cube. A palette picture carries the exact colours.
        """
        corners, owners = sides(colours[..., 3] > .5)
        picture, uv = swatches(colours[tuple(owners.T)][:, :3])
        vertices, faces = np.unique(corners.reshape(-1, 3), axis=0, return_inverse=True)
        return self.mesh(name, vertices * size, faces.reshape(-1, 4), uv=uv.repeat(4, 0), by_corner=True,
                         material=material or self.material(name, image=picture, nearest=True))

    def voxels(self, obj, size):
        """A finished shape, such as a generated model, as cells for ``blocks``, in the colours its texture has there.

        Returns the array and the corner to use as the location of the blocks. Parts thinner than a cell are kept.
        """
        surface = Surface(obj)
        low, shape, place, triangle, share, amount = surface.scattered(size, 5)
        seen = surface.colour(triangle, share)
        # A cell gets the mean of the largest group of similar colours in it: a mixture would blur eyes and borders.
        group, index = np.unique(place * 125 + (seen * 5).astype(int).clip(0, 4) @ (25, 5, 1), return_inverse=True)
        total = np.bincount(index, amount)
        mean = np.stack([np.bincount(index, amount * seen[:, k]) for k in range(3)], 1) / np.maximum(total, 1e-20)[:, None]
        weight, colour = np.zeros(shape), np.zeros((*shape, 3))
        weight.reshape(-1)[place[amount > 0]] = 1
        rising = np.argsort(total)  # The largest group of a cell comes last and stays.
        colour.reshape(-1, 3)[group[rising] // 125] = mean[rising]
        outside = beyond(weight > 0, 2)
        rim = grown(outside) & ~outside  # Here the surface decides; what lies behind is filled.
        filled = ~outside & ~rim
        for cell in np.argwhere(rim).tolist():
            middle = Vector([(low[k] + cell[k] + .5) * size for k in range(3)])
            near, normal, _, _ = surface.tree.find_nearest(middle)
            if (middle - near).dot(normal) < 0:
                filled[tuple(cell)] = True
            elif (behind := surface.tree.ray_cast(near - normal * size * .001, -normal, size)[0]) is not None:
                inside = (near + behind) / 2 / size  # Thinner than a cell: keep the cell that holds its middle.
                filled[tuple(math.floor(inside[k] - low[k] + 1e-3) for k in range(3))] = True
        while (filled & (weight == 0)).any():  # Cells below the surface take the colour next to them.
            empty, total, count = weight == 0, colour.copy(), weight.copy()
            for axis in range(3):
                for step in (-1, 1):
                    total, count = total + np.roll(colour, step, axis), count + np.roll(weight, step, axis)
            colour[empty], weight[empty] = total[empty], count[empty]
        cells = np.concatenate([colour / np.maximum(weight, 1e-12)[..., None], filled[..., None]], 3)
        return cells, tuple(float(value) * size for value in low)

    def facets(self, name, obj, triangles, *, grain=160, detail=.25):
        """A finished shape, such as a generated model, rebuilt as one closed skin of that many flat faces, each in the
        main colour that the texture has there.

        What differs from that colour by more than ``detail``, such as eyes and markings, stays painted on the face; 2
        leaves plain faces. Nothing gets thinner than the longest side divided by ``grain``.
        """
        surface = Surface(obj)
        size = float(np.ptp(surface.at, (0, 1)).max() / grain)
        low, shape, place, *_ = surface.scattered(size, 3)
        crossed = np.zeros(shape, bool)
        crossed.reshape(-1)[place] = True
        # A surface with gaps has no inside for the remesher, and cloth or open sheets would vanish: cells give them a body.
        body = ~crossed & ~beyond(crossed, grain // 40)
        body |= crossed & ~grown(grown(grown(body)))
        inner, corners = (sides(body)[0] + low) * size, len(surface.at) * 3
        # It looks at multiples of its cell size only: half a cell further these are the middles of the cells.
        made = self.mesh(name, np.concatenate([surface.at.reshape(-1, 3), inner.reshape(-1, 3)]) + size / 2,
                         [*np.arange(corners).reshape(-1, 3), *np.arange(corners, corners + len(inner) * 4).reshape(-1, 4)])

        settled(made, "REMESH", mode="VOXEL", voxel_size=size)
        made.data.transform(Matrix.Translation([-size / 2] * 3))
        settled(made, "DECIMATE", ratio=min(1, triangles / len(made.data.loop_triangles)), use_collapse_triangulate=True)
        mesh = made.data
        mesh.name = name
        corner = np.array([mesh.vertices[index].co for face in mesh.polygons for index in face.vertices]).reshape(-1, 3, 3)
        i, j = np.mgrid[:5, :5].reshape(2, -1)
        share = np.stack([i + 1 / 3, j + 1 / 3, 13 / 3 - i - j], 1)[i + j < 5] / 5
        seen = surface.colour_near(np.einsum("mc,tcd->tmd", share, corner).reshape(-1, 3)).reshape(-1, len(share), 3)
        alike = np.linalg.norm(seen[:, :, None] - seen[:, None], axis=3) < .16
        alike = alike[np.arange(len(seen)), alike.sum(2).argmax(1)][..., None]  # The largest group of similar colours.
        main = (seen * alike).sum(1) / alike.sum(1)
        picture, uv = swatches(main)
        uv = uv.repeat(3, 0).reshape(-1, 3, 2)
        mesh.materials.clear()
        mesh.materials.append(self.material(name, image=picture, nearest=True))
        special = np.flatnonzero((np.linalg.norm(seen - main[:, None], axis=2) > detail).any(1))
        if len(special):
            # Each of these faces gets a square of an own picture and fills one half of it. The other half mirrors the
            # first, so that nothing foreign shows at the edge.
            cell, side = 40, math.ceil(math.sqrt(len(special)))
            down, along = (np.mgrid[:cell, :cell] - 1.5) / (cell - 4)
            over = np.maximum(along + down - 1, 0)
            down, along = down - over, along - over
            share = np.stack([1 - along - down, along, down], 2).reshape(-1, 3)
            painting = np.ones((side * cell, side * cell, 3))
            for number, face in enumerate(special.tolist()):
                shown = surface.colour_near(share @ corner[face]).reshape(cell, cell, 3)
                other = np.pad(np.linalg.norm(shown - main[face], axis=2) > detail, 1, mode="edge")
                other = np.lib.stride_tricks.sliding_window_view(other, (3, 3)).mean((2, 3)) > .5  # Without single specks.
                y, x = (cell * place for place in divmod(number, side))
                painting[y:y + cell, x:x + cell] = np.where(other[..., None], shown, main[face])
                uv[face] = (np.array([(2, 2), (cell - 2, 2), (2, cell - 2)]) + (x, y)) / (side * cell) * (1, -1) + (0, 1)
            mesh.materials.append(self.material(f"{name} painted", image=painting))
        for layer in list(mesh.uv_layers):
            mesh.uv_layers.remove(layer)
        mesh.uv_layers.new(name="uv").data.foreach_set("uv", uv.astype(np.float32).ravel())
        mesh.polygons.foreach_set("material_index", np.isin(np.arange(len(uv)), special).astype(np.int32))
        mesh.polygons.foreach_set("use_smooth", [False] * len(mesh.polygons))
        return made

    def worn(self, name, parts, triangles, *, cut=(), grain=.015, chip=1., rough=.006, seed=0, material=None):
        """Simple closed solids as one old, used body: merged, with broken and rounded edges and an uneven skin.

        ``parts`` and the ``cut`` solids, which are taken away, disappear. ``grain`` is the smallest step in metres; a
        recess or a gap has to be several times as large. ``chip`` says how much of the edges is gone, ``rough`` how far
        the skin moves in metres. The result lies in scene coordinates with its origin in the scene's.
        """
        bpy.context.view_layer.update()
        made, cut = solids(name, list(parts)), [solids(f"{name}: cut {i}", [solid]) for i, solid in enumerate(cut)]
        size = np.ptp(places(made.data), 0)
        if grain <= 0 or np.prod(size / grain + 1) > 6e7:
            raise ValueError(f"{name}: {max(size):.2f} m in steps of {grain} m is too fine; use a larger grain or smaller bodies")
        settled(made, "REMESH", mode="VOXEL", voxel_size=grain)  # Merged first: a cut through overlapping solids tears.
        for solid in cut:
            settled(made, "BOOLEAN", operation="DIFFERENCE", object=solid, solver="EXACT")
        for solid in cut:
            bpy.data.objects.remove(solid)
        if cut:
            settled(made, "REMESH", mode="VOXEL", voxel_size=grain)
        if not made.data.polygons:
            raise ValueError(f"{name}: nothing is left; are the parts thicker than the grain of {grain} m?")
        sharp, normal = places(made.data), places(made.data, "normal")
        settled(made, "SMOOTH", factor=.5, iterations=14)
        soft, off, result = places(made.data), Vector((7.3, 3.1, 1.7)) * (seed + 1), np.empty_like(sharp)
        for index, point in enumerate(sharp.tolist()):
            at = Vector(point)
            gone = min(1, max(.12, (noise.noise(at * 6 + off) * .9 + noise.noise(at * 15 + off) * .5 + .18) * 1.9 * chip))
            swell = noise.noise(at * 2.2 + off) * 1.3 + noise.noise(at * 11 + off) * .7
            result[index] = sharp[index] + (soft[index] - sharp[index]) * gone + normal[index] * swell * rough
        made.data.vertices.foreach_set("co", result.ravel())
        made.data.update()
        made.data.calc_loop_triangles()
        settled(made, "DECIMATE", ratio=min(1, triangles / len(made.data.loop_triangles)), use_collapse_triangulate=True)
        mesh = made.data
        mesh.name = name
        mesh.polygons.foreach_set("use_smooth", [True] * len(mesh.polygons))
        mesh.set_sharp_from_angle(angle=math.radians(42))
        if material:
            mesh.materials.clear()
            mesh.materials.append(material)
        return made

    def weathered(self, objects, *, dirt=1., moss=0., seed=0):
        """Shade in corners, dirt near the ground and moss where rain stays, as colours of the points.

        They multiply each material's colour or picture, need no picture of their own and reach every engine as glTF's
        COLOR_0. Give all objects that touch each other in one call, standing on Z = 0. Only points carry a colour: a
        large flat face needs some in between. Modifiers are applied first.
        """
        objects = list(objects)
        bpy.context.view_layer.update()
        at, faces = [], []
        for obj in objects:
            if obj.type != "MESH":
                raise ValueError(f"{obj.name}: only a mesh can be weathered; convert a curve or a text first")
            if not obj.material_slots or any(slot.material is None or not slot.material.use_nodes for slot in obj.material_slots):
                raise ValueError(f"{obj.name}: give it its materials before weathering it")
            if obj.data.shape_keys or any(tool.type == "ARMATURE" for tool in obj.modifiers):
                raise ValueError(f"{obj.name}: weather it before adding shape keys or bones")
            if obj.modifiers:
                settled(obj)
            elif obj.data.users > 1:  # Copies of one mesh stand in different places.
                obj.data = obj.data.copy()
            start = len(at)
            at += [obj.matrix_world @ v.co for v in obj.data.vertices]
            faces += [[start + i for i in face.vertices] for face in obj.data.polygons]
        tree, off, start = BVHTree.FromPolygons(at, faces), Vector((5.1, 2.3, 1.)) * (seed + 1), 0
        for obj in objects:
            turn, colours = obj.matrix_world.to_3x3().inverted_safe().transposed(), np.empty((len(obj.data.vertices), 3))
            for vertex in obj.data.vertices:
                point, normal, hidden, seen = at[start + vertex.index], (turn @ vertex.normal).normalized(), 0., 0.
                for way in AROUND:
                    share = way.dot(normal)
                    if share <= .05:
                        continue
                    seen += share
                    distance = tree.ray_cast(point + normal * .006, way, .6)[3]
                    if distance is not None:
                        hidden += share * (1 - distance / .6)
                    elif way.z < .2 and point.z < .25:
                        hidden += share * .5
                broad, fine = noise.noise(point * 1.7 + off), noise.noise(point * 6.5 + off)
                light = 1 - .62 * min(1, hidden / max(seen, 1e-6) * 1.25)
                low = min(1, max(0, 1 - point.z / .38) * (.6 + .5 * fine))
                value = light * (.9 + .10 * broad + .07 * fine) * (1 - .34 * min(1, dirt) * max(0, low))
                wet = max(0, normal.z) ** 1.5 * .85 + max(0, 1 - point.z / .5) * .55 + broad * .75 + fine * .35 - .5
                green = moss * min(1, max(0, wet * 1.9))
                colours[vertex.index] = value * (1 - green + MOSS * green)
            point_colours(obj, colours)
            start += len(obj.data.vertices)
            for slot in obj.material_slots:
                takes_weather(slot.material)

    def tile_uv(self, obj, metres):
        """Lay a repeating picture that covers ``metres`` over the object from six sides, at the same scale everywhere."""
        bpy.context.view_layer.update()  # A location set just before is not in the matrix yet.
        mesh, world = obj.data, np.array(obj.matrix_world)
        layer = mesh.uv_layers.active or mesh.uv_layers.new(name="uv")
        at = np.array([world[:3, :3] @ v.co + world[:3, 3] for v in mesh.vertices])
        for face in mesh.polygons:
            normal = world[:3, :3] @ np.array(face.normal)
            axis = int(np.argmax(np.abs(normal)))
            for loop in face.loop_indices:
                x, y, z = at[mesh.loops[loop].vertex_index]
                along = math.copysign(1, normal[axis])
                layer.data[loop].uv = {0: (along * y, z), 1: (-along * x, z), 2: (x, along * y)}[axis]
                layer.data[loop].uv /= metres
        return obj

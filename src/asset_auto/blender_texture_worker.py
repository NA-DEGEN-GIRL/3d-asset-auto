"""Re-encode pictures and render a finished GLB beside its packed copy. Started by texture_pack."""

import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

import blender_character_worker as character
import blender_worker as static
import bpy
import numpy as np
from mathutils import Vector


def pixels(image):
    values = np.empty(image.size[0] * image.size[1] * 4, np.float32)
    image.pixels.foreach_get(values)
    return values.reshape(image.size[1], image.size[0], 4)


def shrunk(values, size, role):
    """The picture at a smaller (width, height): every new pixel is the mean of the whole area it covers.

    Colours are averaged as light and weighted by their alpha, directions of a normal map keep their length.
    """
    def share(old, new):
        edge, pixel = np.arange(new + 1) * old / new, np.arange(old)
        covered = np.minimum(edge[1:, None], pixel + 1) - np.maximum(edge[:-1, None], pixel)
        return (np.maximum(covered, 0) * new / old).astype(np.float32)

    def mean(array):
        return np.einsum("yr,rxc->yxc", down, np.einsum("xs,rsc->rxc", across, array, optimize=True), optimize=True)

    down, across = share(values.shape[0], size[1]), share(values.shape[1], size[0])
    alpha, rgb = mean(values[..., 3:]), values[..., :3]
    if role in ("colour", "cut-out"):
        light = np.where(rgb <= .04045, rgb / 12.92, ((rgb + .055) / 1.055) ** 2.4)
        plain = mean(light)
        seen = mean(light * values[..., 3:]) / np.maximum(alpha, 1e-6) if role == "cut-out" else plain
        light = np.where(alpha > 1e-3, seen, plain)
        rgb = np.where(light <= .0031308, light * 12.92, 1.055 * np.maximum(light, 1e-9) ** (1 / 2.4) - .055)
    elif role == "normal":
        way = mean(rgb * 2 - 1)
        rgb = way / np.maximum(np.linalg.norm(way, axis=2, keepdims=True), 1e-6) / 2 + .5
    else:
        rgb = mean(rgb)
    return np.concatenate([rgb, alpha], 2).astype(np.float32)


def save(path, values, quality):
    """JPEG, or PNG where the picture needs its alpha.

    Blender's own JPEG halves the resolution of everything but brightness, which leaves stains on smooth metal.
    """
    import OpenImageIO as oiio  # Comes with Blender.

    channels = 4 if path.suffix == ".png" else 3
    rows = np.ascontiguousarray((values[::-1, :, :channels] * 255).round().clip(0, 255).astype(np.uint8))
    spec = oiio.ImageSpec(rows.shape[1], rows.shape[0], channels, "uint8")
    if channels == 4:
        spec.attribute("oiio:UnassociatedAlpha", 1)
        spec.attribute("png:compressionLevel", 9)
    else:
        spec.attribute("Compression", f"jpeg:{quality}")
        spec.attribute("jpeg:subsampling", "4:4:4")
    out = oiio.ImageOutput.create(str(path))
    if not out or not out.open(str(path), spec) or not out.write_image(rows) or not out.close():
        raise RuntimeError(f"Could not write {path}: {oiio.geterror()}")


def encode(task):
    image = bpy.data.images.load(task["file"])
    image.colorspace_settings.name, image.alpha_mode = "Non-Color", "CHANNEL_PACKED"  # Stored numbers, no colour management.
    values, before = pixels(image), list(image.size)
    if not all(before):
        raise ValueError(f"Picture {task['name']} cannot be read")
    result = {key: task[key] for key in ("image", "name", "role")} | {"pixels_before": before, "pixels": before}
    if task["keep"] or max(before) <= 64:  # So small a picture is a palette or a flat colour, and weighs nothing.
        return result
    scale = min(1, (task["limit"] or max(before)) / max(before))
    size = [max(1, round(side * scale)) for side in before]
    # A cut-out needs its alpha, so it stays a PNG.
    alpha = task["alpha"] and float(values[..., 3].min()) < 1
    if size != before:
        values = shrunk(values, size, task["role"])
    target = Path(task["target"]).with_suffix(".png" if alpha else ".jpg")
    save(target, values, task["quality"])
    again = bpy.data.images.load(str(target))
    again.colorspace_settings.name, again.alpha_mode = "Non-Color", "CHANNEL_PACKED"
    change = float(np.abs(pixels(again)[..., :3] - values[..., :3]).mean() * 255)
    for done in (image, again):
        bpy.data.images.remove(done)
    return result | {"pixels": size, "file": str(target), "type": "image/png" if alpha else "image/jpeg",
                     "mean_change": round(change, 2)}


def fullest(scene, camera, share):
    """The place in the picture whose close view shows the most surface, as a shift of the camera."""
    graph, turn, steps = bpy.context.evaluated_depsgraph_get(), camera.matrix_world.to_3x3(), 24
    grid = (np.arange(steps) + .5) / steps - .5
    hits = np.array([[scene.ray_cast(graph, camera.matrix_world @ Vector((x * camera.data.ortho_scale, y * camera.data.ortho_scale, 0)),
                                     turn @ Vector((0, 0, -1)))[0] for x in grid] for y in grid], float)
    size, best = round(steps * share), None
    for row in range(steps - size + 1):
        for column in range(steps - size + 1):
            x, y = (grid[start:start + size].mean() for start in (column, row))
            score = hits[row:row + size, column:column + size].mean() - .2 * math.hypot(x, y)
            if best is None or score > best[0]:
                best = score, x, y
    return turn @ Vector((best[1], best[2], 0)) * camera.data.ortho_scale


def views(request):
    out = Path(request["output"])
    for prefix, file in (("before-", request["before"]), ("", request["after"])):
        character.load_character(file)
        static.meshes = character.meshes
        static.render_views(out, render=False)
        scene, camera = bpy.context.scene, bpy.context.scene.camera
        low, high = static.bounds(character.meshes())
        center, extent = (low + high) / 2, max(high - low)
        whole = camera.data.ortho_scale
        for name, direction, share in (("front", (0, -4, .4), 1), ("perspective", (3, -4, 2.5), 1), ("detail", (1.2, -4, .9), .3)):
            camera.data.ortho_scale = whole
            camera.location = center + Vector(direction) * extent
            camera.rotation_euler = (center - camera.location).to_track_quat("-Z", "Y").to_euler()
            if share < 1:
                bpy.context.view_layer.update()
                camera.location += fullest(scene, camera, share)
                camera.data.ortho_scale = whole * share
            scene.render.filepath = str(out / f"{prefix}{name}.png")
            bpy.ops.render.render(write_still=True)


def main():
    path = Path(sys.argv[sys.argv.index("--") + 1])
    request = json.loads(path.read_text(encoding="utf-8"))
    if request["operation"] == "encode":
        character.empty_scene()
        (path.parent / "encoded.json").write_text(json.dumps([encode(task) for task in request["pictures"]]), encoding="utf-8")
    else:
        views(request)


if __name__ == "__main__":
    main()

"""Picture sheets, crosses and grids for direct.py; needs only Blender's bpy and numpy.

blender --background --factory-startup --python pictures.py -- WORK_FOLDER
Writes grid_N.png: the reference, close-ups first, under a grid whose numbers are its pixels.
"""

import json
import sys
from pathlib import Path

import bpy
import numpy as np


def pixels(path, box=None, back=(.74, .74, .74)):
    """Rows from the top, RGB over the background colour, optionally one box of the picture."""
    image = bpy.data.images.load(str(path), check_existing=False)
    w, h = image.size
    data = np.empty(w * h * 4, dtype=np.float32)
    image.pixels.foreach_get(data)
    bpy.data.images.remove(image)
    data = data.reshape(h, w, 4)[::-1]
    data = data[..., :3] * data[..., 3:] + np.array(back) * (1 - data[..., 3:])
    return data[box[1]:box[3], box[0]:box[2]] if box else data


def scaled(data, tall):
    """Resize to a height by averaging or interpolating along both axes."""
    for axis, count in ((0, tall), (1, max(1, round(data.shape[1] * tall / data.shape[0])))):
        old = data.shape[axis]
        edges = np.linspace(0, old, count + 1)
        if count < old:
            total = np.concatenate([np.zeros_like(data.take([0], axis)), np.cumsum(data, axis, dtype=np.float64)], axis)
            below = np.minimum(edges.astype(int), old - 1)
            part = (edges - below).reshape([-1 if i == axis else 1 for i in range(3)])
            at = total.take(below, axis) * (1 - part) + total.take(below + 1, axis) * part
            data = np.diff(at, axis=axis) * count / old
        else:
            spot = np.clip((edges[:-1] + edges[1:]) / 2 - .5, 0, old - 1)
            below = np.minimum(spot.astype(int), max(old - 2, 0))
            part = (spot - below).reshape([-1 if i == axis else 1 for i in range(3)])
            data = data.take(below, axis) * (1 - part) + data.take(np.minimum(below + 1, old - 1), axis) * part
    return data


def sheet(path, rows, tall):
    """Rows of pictures at one height, left to right, on a dark sheet."""
    lines = []
    for row in rows:
        tiles = [scaled(tile, tall) for tile in row]
        gap = np.full((tall, 8, 3), .1)
        lines.append(np.concatenate([part for tile in tiles for part in (tile, gap)][:-1], axis=1))
    wide = max(line.shape[1] for line in lines)
    page = np.full((len(lines) * (tall + 8) - 8, wide, 3), .1)
    for index, line in enumerate(lines):
        page[index * (tall + 8):index * (tall + 8) + tall, :line.shape[1]] = line
    image = bpy.data.images.new("sheet", wide, page.shape[0], alpha=False)
    image.pixels.foreach_set(np.dstack([page, np.ones(page.shape[:2])])[::-1].astype(np.float32).ravel())
    image.filepath_raw, image.file_format = str(path), "PNG"
    image.save()
    bpy.data.images.remove(image)


DIGITS = [[[int(bit) for bit in row] for row in rows.split()] for rows in (
    "111 101 101 101 111", "010 110 010 010 111", "111 001 111 100 111", "111 001 111 001 111", "101 101 111 001 001",
    "111 100 111 001 111", "111 100 111 101 111", "111 001 001 010 010", "111 101 111 101 111", "111 101 111 001 111")]


def number(page, value, x, y, colour=(1, 1, 1)):
    """A number in block digits, 11 by 15 pixels each, with its top left corner at x, y."""
    for index, digit in enumerate(str(value)):
        block = np.kron(DIGITS[int(digit)], np.ones((3, 3))) > 0
        part = page[max(0, y):, max(0, x) + index * 12:][:15, :9]
        part[block[:part.shape[0], :part.shape[1]]] = colour


def crossed(data, box, spots, tall):
    """Part of the reference with a green numbered cross on every point."""
    page, k = scaled(data, tall).copy(), tall / (box[3] - box[1])
    for index, (px, py) in spots.items():
        x, y = round((px - box[0]) * k), round((py - box[1]) * k)
        for colour, half in (((0, 0, 0), 2), ((.1, 1, .2), 1)):
            for step in range(-9, 10):
                for down in (step, -step):
                    page[max(0, y + down - half + 1):y + down + half, max(0, x + step - half + 1):x + step + half] = colour
        number(page, index, min(x + 13, page.shape[1] - 23), y - 5, (0, 0, 0))
        number(page, index, min(x + 12, page.shape[1] - 24), y - 6, (.1, 1, .2))
    return page


def ruled(data, box, tall):
    """Part of the build under a grid whose numbers are pixels of the reference."""
    page, k, side, top = scaled(data, tall).copy(), tall / (box[3] - box[1]), 56, 24
    gap = next(v for v in (5, 10, 20, 50, 100, 200, 500, 1000) if (box[2] - box[0]) / v <= 14)
    frame = np.full((page.shape[0] + top, page.shape[1] + side, 3), .1)
    for axis in (0, 1):
        for value in range(-(-box[axis] // gap) * gap, box[axis + 2], gap):
            at = min(round((value - box[axis]) * k), page.shape[1 - axis] - 1)
            line = page[:, at:at + 1] if axis == 0 else page[at:at + 1]
            line[:] = line * .45 + np.array([0, .47, .55])
            number(frame, value, *((at + side - 6 * len(str(value)), 4) if axis == 0 else (4, at + top - 7)))
    frame[top:, side:] = page
    return frame


def closeups(cfg):
    """The boxes of the close-ups and, last, of the whole reference."""
    return [*cfg["crops"].values(), [0, 0, *cfg["size"]]]


def height_for(box):
    return 900 if box[3] - box[1] > box[2] - box[0] else 640


if __name__ == "__main__":
    work = Path(sys.argv[sys.argv.index("--") + 1])
    cfg = json.loads((work / "direct.json").read_text(encoding="utf-8-sig"))
    for index, box in enumerate(closeups(cfg), 1):
        page = ruled(pixels(work / cfg["reference"], box), box, height_for(box))
        sheet(work / f"grid_{index}.png", [[page]], page.shape[0])

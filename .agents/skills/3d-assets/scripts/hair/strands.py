"""AnyHair strands and a small wind simulation. Runs in the AnyHair environment, called by hair.py.

solve:    hair mesh -> strands.npz (points, radii and source colours in the mesh's own Z-up space)
simulate: strands.npz + body.npz -> positions/NNNN.npy, one file per frame

About 3,000 lead strands are simulated as position-based chains that hold their combed shape, bend with
gusts and slide over the body; every other strand follows its nearest leads. This is authored motion for
rendered shots, not AnyHair's own physics.
"""

import json
import sys
import time
from pathlib import Path

import numpy as np

JOINTS = 20
LEADS = 3000
SUBSTEPS = 6
# Stiffness, drag and gust sizes were tuned on a head with this skull radius; other sizes are rescaled to it.
REFERENCE_SKULL = 0.2667
WIND_SPEED = 6.2


def solve(cache, hair, shot):
    from anyhair.mesh_io import load_mesh
    from anyhair.model import solve_groom_mesh

    # AnyHair's STANDARD density; its own default is the heavier 64,000-strand HERO.
    config = {"front_axis": shot["front_axis"], "auto_budget": False, "strand_count": 42000,
              "points_per_strand": 28, "thread_count": shot["threads"]}
    groom = solve_groom_mesh(load_mesh(hair), config, full_fields=False)
    offsets, guides = groom.curves["offsets"], np.asarray(groom.curves["groom_guide"]).ravel()
    first = int(np.count_nonzero(guides))  # Guides lead the array; the rendered strands follow.
    span = slice(int(offsets[first]), int(offsets[-1]))
    np.savez(cache / "strands.npz", points=groom.points["positions_xyz"][span].astype(np.float32),
             radius=np.asarray(groom.points["radius"]).ravel()[span].astype(np.float32),
             color=groom.points["source_color_rgba"][span, :3].astype(np.float32),
             lengths=np.diff(offsets[first:]).astype(np.int32),
             scalp=groom.scalp["positions_xyz"].astype(np.float32), scalp_faces=groom.scalp["triangle_indices"],
             scale=groom.stats["skull_radius_world"] / REFERENCE_SKULL)
    print("strands", len(offsets) - 1 - first, "skull radius", round(groom.stats["skull_radius_world"], 4),
          flush=True)


class Body:
    """Signed distance to the character on a grid, in simulation units."""

    def __init__(self, distance, low, step):
        self.low, self.step, self.shape = low, step, np.array(distance.shape)
        # Blender's nearest-face sign is unreliable on open or overlapping parts, so flood the air from
        # above: whatever it cannot reach is inside.
        surface = np.abs(distance) < 0.62 * step
        air = np.zeros_like(surface)
        air[:, :, -1] = ~surface[:, :, -1]
        while True:
            grown = air.copy()
            for axis in range(3):
                to, source = np.moveaxis(grown, axis, 0), np.moveaxis(air, axis, 0)
                to[1:] |= source[:-1]
                to[:-1] |= source[1:]
            grown &= ~surface
            if grown.sum() == air.sum():
                break
            air = grown
        signed = np.where(air | (surface & (distance > 0)), np.abs(distance), -np.abs(distance))
        self.values = signed.astype(np.float32).ravel()
        self.gradient = np.stack(np.gradient(signed, step), -1).astype(np.float32).reshape(-1, 3)

    def __call__(self, points):
        """Distance and outward direction at each point."""
        position = np.clip((points - self.low) / self.step, 0, self.shape - 1.001)
        cell = position.astype(np.int32)
        part = position - cell
        row, column = self.shape[1] * self.shape[2], self.shape[2]
        base = cell[..., 0] * row + cell[..., 1] * column + cell[..., 2]
        distance = 0
        for i in (0, 1):
            for j in (0, 1):
                for k in (0, 1):
                    weight = np.abs(1 - i - part[..., 0]) * np.abs(1 - j - part[..., 1])
                    distance = distance + self.values[base + i * row + j * column + k] * (
                        weight * np.abs(1 - k - part[..., 2]))
        return distance, unit(self.gradient[base])

    def push_out(self, points, clearance):
        distance, outward = self(points)
        return points + outward * np.clip(clearance - distance, 0, 0.03)[..., None]


def unit(vectors):
    return vectors / np.maximum(np.linalg.norm(vectors, axis=-1, keepdims=True), 1e-6)


def carry_bend(rest, current, vectors):
    """Turn vectors by the smallest rotation that takes the rest direction to the current one."""
    axis = np.cross(rest, current)
    turned = np.cross(axis, vectors)
    cosine = np.sum(rest * current, -1, keepdims=True)
    return vectors + turned + np.cross(axis, turned) / np.maximum(1 + cosine, 0.15)


def nearest(shapes, others, count, skip_self=False):
    """The closest combed shapes among others, with inverse-distance weights."""
    shapes, others = shapes.reshape(len(shapes), -1), others.reshape(len(others), -1)
    skip, squares, indices, weights = int(skip_self), (others**2).sum(1), [], []
    for start in range(0, len(shapes), 4000):
        block = shapes[start:start + 4000]
        gap = (block**2).sum(1)[:, None] + squares - 2 * block @ others.T
        found = np.argpartition(gap, count + skip, 1)[:, :count + skip]
        gap = np.take_along_axis(gap, found, 1)
        order = np.argsort(gap, 1)[:, skip:]
        weight = 1 / (np.maximum(np.take_along_axis(gap, order, 1), 0) / JOINTS + 2e-5)
        indices.append(np.take_along_axis(found, order, 1))
        weights.append(weight / weight.sum(1, keepdims=True))
    return np.concatenate(indices), np.concatenate(weights).astype(np.float32)


def resample(points, lengths):
    """Evenly spaced joints per strand, and where each original point sits between them."""
    count, starts = len(lengths), np.r_[0, np.cumsum(lengths)[:-1]]
    strand = np.repeat(np.arange(count), lengths)
    arc = np.r_[0, np.linalg.norm(np.diff(points, axis=0), axis=1)]
    arc[starts] = 0
    arc = np.cumsum(arc)
    arc -= arc[starts][strand]
    total = np.maximum(arc[starts + lengths - 1], 1e-5)
    place = (arc / total[strand] * (JOINTS - 1)).astype(np.float32)
    joints = np.empty((count, JOINTS, 3), np.float32)
    key = strand * float(JOINTS) + place * (1 - 1e-6)
    for joint in range(JOINTS):
        target = np.arange(count) * float(JOINTS) + joint * (1 - 1e-6)
        left = np.clip(np.searchsorted(key, target, "right") - 1, starts, starts + lengths - 2)
        blend = np.clip((target - key[left]) / np.maximum(key[left + 1] - key[left], 1e-9), 0, 1)[:, None]
        joints[:, joint] = points[left] * (1 - blend) + points[left + 1] * blend
    return joints, total, strand, place


def wind_at(points, moment, towards, speed, seconds):
    """Breeze, one strong gust, then calm. Fronts travel with the wind and neighbours move together."""
    fraction = np.array([0.06, 0.16, 0.41, 0.53, 0.68, 0.80]) * seconds
    ramp = float(np.interp(moment, fraction, [0, 0.46, 0.46, 1, 1, 0.03]))
    x, y, z = points[..., 0], points[..., 1], points[..., 2]
    along = x * towards[0] + y * towards[1]
    gust = (0.66 + 0.26 * np.sin(2 * np.pi * (0.50 * moment - along * 0.40))
            + 0.14 * np.sin(2 * np.pi * (1.15 * moment - along * 0.8 + 0.3) + z * 2))
    a = np.sin(5 * z - 6 * moment + 3 * x)
    b = np.sin(6 * y + 4 * z - 8 * moment + 1.7)
    c = np.sin(5 * x - 6 * z - 7 * moment + 0.6)
    flow = np.stack([towards[0] * gust + 0.10 * a + 0.05 * c, towards[1] * gust + 0.10 * b,
                     0.05 * gust + 0.13 * c + 0.06 * a], -1)
    return (ramp * speed * flow).astype(np.float32)


def simulate(cache, shot):
    data, grid = np.load(cache / "strands.npz"), np.load(cache / "body.npz")
    scale, placed, lengths = float(data["scale"]), grid["placed"], data["lengths"]
    body = Body(grid["distance"] / scale, grid["low"].astype(np.float32) / scale, float(grid["step"]) / scale)
    points = placed.astype(np.float32) / scale
    rest, total, strand, place = resample(points, lengths)
    bones = np.diff(rest, axis=1)
    bone_length = np.linalg.norm(bones, axis=2, keepdims=True)
    direction = bones / np.maximum(bone_length, 1e-7)
    # Strands combed inside the surface keep that depth instead of being pushed out at the first step.
    clearance = np.minimum(body(rest)[0] - 0.002, 0.004)

    random = np.random.default_rng(3)
    long_enough = np.flatnonzero(total > 0.12)
    leads = np.sort(random.choice(long_enough, min(LEADS, len(long_enough)), False))
    follow, follow_weight = nearest(rest, rest[leads], 4)
    lead_rest, lead_direction, lead_length = rest[leads], direction[leads], bone_length[leads]
    lead_clearance = clearance[leads]
    beside, beside_weight = nearest(lead_rest, lead_rest, 8, True)
    from_root = (np.linspace(0, 1, JOINTS)[None] * total[leads][:, None]).astype(np.float32)
    variation = np.clip(random.normal(size=(len(leads), 1)), -2, 2).astype(np.float32)
    # Firm at the scalp, loose at the ends.
    firmness = (900 * np.exp(-from_root / 0.05) + 14 * np.exp(-from_root / 0.28) + 3.0)[..., None]
    drag = (3.2 * np.clip((from_root - 0.02) / 0.14, 0, 1) * (1 + 0.08 * variation))[..., None]
    sag = np.array([0, 0, -5.5], np.float32) * np.clip(from_root / 0.25, 0, 1)[..., None]

    output = cache / "positions"
    output.mkdir(exist_ok=True)
    for stale in output.glob("*.npy"):
        stale.unlink()
    towards, speed, step = shot["blows_towards"], WIND_SPEED * shot["strength"], 1 / shot["fps"] / SUBSTEPS
    now, velocity, moment, began = lead_rest.copy(), np.zeros_like(lead_rest), 0.0, time.time()
    for frame in range(round(shot["seconds"] * shot["fps"])):
        for _ in range(SUBSTEPS):
            moment += step
            velocity += step * drag * (wind_at(now, moment, towards, speed, shot["seconds"]) - velocity)
            velocity *= np.exp(-1.4 * step)
            velocity += 0.22 * ((velocity[beside] * beside_weight[..., None, None]).sum(1) - velocity)
            velocity[:, 1:-1] += 0.10 * (0.5 * (velocity[:, 2:] + velocity[:, :-2]) - velocity[:, 1:-1])
            velocity[:, :2] = 0
            # Combed hair already hangs under gravity, so weight acts only once the wind has moved it.
            lifted = np.clip(np.linalg.norm(now - lead_rest, axis=-1, keepdims=True) / 0.08, 0, 1)
            goal = now + step * velocity + step * step * sag * lifted
            goal[:, :2] = lead_rest[:, :2]
            correction, bent = np.zeros_like(now), lead_direction[:, 0]
            for joint in range(2, JOINTS):
                straight = lead_direction[:, joint - 1]
                wanted = unit(0.35 * straight + 0.65 * carry_bend(lead_direction[:, joint - 2], bent, straight))
                pull = 1 - np.exp(-firmness[:, joint] * step)
                held = goal[:, joint - 1] + wanted * lead_length[:, joint - 1]
                moved = body.push_out(goal[:, joint] + pull * (held - goal[:, joint]), lead_clearance[:, joint])
                bent = unit(moved - goal[:, joint - 1])
                moved = goal[:, joint - 1] + bent * lead_length[:, joint - 1]
                correction[:, joint] = moved - goal[:, joint]
                goal[:, joint] = moved
            velocity = (goal - now) / step
            velocity[:, 1:-1] -= 0.85 * correction[:, 2:] / step * (1 - pull.mean())
            velocity *= np.minimum(1, 6 / np.maximum(np.linalg.norm(velocity, axis=-1, keepdims=True), 1e-6))
            now = goal
        shift = now - lead_rest
        full = rest + sum(shift[follow[:, n]] * follow_weight[:, n, None, None] for n in range(4))
        full[:, :2] = rest[:, :2]
        for joint in range(2, JOINTS):  # Restore each follower's own length and keep it off the body.
            along = unit(full[:, joint] - full[:, joint - 1])
            full[:, joint] = body.push_out(full[:, joint - 1] + along * bone_length[:, joint - 1],
                                           clearance[:, joint])
        joint = np.minimum(place.astype(np.int32), JOINTS - 2)
        blend, change = (place - joint)[:, None], full - rest
        moved = points + change[strand, joint] * (1 - blend) + change[strand, joint + 1] * blend
        if not np.isfinite(moved).all():
            raise SystemExit(f"Simulation diverged at frame {frame}")
        np.save(output / f"{frame:04d}.npy", (moved * scale).astype(np.float32))
        if frame % shot["fps"] == 0:
            tips = np.percentile(np.linalg.norm(change[:, -1], axis=1) * scale, [50, 95]).round(3)
            print(f"frame {frame} {time.time() - began:.0f}s tip travel m p50/p95 {tips}", flush=True)


if __name__ == "__main__":
    stage, folder, mesh = sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3])
    settings = json.loads((folder / "shot.json").read_text(encoding="utf-8"))
    solve(folder, mesh, settings) if stage == "solve" else simulate(folder, settings)

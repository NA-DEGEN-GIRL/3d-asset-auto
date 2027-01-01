# Parts made by code

A part is made by code when a picture or a rule settles it better than the eye; [the choice](../SKILL.md#first-choose-how-each-part-is-made) comes first. You write one Blender script, `blender-build` runs it in an empty scene and delivers a reviewed asset like any other. It runs locally, without inference and without paid calls.

This is not [direct modelling](direct-modelling.md). There you shape a free form by hand and compare it with a reference round after round, and only the user can ask for that. Here a picture or numbers already hold the form.

## Which of the three

| `method` | What holds the form | Good for | Not for |
| --- | --- | --- | --- |
| `artwork` | The drawing is the finished surface; the mesh only bends it | wings, banners, capes, leaves, stained glass, rune circles, painted signs | a part whose back, thickness or grip counts |
| `relief` | Outline, holes, pixels or heights of a picture become a solid | flat emblems, badges, keys, cut-out signs, pixel-art items, terrain from a height map | a portrait or figure in relief, or any picture whose depth you would have to guess; brightness is not height |
| `rule` | Sizes, grid, symmetry, repetition | voxel and flat-faceted style, pieces that must fit, stairs, fences, gears, cut gems, pipes | a form you would have to place point by point |

Cases that are easy to get wrong:

- **Is it a rule?** Only if other numbers give another correct piece. If you would move dozens of points until the thing resembles a picture, it is a matter for the eye: generate it.
- **Voxel or faceted style of a free form,** such as a creature or a character: put together by hand it looks crude. Generate the form, then [let the script convert it](#a-generated-model-in-voxel-or-faceted-style). A chest, a tree, a crystal, a house or a simple block figure needs no generation. "Low-poly" without a word about facets is a generation with `detail: "low"`.
- **A thing with an ornament:** the round shield with its grip is generated, together with a sculpted dragon on it. A flat crest with a clear outline can be a relief.
- **A ruined or carved piece that must fit a grid:** the piece follows the rule, rubble and figures on it are generated and placed by the script.
- **Wings are artwork,** feathered ones too: the drawing is what one sees, layers can move apart, and membranes or glowing feathers need thin sheets. Give them depth through the bend, a second layer or single bent feathers. Generated wings have more relief but not your drawing; they are the alternative when the user wants thick plumage or the sheets disappoint.
- **A rule piece for a Three.js game** becomes [a JavaScript module](threejs-games.md) instead of a Blender script.
- **Several props for one place,** such as walls, fences and steps: read [background prop sets](prop-sets.md) before building the first one.
- **A coloured drawing to be raised:** outline and holes are stated, heights are not. Give it one even thickness, or a few steps that you name in the report. Ask when exact heights matter.

## The picture each way needs

- **Artwork:** seen straight on without perspective, complete with a margin, on a transparent background, at least 1024 pixels on the long side. Shading and fine detail are painted in; no scenery, no floating sparks, no glow that fades into the background. For a symmetrical pair ask for one side only and mirror it. Keep the place where it is attached at an edge of the picture and let long feathers or tips lie side by side instead of on top of each other.
- **Relief:** straight on, with hard edges and either transparency or two plain colours. Pixel art goes in at its true size, one pixel per cube: scale an enlarged one down first. Heights need a real height map, white is high, better in 16 bits; an image generator does not know heights.
- **Rule:** often none. A picture of the wanted style helps with proportions and colours, and a surface needs a [tileable picture](#make-it-look-finished).

`hub-imagegen` makes drawings, outlines and tileable surfaces; ask it for a transparent background where one is needed. Look at the result on a plain background before building, since some viewers show stray colours under transparent pixels: is the outline closed, is the background really transparent, is nothing cut off?

## Write it and run it

```json
{
  "asset_id": "crest-banner",
  "method": ["artwork", "rule"],
  "reason": "The painted crest is the look and cloth is thin; the pole's length follows from the cloth.",
  "script": "/absolute/path/banner.py",
  "inputs": {"banner": "/absolute/path/banner.png"},
  "parameters": {"height": 1.2},
  "require_animation": true
}
```

`blender-build <request.json> [--async]` makes the revision; `resume-blender-build` continues one that was interrupted without running a finished script again. The required `reason` says what decides the form; "the generation failed" is none. `inputs` are copied and hashed with the script. A finished `asset.glb` of the library may be one of them and keeps the link to its revision. When you build the same asset again, name the replaced one as `revision`. Every field is in [specs](specs.md).

The script gets `context`, with everything the [Blender guide](../../../../docs/BLENDER.md) lists for edits, plus:

| Call | Gives |
| --- | --- |
| `inputs["name"]`, `parameters["name"]` | the file as a `Path`, the number or text |
| `picture("name")` | an input picture as an array: rows from the top, columns, RGBA from 0 to 1. Colours below transparent pixels continue the drawing, so cut-outs get no dark rim |
| `material(name, colour, image=, cutoff=, roughness=, metallic=, normal=, glow=, nearest=)` | a material that survives the export. `cutoff=.5` cuts along the picture's alpha, `nearest=True` keeps pixels sharp, `glow` is a strength; `image`, `roughness` and `normal` take arrays. With an `image` the colour tints it: any number of shades of one picture, stored once |
| `tileable(picture)`, `normals(picture, strength=2)` | the picture without a seam when it repeats; a normal map from its brightness or from heights |
| `sheet(name, picture, place, cells=(40, 40), cutoff=.5, material=)` | the picture as a bent surface, and one (u, v) row per point for weights. `place(u, v)` returns x, y, z; u runs left to right, v bottom to top |
| `plate(name, mask, width, thickness, bevel=, tolerance=.4, material=)` | a closed solid with the outline and holes of a mask, upright, facing the front. `width` is that of the whole picture; `tolerance` in pixels |
| `blocks(name, cells, size)` | cubes from an array (x, y, z, RGBA), alpha saying which are filled |
| `model("name")` | an input GLB as one plain object at its place: parts joined and at rest, without bones and clips |
| `voxels(object, size)` | the cells of a finished shape, each in the main colour of its place, and the location for `blocks` |
| `facets(name, object, triangles, detail=.25)` | a finished shape rebuilt from that many flat faces, each in the main colour of its place. What differs strongly, such as eyes and markings, stays painted on them; `detail=2` leaves plain faces |
| `mesh(name, points, faces, uv=, material=, smooth=)` | an object from plain lists |
| `tile_uv(object, metres)` | a repeating picture at the same scale on every side |
| `worn(name, parts, triangles, cut=(), grain=.015, chip=1, rough=.006, seed=0, material=)` | simple closed solids as one old body: merged, recesses cut, edges broken and rounded, skin uneven. Parts and cutters disappear, and the origin is the scene's. `grain` is the smallest step in metres |
| `weathered(objects, dirt=1, moss=0, seed=0)` | shade in corners, dirt at the foot and moss, as colours of the points that multiply the material. Needs no picture and is stored as glTF's `COLOR_0`. Call it once per piece, after its materials, before bones and shape keys, and while it stands on Z = 0; only then move it to its place |

All of `bpy`, `numpy` and `mathutils` is there too. What the script has to respect:

- **Metres, Z up, front towards -Y.** The scene's origin becomes the asset's: put the floor contact, hinge or attachment point there. Nothing is moved, scaled or reduced afterwards.
- **One named object per part that moves or can be exchanged,** with its own origin at the hinge: give the mesh coordinates relative to the hinge, then set `location`.
- **Everything visible is delivered.** Curves, text and modifiers become plain meshes by themselves; apply modifiers before adding shape keys. Hide helpers such as Boolean cutters with `hide_render`, and they are left out.
- **Only plain values and image textures reach the GLB.** Noise, ramps and bump nodes do not: compute them with `numpy` into an image.
- **Clips:** `context.new_action(object, "open")`, keys from frame 0 at 24 frames per second, then `context.stash_action(object)`. The first call remembers the rest pose, so make it before moving anything. For several objects in one clip pass a list. Turn stiff parts by object keyframes and bend sheets with a few bones.
- **Chance needs a fixed seed,** so that the next build gives the same piece.

### Artwork: a banner that sways

Wings, capes and leaves work the same way: a sheet, a few bones along it, weights from u or v, and solid fittings where it is attached.

```python
import math
import bpy

art, high = context.picture("banner"), context.parameters["height"]
wide = high * art.shape[1] / art.shape[0]
cloth, uv = context.sheet("cloth", art, lambda u, v: ((u - .5) * wide, .03 * math.sin(9 * u), (v - 1) * high), cells=(24, 32))

rig = bpy.data.objects.new("rig", bpy.data.armatures.new("rig"))
bpy.context.scene.collection.objects.link(rig)
bpy.context.view_layer.objects.active = rig
bpy.ops.object.mode_set(mode="EDIT")
for i in range(4):
    bone = rig.data.edit_bones.new(f"cloth_{i}")
    bone.head, bone.tail = (0, 0, -high * i / 4), (0, 0, -high * (i + 1) / 4)
    bone.parent = rig.data.edit_bones.get(f"cloth_{i - 1}")
bpy.ops.object.mode_set(mode="OBJECT")
for i in range(4):  # Every point follows the two bones next to it; the weights add up to 1.
    group = cloth.vertex_groups.new(name=f"cloth_{i}")
    for index, (u, v) in enumerate(uv.tolist()):
        weight = 1 - abs(min(max((1 - v) * 4 - .5, 0), 3) - i)
        if weight > 0:
            group.add([index], weight, "REPLACE")
cloth.modifiers.new("rig", "ARMATURE").object = rig
cloth.parent = rig

bpy.ops.mesh.primitive_cylinder_add(radius=.025, depth=wide * 1.2, rotation=(0, math.pi / 2, 0), location=(0, 0, .02))
pole = bpy.context.object
pole.name = "pole"
pole.data.materials.append(context.material("brass", "#b98a3a", metallic=1, roughness=.35))
pole.modifiers.new("edge", "BEVEL").width = .006

context.new_action(rig, "sway")
for frame in range(0, 49, 4):
    for i in range(4):
        bone = rig.pose.bones[f"cloth_{i}"]
        bone.rotation_mode = "XYZ"
        bone.rotation_euler.x = math.radians(5) * math.sin(math.tau * frame / 48 - .8 * i)
        bone.keyframe_insert("rotation_euler", frame=frame)
context.stash_action(rig)
```

### Relief: outline, pixels, heights

```python
import numpy as np

# Outline and holes: a badge as wide as stated, with a slanted rim.
emblem = context.picture("emblem")
context.plate("badge", emblem[..., 3], .06, .005, bevel=.0008, material=context.material("bronze", "#9a6a35", metallic=1, roughness=.4))

# Pixels: one cube per pixel of a small picture, two cubes thick.
item = context.picture("item")
cubes = context.blocks("potion", item[::-1].transpose(1, 0, 2)[:, None].repeat(2, 1), .01)
cubes.location = (.1, -.01, 0)

# Heights: white is high. Solidify gives the sheet a body.
ground = context.picture("heights")
rows, columns = ground.shape[:2]


def surface(u, v):
    return (u - .5) * .2, (v - .5) * .2 + .2, .03 * ground[round((1 - v) * (rows - 1)), round(u * (columns - 1)), 0]


land, uv = context.sheet("land", np.ones((8, 8, 4)), surface, cells=(64, 64), material=context.material("soil", "#6f5a3c"))
body = land.modifiers.new("body", "SOLIDIFY")
body.thickness, body.offset = .01, -1
```

### Rule: a fence that continues itself

```python
import numpy as np
import bpy

p = context.parameters  # {"length": 2.0, "height": 1.1, "boards": 9, "seed": 4}
rng = np.random.default_rng(p["seed"])
wood = context.material("wood", image=context.picture("wood"), roughness=.8)


def beam(name, size, at, turn=0.):
    """A board of the given size, resting on ``at``, with broken edges and its own piece of the wood picture."""
    x, y, z = (value / 2 for value in size)
    corners = [(a * x, b * y, c * z + z) for c in (-1, 1) for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    board = context.mesh(name, corners, [(3, 2, 1, 0), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], material=wood)
    board.location, board.rotation_euler.y = at, turn
    board.modifiers.new("edge", "BEVEL").width = .006
    return context.tile_uv(board, 1.)


step = p["length"] / p["boards"]  # The piece runs from 0 to its length, so that the next one continues the rhythm.
for i in range(p["boards"]):
    beam(f"board_{i}", (step * .86, .025, p["height"] * rng.uniform(.95, 1)), ((i + .5) * step, -.04, .04), rng.normal(0, .008))
for name, share in (("rail_low", .25), ("rail_high", .75)):
    beam(name, (p["length"], .05, .09), (p["length"] / 2, 0, p["height"] * share))
```

### A generated model in voxel or faceted style

```python
model = context.model("model")  # "inputs": {"model": ".assets/fox-base/REVISION/asset.glb"}
if context.parameters["style"] == "facets":
    context.facets("fox", model, 1200)
else:
    size = model.dimensions.z / 44
    cells, corner = context.voxels(model, size)
    context.blocks("fox", cells, size).location = corner
model.hide_render = True
```

- **Ask for a smooth form** with clear eyes and large areas of one colour; the facets or cubes come from the script.
- **Cubes:** foxes 44 cubes high had 10,000 to 15,000 triangles, a goblin 48 cubes high 18,000. A warning about non-manifold edges is normal here, for some cubes touch only along an edge.
- **Facets:** 1,200 faces were enough for foxes and for a goblin with a backpack, 2,400 for a monster with eight legs. Nothing gets thinner than the longest side divided by `grain=160`; a higher number keeps fingers and cloth finer.
- **Slits** that generated models often have in their skin are closed, and wide openings such as the shaft of a boot stay open. A hole in between, about 3 to 6% of the longest side, can leave a torn spot. Look at the generated model from all sides before converting: a dark speck at a small hole stays in the new colours, and generating again is then the simplest repair.
- Both give one closed skin without the old bones: rig after converting. Look at eyes, nose, fingers and tail, which suffer first. For eyes that shall look cut instead of painted, add small parts of your own.

## Make it look finished

Plain shapes in one colour look like a placeholder next to a generated asset. Before you deliver:

- Break hard edges with a small `BEVEL` modifier, about 2–4% of the part's thickness. Voxels and facets stay sharp. Old stone, plaster and timber get `worn` and `weathered` instead.
- Give large surfaces a real picture through `material(image=…)` and `tile_uv`: one from the target project, a free scan, or one from `hub-imagegen` described as seamless and evenly lit. A generated one nearly always keeps a faint seam, which `tileable` removes; `normals` lets light catch its grain.
- Keep artwork matt, as `sheet` does by itself: its light is painted in, and a smooth surface lays a pale haze over it.
- Pictures make up nearly the whole file. About 1024 pixels are enough for most props, and shades of one picture belong into `colour`, not into copies. They are stored without loss; [pack](runtime.md#a-lighter-copy-for-delivery) the finished asset when the file should be small.
- Vary repeated pieces a little: length, tilt, shade, which part of the picture they show.
- Take proportions from a picture of the real thing instead of guessing them.

## Check what each way gets wrong

Look at the usual five views and at the clips, and also:

| Way | Look for |
| --- | --- |
| Artwork | **Edge-on:** does it vanish into a line where the user will see it? Bend the sheet in depth, add a second layer behind it and solid fittings; a finer grid does not help. **Back:** it shows the drawing mirrored; is that right here? **Cut-out:** a dark or coloured rim, visible steps. **Widest pose:** is it still attached, do layers push through each other? |
| Relief | Outline and holes against the picture, thickness from the side, the back, slanting light for wrong heights |
| Rule | The stated sizes in `inspection.json`, two pieces side by side without gap or overlap, another number still giving a correct piece, joints and lids at both ends of their movement |

If it still looks wrong after about three corrections, the form was a matter for the eye: generate the part and say so. When the user asked for code, show the result and offer the generation.

## GLB or code in the user's engine

The GLB and the Blender source are the default. They carry sheets with cut-outs, surfaces that shine by themselves, bones, shape keys and clips. They do not carry shaders, trails, sparks, a glow around the object or a reaction to what happens in the game.

When the target project is known and the part lives from such behaviour, build it there: the same picture and the same numbers, one function that bends sheet, trails and sparks together, and [game-vfx](../../game-vfx/SKILL.md) for the effects. When the engine is unknown and the request depends on it, ask once.

## What was observed

On 2026-12-28 four models made the same things by code, and each was generated once from the same request:

| Thing | By code | Generated |
| --- | --- | --- |
| Metal emblem from a PNG with 17 holes | outline and every hole as drawn, even thickness | redrawn as a square plate, the holes closed |
| Voxel chest with a lid | exact cubes, the lid turns on its hinge | rounded cubes in one piece |
| Dungeon walls: straight, corner, doorway | the pieces join without a gap or a step | one straight piece with uneven ends, but livelier stones |
| Barrel | crisp close up, clean staves and hoops | more worn and characterful, blurry close up; the better choice unless sizes or variants count |
| Feathered wings | the drawing line by line, layers that move apart; thin from the side, except where every feather was a bent sheet of its own | thick plumage that also flaps on a few bones, but no control over the pattern |

Wings that live in a game: one painted wing of 1254×1254 pixels on a grid of 44×46 cells, mirrored, with a darker second layer behind and a solid clasp at the root. More cells did not help against the thin look from the side; depth in the bend, the second layer and the clasp did. One function moves the sheet, its trails and its sparks, which is why they were built in the engine and not as a GLB.

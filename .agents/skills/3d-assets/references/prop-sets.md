# Background prop sets

Use this when many props fill one place and are seen from a game's normal distance: a graveyard, a camp, a market, a dungeon room. The set is planned, built and judged as one. A single prop, a character and anything seen close up follow [the usual choice](../SKILL.md#first-choose-how-each-part-is-made) on their own.

## Plan the whole set first

1. **List the pieces** with their real size in metres, how often each is repeated, which ones must fit together, and how close the camera gets. Take the size of a person, a door or the project's own assets as the measure.
2. **Name the piece that carries the place,** such as a mausoleum, a main tent or a well. Make or pick it first. The others take their colours, their wear and their level of detail from it.
3. **Give all generated pieces one look.** Use the picture of the first piece as the reference for the next ones, with the same stone, moss and light in words. `detail: "low"` or a small `triangle_budget` suits pieces seen from far; the texture carries most of the detail.
4. **Choose few materials for what a script builds,** usually 3 to 5: stone, iron, wood, soil. Give each one a tileable picture and one scale in metres, and take colour, dirt and moss from the generated pieces.

## Choose the way per piece

| Piece | Way | Reason |
| --- | --- | --- |
| A thing people look at: the main piece, gravestones, statues, crates, barrels, lanterns, anything with ornament | Generate a few different ones, then repeat and turn them | Sculpted detail and wear are what a script does worst |
| A common natural thing: rock, stump | Generate, or a [free scan](#free-scans-and-materials) when the style is realistic | Scans are real surfaces at no cost |
| A piece that must meet the next one or fill a length: walls, fences, posts, steps, kerbs, paving, planks | Rule, with the shared materials | Exact ends, any length, the same wear everywhere |
| A painted sign, a notice, a banner | Artwork on a flat field of the piece | One picture can hold those of the whole set |

That a thing appears many times is no reason for a script: one generated piece can be placed as often as you like.

## Free scans and materials

[Poly Haven](https://polyhaven.com) and [ambientCG](https://ambientcg.com) offer pictures and models under CC0: free for any use, without naming the author. They suit realistic sets. In a painted or cartoon set they look foreign, so prepare the pictures with `hub-imagegen` there.

- **Look at the preview before downloading.** Floors, walls, rocks, plants and furniture are common; parts of buildings and themed props such as columns or tents are rare.
- **Take the 1K version** for background props: colour, normal (`nor_gl`, the OpenGL kind) and roughness. Every scanned model brings its own pictures, so use few of them and place them several times.
- **Without internet access** make the tileable pictures with `hub-imagegen` and generate the rocks.
- **Keep the page address, the licence and the SHA-256** of every file next to the sources, and name them in the report. Check the licence on the page itself; other sites have other terms.
- Put each download in a directory of its own. Their interfaces ask for a `User-Agent`: send a plain tool name, never the user's name, address or project.
- **A model that comes as `.gltf` with separate files** has to become one GLB before it can be an input. Import and export it once through the [guarded launcher](runtime.md):

```text
resources --runtime blender --exec -- <blender> -b --factory-startup --disable-autoexec --python-expr "import bpy; bpy.ops.wm.read_factory_settings(use_empty=True); bpy.ops.import_scene.gltf(filepath='/path/rock.gltf'); bpy.ops.export_scene.gltf(filepath='/path/rock.glb')"
```

  Write the two paths with `/`, on Windows too (`C:/…`).

- Scans have far too many triangles and are split along the seams of their picture. Join the split points before reducing, or the surface tears open.

## Build walls, fences and steps

For a Three.js game write these pieces as [a JavaScript module](threejs-games.md) instead; planning, choosing and judging stay as they are here.

One `blender-build` script with `method: "rule"` makes these pieces and can gather the whole set: generated pieces and scans go in as `inputs` (`.assets/ID/REVISION/asset.glb`), `context.model` loads them, and the script only places them. Add up the triangles first and set `triangle_budget` for everything together; the default is 40,000. Up to 32 input files fit; where a picture is missing, `context.normals` makes the normal map from the colour picture.

[`context.worn` and `context.weathered`](code-built.md#write-it-and-run-it) turn plain solids into old things. Always in this order: build the piece in the middle of the scene on Z = 0, `worn`, `tile_uv`, details, `weathered`, and only then move it to its place.

```python
import bpy
import numpy as np

read, rng = context.picture, np.random.default_rng(4)
stone = context.material("stone", "#b9bcb2", image=read("stone"), normal=read("stone_normal"), roughness=read("stone_rough"))
iron = context.material("iron", "#8d8580", image=read("iron"), normal=read("iron_normal"), roughness=.7, metallic=.6)
LENGTH = 2.0  # One section; the next one starts where this one ends.


def box(x, y, z, at):
    """A block of the given size that stands on ``at``."""
    bpy.ops.mesh.primitive_cube_add(size=1, location=(at[0], at[1], at[2] + z / 2))
    bpy.context.object.scale = x, y, z
    return bpy.context.object


def widths(low, high):
    """Stones of uneven width that fill the section exactly."""
    row = rng.uniform(low, high, round(LENGTH * 2 / (low + high)))
    return row * LENGTH / row.sum()


parts, floor = [box(LENGTH, .32, .62, (LENGTH / 2, 0, 0))], 0  # The core closes the joints.
for high, low, wide, deep in ((.25, .32, .5, .44), (.21, .26, .44, .42), (.17, .22, .4, .40), (.1, .34, .5, .5)):
    left = 0
    for width in widths(low, wide):
        parts.append(box(width - .035, deep + rng.uniform(-.03, .03), high - .03, (left + width / 2, rng.uniform(-.012, .012), floor)))
        left += width
    floor += high
# The pier stands on the joint, so every section hides the end of the one before.
parts += [box(.46, .56, .9, (0, 0, 0)), box(.56, .66, .1, (0, 0, .87))]
wall = context.worn("wall", parts, 7000, grain=.012, chip=1.3, seed=1, material=stone)
context.tile_uv(wall, 1.5)
context.weathered([wall], dirt=1.2, moss=.9, seed=1)


def bar(radius, tip, at, high, sides=8):
    """An upright iron bar, pointed when ``tip`` is given."""
    bpy.ops.mesh.primitive_cylinder_add(vertices=sides, radius=radius, depth=high, location=(at[0], at[1], at[2] + high / 2))
    made = [bpy.context.object]
    if tip:
        bpy.ops.mesh.primitive_cone_add(vertices=4, radius1=radius * 2.4, depth=tip, location=(at[0], at[1], at[2] + high + tip / 2))
        made.append(bpy.context.object)
    return made


bars = bar(.035, .14, (0, 0, 0), 1.2, 4) + [box(LENGTH, .02, .045, (LENGTH / 2, 0, z)) for z in (.2, .95)]
for x in np.linspace(0, LENGTH, 15)[1:-1]:
    bars += bar(.011, .1, (x, 0, .06), 1.0 + rng.uniform(-.01, .01))
for piece in bars:
    piece.data.materials.append(iron)
    context.tile_uv(piece, .5)
context.weathered(bars, dirt=1.2)
bpy.ops.object.select_all(action="DESELECT")
for piece in bars:
    piece.select_set(True)
bpy.context.view_layer.objects.active = bars[0]
bpy.ops.object.join()
bars[0].name = "fence"
bars[0].location.y += 1.5
```

A scan joins the set with the same weather:

```python
import bmesh

rock = context.model("rock")
whole = bmesh.new()
whole.from_mesh(rock.data)
bmesh.ops.remove_doubles(whole, verts=whole.verts, dist=1e-5)
whole.to_mesh(rock.data)
whole.free()
rock.modifiers.new("fewer", "DECIMATE").ratio = .05
rock.location.z = -min(corner[2] for corner in rock.bound_box) - .12  # A rock sits in the ground, not on it.
context.weathered([rock], moss=.5)
rock.location.x = -1.7
```

- **Grain:** .012 to .02 metres suits pieces of one to two metres. A recess or a gap must be at least three times as large, or it closes.
- **Thin metal** such as bars and chains stays out of `worn`; weather it with the piece it belongs to.
- **Ends that must meet** lose their exact shape in `worn`. Let such pieces overlap a little or end in a post, and place two in a row to check.
- **Where two kinds meet,** only one of them has the post. An iron post inside a stone pier pokes out of its top, so let the rails run into the stone.
- **Variants** come from other numbers and another `seed`. Two or three sections hide the repetition in a long wall.
- **Broken pieces** need a slanted `cut`, a higher `chip` and the lost stones lying beside them.

## Judge the set as one picture

Separate pictures of each piece hide what matters. Put all pieces, the scans and the main piece into one scene at the spacing of the game and render it far and near, with a script of your own through the [guarded launcher](runtime.md) or, for a Three.js game, with [the stage](threejs-games.md#look-at-it-in-threejs). That scene is a check, not part of the delivery.

- **Does one piece fall out** by colour, brightness, sharpness or cleanness? Correct its tint or its weathering, not the whole set. Code-built stone easily comes out plainer and cleaner than the generated pieces beside it.
- **Do sizes agree** with a person, a door, the main piece?
- **Does a pattern repeat visibly** in a row or on a long wall? Turn, mirror or vary the pieces.
- **Look at it in the project's engine** when there is one. Open sheets, such as a mound of soil without a bottom, vanish there from behind once a material hides back faces, which offline renders do not show. Leave such materials two-sided, as `context.material` does, and let the faces point outwards.

## Deliver it small

- **One GLB for the set** with a named object per piece stores every shared picture once. Separate GLBs repeat them in each file; deliver those only when the project needs them, and then let the engine share the material.
- **Offer a [packed copy](runtime.md#a-lighter-copy-for-delivery)** of the set. Pictures from arrays are stored without loss and are large before that.
- State triangles, file size and the memory of the pictures for the set as a whole, and the source and licence of every scan.

## What was observed

On 2027-01-01 a small local model got the same request three times: three gravestones, a wall and a fence for a foggy graveyard.

- **Without this guide** it generated the gravestones and scripted wall and fence: the most detailed stones, but 93,000 triangles in five files and no lighter copy.
- **With a first version that left gravestones to the script** it made three plain copies of the example, clearly the weakest result.
- **With the guide as it is now** it made one file of 24,620 triangles, 4.3 MB when packed, with stones that belong together and a wall and fence that continue without a gap. Up close its stones are plainer than those of the first run, which had five times the triangles each.

A strong model's scripted graves, worked over in many rounds, had won a blind comparison against older generated ones before. A script can win, but it has to win a comparison first.

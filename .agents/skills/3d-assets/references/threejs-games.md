# Pieces for a Three.js game

Use this when the asset is drawn by a Three.js game or web scene: the user says so, or you work in a project whose game draws its models with Three.js. A `three` package that only serves a viewer or a tool, a web preview and an unknown target do not count.

**Choose the way per part first, the tool second.** The [first step](../SKILL.md#first-choose-how-each-part-is-made) stays as it is. Three.js changes two things only:

| Part or step | For a Three.js game |
| --- | --- |
| Way **Rule**: walls, fences, steps, kerbs, piers, paving, railings | A JavaScript module instead of `blender-build`, delivered as GLB |
| Looking at the finished set | In Three.js, through the game's camera, with [the stage](#look-at-it-in-threejs) |
| Generated models | No change: `generate` as usual. The stage shows its `asset.glb` beside the rest |
| A piece with a carved recess, a cut-out arch or one closed skin | `blender-build`, because the kit cannot cut or join |
| Artwork and relief, voxels and facets, repair, rigging, motion, splitting, free scans | No change: Blender |
| One complicated model built by hand | No change: Blender, unless the user asks to author it in Three.js ([rounds](direct-modelling.md#author-in-threejs)) |

- **A piece follows a rule only when another length, count or spacing still gives a correct piece.** Gravestones, statues, barrels, crates, robots and characters do not, however simple they look. That a thing appears often, that the game uses Three.js, or that generation is slow or has failed never makes it a rule.
- "With Blender" from the user keeps a piece in Blender.

## Write the module

Put it into the game project, where its source belongs. It exports one function per piece, which takes numbers and finished materials and returns a `Mesh` or `Group`:

- **Metres, Y up, floor at Y = 0, front towards +Z.** A piece that continues starts at x = 0 and ends at x = `length`, so that the next one fits.
- **The same numbers give the same piece.** Use `random(seed)` from the kit, never `Math.random`.
- **No loading inside.** Pictures arrive in `materials`; nothing is fetched.
- **One mesh per material,** because every mesh costs a draw call. Only what moves by itself stays separate, with its origin on the hinge.
- Use `MeshStandardMaterial` and plain geometry. Changed shaders, lights and instances do not reach the GLB.

[`three-kit.js`](../scripts/three/three-kit.js) makes plain blocks look old. Import it as if it lay beside your module; the stage supplies it.

| Call | For |
| --- | --- |
| `random(seed)`, `.between(a, b)` · `widths(length, low, high, rng)` | repeatable numbers · uneven widths that fill a length exactly |
| `block([x, y, z], [x, y, z], { turn, core })` | a block of that size standing on that place. A `core` fills a wall behind its stones so that no light falls through |
| `wornBlocks(blocks, { metres, cell, chip, rough, seed })` | stones with broken corners and uneven skin, texture laid on. Faces that nobody can see are left out. `cell` .12 suits a game's distance, .06 a close view |
| `boxUv(geometry, metres)` · `joined(geometries)` | texture for bars and planks · many parts as one geometry |
| `weathered(geometry, { dirt, moss, tone, seed })` | shade in joints, dirt at the foot, moss, and with `tone` a shade of its own for every stone; as vertex colours, which need `vertexColors` in the material |

The kit cannot cut recesses, join parts into one closed skin or reduce a finished mesh. Build a piece that needs that with [`blender-build`](code-built.md).

```js
import { BoxGeometry, ConeGeometry, CylinderGeometry, Mesh } from 'three'
import { block, boxUv, joined, random, weathered, widths, wornBlocks } from './three-kit.js'

/** A wall from x = 0 to x = length. Its pier stands on the start, so the next section hides the end of this one. */
export function wall({ length = 2, seed = 1, moss = 0.9 }, { stone }) {
  const rng = random(seed), blocks = [block([length, 0.7, 0.3], [length / 2, 0, 0], { core: true })]
  let floor = 0
  for (const [high, narrow, wide, deep] of [[0.25, 0.32, 0.5, 0.44], [0.21, 0.26, 0.44, 0.42], [0.17, 0.22, 0.4, 0.4], [0.1, 0.34, 0.5, 0.5]]) {
    let x = 0
    for (const width of widths(length, narrow, wide, rng)) {
      blocks.push(block([width - 0.014, high - 0.01, deep + rng.between(-0.03, 0.03)],
        [x + width / 2, floor, rng.between(-0.012, 0.012)], { turn: rng.between(-0.02, 0.02) }))
      x += width
    }
    floor += high
  }
  for (const [y, high, width] of [[0, 0.3, 0.46], [0.3, 0.29, 0.44], [0.59, 0.28, 0.46], [0.87, 0.11, 0.58]]) {
    blocks.push(block([width, high, width + 0.1], [0, y, 0], { turn: rng.between(-0.03, 0.03) }))
  }
  return new Mesh(weathered(wornBlocks(blocks, { seed }), { moss, seed }), stone)
}

/** Iron bars from x = 0 to x = length, as many as the length needs; the post stands on the start, unless a stone pier does. */
export function fence({ length = 2, height = 1.1, gap = 0.14, post = true }, { iron }) {
  const bars = [], count = Math.max(1, Math.round(length / gap))
  const bar = (radius, high, x, y, tip) => {
    bars.push(new CylinderGeometry(radius, radius, high, 7).translate(x, y + high / 2, 0))
    bars.push(new ConeGeometry(radius * 2.2, tip, 4).translate(x, y + high + tip / 2, 0))
  }
  if (post) bar(0.032, height + 0.12, 0, 0, 0.12)
  for (let i = 1; i < count; i++) bar(0.011, height - 0.12, (i * length) / count, 0.06, 0.09)
  for (const y of [0.18, height - 0.2]) bars.push(new BoxGeometry(length, 0.045, 0.02).translate(length / 2, y, 0))
  return new Mesh(weathered(boxUv(joined(bars), 0.5), { dirt: 1.2 }), iron)
}
```

These two show how the calls fit together, not what yours should look like: take sizes, courses and wear from the place and its main piece. **Steps** are blocks as deep as the stair that remains behind them, each course lying on the one below. Pictures for stone, wood and metal come from the project, from [free scans](prop-sets.md#free-scans-and-materials) or from `hub-imagegen`.

## Look at it in Three.js

`scripts/three/stage.py SPEC.json OUT` puts modules and GLB files into one scene in an installed Chrome, Edge or Chromium, without a window and without the GPU. It uses the game's own Three.js when `node_modules/three` is there. Modules are code: read them before running them. From the runtime root:

```sh
uv run --no-sync python .agents/skills/3d-assets/scripts/three/stage.py SPEC.json OUT
```

```json
{
  "project": "/abs/game",
  "materials": {
    "stone": {"color": "#b9bcb2", "vertexColors": true, "files": {"map": "art/stone.jpg", "normalMap": "art/stone_normal.jpg", "roughnessMap": "art/stone_rough.jpg"}},
    "iron": {"color": "#8d8580", "metalness": 0.6, "roughness": 0.7, "vertexColors": true}
  },
  "pieces": [
    {"name": "wall", "module": "src/props/graveyard.js", "places": [[0, 0, 0], [2, 0, 0]]},
    {"name": "wall_long", "module": "src/props/graveyard.js", "export": "wall", "params": {"length": 3.5, "seed": 7}, "places": [[4, 0, 0]]},
    {"name": "cross", "glb": "/abs/.assets/cross/REVISION/asset.glb", "places": [[1, 0, 1.5], [3, 0, 1.6, 12]]}
  ],
  "views": {"game": {"at": [3, 9, 11], "look": [3, 0, 0], "fov": 45}, "near": {"at": [1, 1.6, 4], "look": [2, 0.5, 0]}},
  "glb": "graveyard"
}
```

- Paths start at `project`; a module has to lie inside it. `places` are `[x, y, z, degrees]`. `height` puts a raw GLB on the floor at that height.
- **Take `views` from the game's camera** and add a close one. To see the game's own light, name a module as `"look": {"module": "src/light.js", "export": "look"}`; its function gets `{ THREE, scene, renderer }` and replaces the light and the ground of the stage.
- **OUT** holds a picture per view, `piece-NAME.png` with every piece alone from the front, back, a corner and above, the GLB and `report.json`: triangles, draw calls, size, lowest point, build time, picture memory, warnings and errors.
- `"glb": "NAME"` writes all modules into one file that shares its pictures, each piece under its name at its own origin; without it every piece gets a file, and `false` writes none. The stage loads the file again and compares it with the original in every view.

Accept the pieces when all of this holds:

1. `errors` is empty and every warning is understood.
2. Each function was shown **with two sets of numbers,** the second with another length or count. A size written down twice only fails then.
3. You looked at every picture: nothing floats or pokes out of another piece, no light falls through a joint, backs and ends are closed, two sections in a row meet, and the scripted stone does not fall out beside the generated pieces in colour or cleanness.
4. Sizes match the request. About 2,500 triangles per metre of wall are plenty for a background.

The stage draws on the processor, so it says nothing about the frame rate on a player's computer.

## Deliver

- **The GLB is the default.** It loads without work for the game, and it can move to another engine, which code that builds its world while running cannot. Name the GLB, the module, the spec and the sources of the pictures in the report.
- **Build in the running game only when** the game itself decides the size, such as a player who draws walls or a generated map, when the project already builds its world that way, or when the user asks. Then copy `three-kit.js` beside the module, build while loading and never per frame, draw equal sections as one `InstancedMesh`, and call `geometry.dispose()` when a level ends; shared materials and pictures stay. One 2 m wall took about 0.1 s on a desktop processor, so 50 of them would stop the game for seconds.
- **Collision** is the game's work: use plain boxes from the same numbers, not this mesh.
- The library can keep the GLB through `generate` with `provider: "import"`; the module stays in the game project.

## What was observed

On 2027-01-01 a strong model and a small local one got the same request for a small Three.js graveyard: a wall in sections of 2 m and 3.5 m, a fence, steps and a barrel, placed in the game. Nobody told them about tools.

| | Strong, Blender script | Strong, this guide | Small, Blender script | Small, this guide |
| --- | --- | --- | --- | --- |
| Time | 12 min | 14 min | 24 min | 18 min |
| New files | 5.0 MB, 58,500 triangles | 3.5 MB, 24,900 | 3.3 MB, 25,400 | 6.6 MB, 44,600 |

- **The results look equally good.** One run each proves no difference in time or size. What this way gains is a check in the engine that draws the game, no second program, and a piece that can also be built while playing.
- **All runs with this guide generated the barrel** and wrote only walls, fence and steps as code. In twelve planning questions with tempting wording, 59 of 60 answers chose the right tool; the miss wanted a recessed arch from the kit, and the table above names that case since.
- **Two earlier runs of the small model took an hour each,** because the stage lost its connection when a large file was stored. That is fixed and `scripts/smoke_three_stage.py` checks it. In both runs an iron post poked out of a stone pier, and one of them left it there; hence the rule in [prop sets](prop-sets.md#build-walls-fences-and-steps). The run in the table had that rule and shows no such post.

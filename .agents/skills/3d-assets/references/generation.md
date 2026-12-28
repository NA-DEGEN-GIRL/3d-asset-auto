# Generation choices

This page starts when [the choice](../SKILL.md#first-choose-how-each-part-is-made) for a part has fallen on generation; [parts made by code](code-built.md) have their own. This is the one place that says which generator runs. Callers such as `game-vfx` hand over what the model must be and any generator or limit the user named; the choice is made here.

## Choose the path

| Step | Choice | When | Spec |
| --- | --- | --- | --- |
| 1 | **Tripo** | Only when the user explicitly asks for Tripo/Tripo3D. Paid; uploads the input to the vendor. | `provider: "tripo"` — see [TRIPO.md](../../../../docs/TRIPO.md) |
| 1 | **Local** | Everything else. Runs on the operator's own machines through `comfy-bridge`; not paid. | `provider: "local"` (default) |
| 2 | TRELLIS.2 | Local default. | `engine: "trellis"` (default) |
| 2 | Pixal3D | The user names it. | `engine: "pixal3d"` |

Also available: `provider: "import"` for a supplied mesh, `provider: "procedural"` only for an existing recipe of primitives, and [direct modelling](direct-modelling.md) by script only when the user asks to build the model directly. `provider: "trellis"`, which runs trellis.cpp on this machine, is kept for older revisions; use it for new work only when the user names it.

- Pick the path before submitting. A failed or poor job is not a reason to move to Tripo, trellis.cpp or code. If `doctor` shows `providers.local: false`, report that `comfy-bridge` or Blender is missing.
- "Local" means the operator's own hardware. The gateway can be another of their machines, so the reference image is sent to it. The gateway queues its own GPUs, so this host's GPU policy does not apply to bridge jobs. Blender work stays under the local Blender policy.
- With nothing else stated, submit the image and leave every option out: TRELLIS.2 runs with the bridge's own defaults. The one exception is the [texture size for faces and fine patterns](#texture-size-for-faces-and-fine-patterns). The adapter forwards an option only when the request names it; the seed is always sent (42, also the bridge's default, unless stated).

## Give it one image or named views

`image` is one reference and enough for most requests. Use `views` when the user supplies or asks for several directions, or when a side the front cannot show must match a design. More directions never select Pixal3D or Tripo by themselves.

| Input | TRELLIS.2 (default) | Pixal3D (only when named) |
| --- | --- | --- |
| `image` | one image | one image; the subject is cropped automatically |
| `views` | 2–4 images: `front` plus any of `left`, `back`, `right` | the same 2–4 images |
| Background | alpha, or an opaque background is removed per image | with `views` nothing is removed or aligned: supply transparent or black backgrounds. A rectangular image on any other background is rejected |
| Limits | with `views`: `resolution` 512 or 1024, no `atlas` | resolution 1024 only, no `atlas`; optional `fov`, the horizontal camera angle (1–170, bridge default 20), only when it is known |

Rules for `views`, for both engines:

- One separate PNG, JPEG or WebP per direction, 32–4096 pixels per side. Cut a turnaround sheet into its directions first.
- Keep each image's own aspect ratio. Since bridge 1.9.0 the gateway centers a rectangle on a square itself, without cropping or stretching. Do not add a border first: a transparent border on an opaque image makes TRELLIS.2 skip background removal and model the background too. `info.view_padding` in the revision's `receipt.json` lists what was added.
- Same subject, pose, scale and framing in every image; padding does not correct a difference. Front and back alone are enough. Leave out a direction that has no image; the adapter rejects one image used for two.
- Directions are the subject's own sides. In `left` a character faces the left edge of the picture, in `right` the right edge. This project's `left.png` and `right.png` renders are named by camera side and are the other way round, so swap them when reusing renders as views.
- All views shape the geometry. By default the bridge's texture pass uses only the front image, so compare the back and sides with their references before approving.

```json
{"asset_id": "tailor", "views": {"front": "/abs/front.png", "back": "/abs/back.png"}}
```

## Prepare the reference image

When no suitable image was supplied, create or edit one with the `hub-imagegen` skill. It owns the tool, account and recovery; ask it for a picture the generator can use:

- One subject, whole and uncropped with a margin, on a plain background without scenery, text or a pedestal. Even light without hard shadows.
- For a character that will be rigged, a relaxed A-pose seen from the front, with clear space between arms, torso and legs and with separated fingers.
- For `views`, edit the accepted front image into each further direction, one image per direction, and keep design, pose, scale and framing. Compare the directions with each other before submitting.
- To repair a reference, edit only the wrong part and name what must stay.

Look at the picture before generating: missing limbs, fused fingers or cropped feet end up in the mesh.

## Say how good, not how to tune

Translate the request into `detail`, into `triangle_budget` when the user or the target project gives a number, or into both. The adapter forwards only what the request states, as `--quality` and `--faces`. The bridge owns its defaults, what a preset means and the workflow behind it. It applies the target before UV mapping, so Blender normally has nothing left to remove.

| Request | `detail` | Local target in bridge 1.9.1 | Tripo, `import`, direct `trellis` |
| --- | --- | --- | --- |
| a quick look before the real run | `preview` | 6000, coarser geometry | 12000 |
| "low-poly", "lightweight", many copies | `low` | 6000 | 12000 |
| lighter than normal | `medium` | 15000 | 20000 |
| nothing said | leave unset | 30000 (its `high`) | 40000 (`high`) |
| "high quality", close views | `max` | 50000 | 120000 |
| full density for baking or sculpting | `source` | 300000 | 300000 |

- The local numbers belong to the bridge and have already changed between versions. `comfy-bridge capabilities --json` (`quality_defaults`) is authoritative. The manifest records the target and the actual count in `local_generation.face_budget`.
- An explicit `triangle_budget` is a strict ceiling and overrides only the count, so `detail: "max"` with 8000 triangles keeps the preset's texture settings. The bridge accepts 1000–300000; below that Blender reduces the remainder.
- Leave `resolution` unset unless the user asks for it, and `atlas` too apart from the case below, so new workflow defaults are picked up. The bridge also adds its own texture pass when it can; `local_generation.texture` says which material was delivered and why it fell back. Pixal3D accepts neither an atlas nor a resolution other than 1024.
- Fewer triangles is not hand-modelled low-poly topology or deformation-friendly edge flow.
- The last column is higher because those sources are reduced afterwards by collapse decimation in Blender, which can tear meshes split along UV seams. `inspection.simplification.kept_fraction` shows how much survived, with a warning below 15%.

### Texture size for faces and fine patterns

For one TRELLIS.2 `image` of a character, a face, or gear with small painted detail, set `"atlas": 2048`. The default preset bakes a 1024 texture, too small for eyes and fine patterns, which come out smeared. The triangle target does not change.

- Leave `atlas` unset for ordinary props and quick previews, and with `detail` `max` or `source`, which already bake 2048 and 4096.
- `views` and Pixal3D already bake 2048 at the default resolution and reject the field.
- If a face is smeared but the silhouette is right, raise `atlas` before the triangle count. Use `detail: "max"` when the shape also lacks detail. A rerun makes a new mesh, so review the shape again; for a flaw in looks alone, offer it instead of starting it unless the user [left the fixes to you](../SKILL.md#how-far-to-change-a-generated-model).

```json
{"asset_id": "tailor", "image": "/abs/front.png", "atlas": 2048}
```

## What was observed

2026-12-22, comfy-bridge `dea99f6`, one sword, one character and one ruined chapel, before the current presets. A small sample on a workflow that is still changing, so re-check rather than quote it.

- Sword and character held their shape at 6000 triangles with both engines. The chapel did not: openings and wall bases collapsed with TRELLIS.2, and Pixal3D tore holes in the walls on all four workers tried. Use 30000 or more for buildings, thin walls and openwork; Pixal3D still showed small wall gaps at 30000.
- 2026-12-23, bridge 1.5.0: with nothing set, the chapel at 30000 kept its walls, tracery and openings in the inspected front and perspective views. TRELLIS.2 took 3–5 minutes at the new 1024 default and Pixal3D about 1.5 minutes.
- 2026-12-23, bridge 1.8.0, `views` with nothing else set, using renders of two existing characters. TRELLIS.2 from front and back, TRELLIS.2 from four views and Pixal3D from four views all kept every supplied direction on the correct side. Shapes only visible from behind, such as a tied bow and a sack, were reproduced; TRELLIS.2 changed the outline of the sack's opening. Colors only visible from behind or the side were not reliable: a brown leather back panel took the dress color, and dark stitching on the sack faded with Pixal3D. About 200 seconds for TRELLIS.2 and 75 for Pixal3D.
- 2026-12-24, bridge 1.9.1, TRELLIS.2, original concept art, one run each. A single character image with `atlas: 2048` gave clear eyes and embroidery (about 150 seconds). Two opaque 864×1152 views were padded to 1152×1152 with their backgrounds removed, and face and pose followed the art (about 195 seconds). The sack on that model had several small holes already present in the generator's output, although `inspection.passed` was true and the bridge reported no boundary edges, and its back lost the painted weave and stitching. Look for holes in the renders; the numeric checks do not find them.
- The same image and seed can give a visibly different model when another worker GPU runs the job. Keep an accepted GLB; do not expect a later run to reproduce it.

## Run and recover

`generate-plan <spec.json>` shows the engine, bridge task and options without contacting the gateway. `generate` records a request ID in `comfy-bridge.json` before submitting, waits for the verified download, then runs the usual Blender import.

- An incomplete revision keeps its request ID. `resume-generate <asset_id> <revision>` only queries and fetches that ID; it never submits again. A verified download is reused, so a Blender failure does not rerun inference.
- `submission_unknown` means the gateway may have accepted the job. Resume it. If the gateway reports no such job, check it with `comfy-bridge doctor --json` before deciding to generate again.
- `not_submitted` means the bridge refused the request before posting it: invalid input, a busy GPU, or a worker without the requested option (`NODE_INCOMPATIBLE`). Fix the cause and generate again.
- The bridge's `receipt.json` and `mesh-report.json` stay under the revision's `bridge/` folder. They can name the worker device; keep them local. The manifest carries the engine, options, bridge and workflow versions, bridge warnings and source mesh counts only. Read `local_generation.warnings` before approving, and compare `workflow_version` when two runs differ.
- Inspect the renders of a delivered GLB as usual; [how far to change it](../SKILL.md#how-far-to-change-a-generated-model) depends on the request. Read `local_generation.source_mesh.flagged_edges` as a hint about how fragile the source is under reduction.

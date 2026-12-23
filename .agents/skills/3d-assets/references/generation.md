# Generation choices

This is the one place that says which generator runs. Callers such as `game-vfx` hand over what the model must be and any generator or limit the user named; the choice is made here.

## Choose the path

| Step | Choice | When | Spec |
| --- | --- | --- | --- |
| 1 | **Tripo** | Only when the user explicitly asks for Tripo/Tripo3D. Paid; uploads the input to the vendor. | `provider: "tripo"` — see [TRIPO.md](../../../../docs/TRIPO.md) |
| 1 | **Local** | Everything else. Runs on the operator's own machines through `comfy-bridge`; not paid. | `provider: "local"` (default) |
| 2 | TRELLIS.2 | Local default. | `engine: "trellis"` (default) |
| 2 | Pixal3D | The user names it. | `engine: "pixal3d"` |

Also available: `provider: "import"` for a supplied mesh, `provider: "procedural"` only when the user asks for procedural geometry, and `provider: "trellis"`, the direct trellis.cpp runtime for a host that has no gateway.

- Pick the path before submitting. A failed or poor job is not a reason to move to Tripo, and a host without `comfy-bridge` does not silently use trellis.cpp: read `doctor` (`providers.local`, `providers.trellis`) and select the path the host actually has.
- "Local" means the operator's own hardware. The gateway can be another of their machines, so the reference image is sent to it. The gateway queues its own GPUs; the local `trellis` resource policy and GPU lock apply to the direct trellis.cpp path, not to bridge jobs. Blender work stays under the local Blender policy.
- Local generation takes one reference image. Multi-view input is wired only for Tripo here.

## Say how good, not how to tune

Translate the request into `detail`, into `triangle_budget` when the user or the target project gives a number, or into both. The adapter forwards only what the request states, as `--quality` and `--faces`. The bridge owns its defaults, what a preset means and the workflow behind it. It applies the target before UV mapping, so Blender normally has nothing left to remove.

| Request | `detail` | Local target in bridge 1.5.0 | Tripo, `import`, direct `trellis` |
| --- | --- | --- | --- |
| a quick look before the real run | `preview` | 6000, coarser geometry | 12000 |
| "low-poly", "lightweight", many copies | `low` | 6000 | 12000 |
| lighter than normal | `medium` | 15000 | 20000 |
| nothing said | leave unset | 30000 (its `high`) | 40000 (`high`) |
| "high quality", close views | `max` | 50000 | 120000 |
| full density for baking or sculpting | `source` | 300000 | 300000 |

- The local numbers belong to the bridge and have already changed between versions. `comfy-bridge capabilities --json` (`quality_defaults`) is authoritative. The manifest records the target and the actual count in `local_generation.face_budget`.
- An explicit `triangle_budget` is a strict ceiling and overrides only the count, so `detail: "max"` with 8000 triangles keeps the preset's texture settings. The bridge accepts 1000–300000; below that Blender reduces the remainder.
- Leave `resolution` and `atlas` unset unless the user asks for them, so new workflow defaults are picked up. The bridge also adds its own texture pass when it can; `local_generation.texture` says which material was delivered and why it fell back. Pixal3D accepts neither an atlas nor a resolution other than 1024.
- Fewer triangles is not hand-modelled low-poly topology or deformation-friendly edge flow.
- The last column is higher because those sources are reduced afterwards by collapse decimation in Blender, which can tear meshes split along UV seams. `inspection.simplification.kept_fraction` shows how much survived, with a warning below 15%.

## What was observed

2026-12-22, comfy-bridge `dea99f6`, one sword, one character and one ruined chapel, before the current presets. A small sample on a workflow that is still changing, so re-check rather than quote it.

- Sword and character held their shape at 6000 triangles with both engines. The chapel did not: openings and wall bases collapsed with TRELLIS.2, and Pixal3D tore holes in the walls on all four workers tried. Use 30000 or more for buildings, thin walls and openwork; Pixal3D still showed small wall gaps at 30000.
- 2026-12-23, bridge 1.5.0: with nothing set, the chapel at 30000 kept its walls, tracery and openings in the inspected front and perspective views. TRELLIS.2 took 3–5 minutes at the new 1024 default and Pixal3D about 1.5 minutes.
- The same image and seed can give a visibly different model when another worker GPU runs the job. Keep an accepted GLB; do not expect a later run to reproduce it.

## Run and recover

`generate-plan <spec.json>` shows the engine, bridge task and options without contacting the gateway. `generate` records a request ID in `comfy-bridge.json` before submitting, waits for the verified download, then runs the usual Blender import.

- An incomplete revision keeps its request ID. `resume-generate <asset_id> <revision>` only queries and fetches that ID; it never submits again. A verified download is reused, so a Blender failure does not rerun inference.
- `submission_unknown` means the gateway may have accepted the job. Resume it. If the gateway reports no such job, check it with `comfy-bridge doctor --json` before deciding to generate again.
- `not_submitted` means the bridge refused the request before posting it: invalid input, a busy GPU, or a worker without the requested option (`NODE_INCOMPATIBLE`). Fix the cause and generate again.
- The bridge's `receipt.json` and `mesh-report.json` stay under the revision's `bridge/` folder. They can name the worker device; keep them local. The manifest carries the engine, options, bridge and workflow versions, bridge warnings and source mesh counts only. Read `local_generation.warnings` before approving, and compare `workflow_version` when two runs differ.
- A delivered GLB is still a draft: inspect the renders as usual, and read `local_generation.source_mesh.flagged_edges` as a hint about how fragile the source is under reduction.

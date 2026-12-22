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

## Say how dense, not how to tune

Translate the request into `detail`, or into `triangle_budget` when the user or the target project gives a number. The adapter forwards one of them to the bridge as `--quality` or `--faces`. The bridge owns what a level means and applies the target before UV mapping, so Blender normally has nothing left to remove.

| Request | `detail` | Bridge target today |
| --- | --- | --- |
| "low-poly", "lightweight", background or mobile props | `low` | 6000 |
| nothing said | `medium` (default) | 30000 |
| "high quality", close views | `high` | 120000 |
| maximum source density, later baking or sculpting | `max` | 300000 |

- The numbers belong to the bridge; `comfy-bridge capabilities --json` (`target_faces`) is authoritative. The manifest records the target and the actual count in `local_generation.face_budget`.
- An explicit `triangle_budget` is a strict ceiling. The bridge accepts 1000–300000; below that Blender reduces the remainder.
- Density is not texture or generation quality. Leave `resolution` and `atlas` unset unless the user asks for them: engine and texture workflows are still being changed in the bridge, and unset options pick up its current defaults. Pixal3D accepts neither an atlas nor a resolution other than 1024.
- Fewer triangles is not hand-modelled low-poly topology or deformation-friendly edge flow.

Tripo, `import` and direct `provider: "trellis"` are still reduced afterwards by collapse decimation in Blender, which can tear meshes split along UV seams. Their levels are therefore 12000 / 40000 / 120000 / 300000. `inspection.simplification.kept_fraction` shows how much survived, with a warning below 15%.

## What was observed

2026-12-22, comfy-bridge `dea99f6`, one sword, one character and one ruined chapel. A small sample on a workflow that is still changing, so re-check rather than quote it.

- Sword and character held their shape at 6000 with both engines. The chapel did not: openings and wall bases collapsed with TRELLIS.2, and Pixal3D tore holes in the walls on all four workers tried. Use `medium` or more for buildings, thin walls and openwork; Pixal3D still showed small wall gaps at 30000.
- The same image and seed can give a visibly different model when another worker GPU runs the job. Keep an accepted GLB; do not expect a later run to reproduce it.

## Run and recover

`generate-plan <spec.json>` shows the engine, bridge task and options without contacting the gateway. `generate` records a request ID in `comfy-bridge.json` before submitting, waits for the verified download, then runs the usual Blender import.

- An incomplete revision keeps its request ID. `resume-generate <asset_id> <revision>` only queries and fetches that ID; it never submits again. A verified download is reused, so a Blender failure does not rerun inference.
- `submission_unknown` means the gateway may have accepted the job. Resume it. If the gateway reports no such job, check it with `comfy-bridge doctor --json` before deciding to generate again.
- `not_submitted` means the bridge refused the request before posting it: invalid input, a busy GPU, or a worker without the requested option (`NODE_INCOMPATIBLE`). Fix the cause and generate again.
- The bridge's `receipt.json` and `mesh-report.json` stay under the revision's `bridge/` folder. They can name the worker device; keep them local. The manifest carries the engine, options, bridge and workflow versions, bridge warnings and source mesh counts only. Read `local_generation.warnings` before approving, and compare `workflow_version` when two runs differ.
- A delivered GLB is still a draft: inspect the renders as usual, and read `local_generation.source_mesh.flagged_edges` as a hint about how fragile the source is under reduction.

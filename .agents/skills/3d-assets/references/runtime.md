# Runtime commands

The wrapper accepts all `assetctl` arguments. In the runtime repository itself, use `uv run --no-sync python -m asset_auto.cli ...` after `uv sync`. The `--no-sync` form avoids reinstalling a Windows executable while another process is serving the viewer.

The wrapper supports `--execution local|windows|auto`, `runtime-status` and `runtime-configure`. Read [execution-setup.md](execution-setup.md) for OS-specific preparation, registration and stable job routing; read [windows-bridge.md](windows-bridge.md) for cross-host file transfer. Runtime commands below are unchanged.

Read [resource policy](../../../../docs/RESOURCES.en.md) for private host settings, precedence and enforcement limits. `resources --runtime <name>` inspects a plan without model execution; `doctor` includes resource diagnostics. Keep GPU UUIDs and actual budgets out of committed specs. Wait for a busy selected GPU or Blender slot; do not choose another device or loosen policy automatically. A missing GPU or unsupported policy is a blocker, not CPU inference support. For custom commands, `resources --runtime blender --exec -- <blender> ...` applies the guarded launcher; `--shell-prefix` prints that launcher prefix with its resolved root, not merely environment assignments.

```text
doctor
resources --runtime trellis|blender
generate-plan <spec.json>
generate <spec.json> [--async]
resume-generate <asset_id> <revision> [--async]
process-plan <request.json>
process <request.json> [--async]
prepare-segment <asset_id> <revision> [--async]
resume-process <asset_id> <revision> [--async]
motion-plan <request.json>
motion <request.json> [--async]
resume-motion <asset_id> <revision> [--async]
tripo-plan <spec.json>
tripo-balance
resume-tripo <asset_id> <revision> [--async]
tripo-process-plan <request.json>
tripo-process <request.json> [--async]
resume-tripo-process <asset_id> <revision> [--async]
edit <changes.json> [--async]
blender-build <request.json> [--async]
blender-edit <request.json> [--async]
merge-animations <request.json> [--async]
compare-animations <request.json>
resume-blender-build <asset_id> <revision> [--async]
resume-blender-edit <asset_id> <revision> [--async]
resume-merge-animations <asset_id> <revision> [--async]
job <job_id>
list
pack-textures <asset_id> <revision> [--size PIXELS] [--quality 90] [--async]
inspect <asset_id> <revision>
assess <request.json> [--async]
review <asset_id> <revision> --result pass|fail --notes "Specific observations"
godot <asset_id> <revision>
serve --port 8765
mcp
```

`generate` and `edit` produce GLB/source, numeric inspection and local PNG renders. They do not run Godot, launch a server, build a web app or require browser inspection. Use the host image-inspection tool to review PNGs. New generation defaults to `local` (comfy-bridge, engine `trellis` or `pixal3d`) and requires a reference `image` or 2–4 named `views`; see [generation choices](generation.md). `generate-plan` is offline. `resume-generate` continues an incomplete local or Tripo generation from its recorded job and never submits a new one. MCP equivalents are `generate_plan` and `resume_asset_generation`. Explicitly user-selected `tripo` accepts single-image or named multiview input; `procedural` only runs an existing recipe of primitives. Read the [Tripo guide](../../../../docs/TRIPO.md) before any paid submission.

`tripo-plan` is local and makes no API calls. `tripo-balance` queries the account without submitting generation. `resume-tripo` continues an incomplete revision with a known remote task; it does not create another paid task. A completed revision remains immutable, and an unknown submission outcome must be reconciled rather than blindly resubmitted.

For `rig`/`animate`/`segment`, read the [character guide](../../../../docs/CHARACTERS.md). General `process` rigs (SkinTokens) and segments (GeoSAM2 or by shape) through comfy-bridge and makes procedural motion in Blender. `process-plan` checks the exact source without submitting. `prepare-segment` fetches a hash-bound twelve-view context under `.work/`; the agent inspects it and authors named pixel prompts. `resume-process` uses the child's saved provider/request and reuses verified outputs where available. MCP equivalents are `process_plan`, `process_asset`, `prepare_local_segmentation`, and `resume_asset_processing`.

For [parts made by code](code-built.md), `blender-build` runs your script in an empty scene, turns curves, text and modifiers into meshes, exports, inspects and renders the result as a new asset. `resume-blender-build` continues an interrupted one from its saved script and inputs. MCP names are `build_in_blender` and `resume_blender_build`.

For local custom edits and clip assembly, read the [Blender guide](../../../../docs/BLENDER.md). `blender-edit` snapshots an exact parent's GLB/Blend and trusted Python script, preserves existing clips by default, and exports/reviews a new revision. `merge-animations` retains the base model and transfers compatible selected clips. Their resume commands use the incomplete child and saved inputs; an `authored.blend` execution checkpoint avoids rerunning the script after a render failure. MCP names are `edit_in_blender`, `merge_asset_animations`, `resume_blender_edit`, and `resume_animation_merge`. Generation provider does not choose the editing method.

Use read-only `compare-animations` / MCP `compare_asset_animations(request)` after scoped clip edits to detect changes outside declared `changed_clips`. It compares final GLB channel/time data and core model context without Blender or new revisions. See [comparison limits and recovery](../../../../docs/BLENDER.md#개별-클립-수정과-보존-비교); differing data requires diagnosis, and unchanged data is not visual approval.

For human motion, read [MOTION.md](../../../../docs/MOTION.md). `motion-plan` checks the source, observed SOMA-to-target map and clip conflicts without submitting. `motion` creates a child: motion from a video, text or an earlier bridge job, mapped to the rig, with existing clips retained. `resume-motion` queries the recorded job and reuses received files and the authoring checkpoint. MCP names are `motion_plan`, `apply_motion` and `resume_motion`.

The `tripo-process` family and its MCP tools retain explicit Tripo selection; they never silently replace local work. Known remote stages are resumed without duplicate submission; a resumed free rig-check can lead to the first paid rig stage in the original request. Read the [paid processing guide](../../../../docs/TRIPO.md#리깅애니메이션부품-분리) when that provider is requested.

`godot` and `serve` are optional. Use the target project's relevant importer when integration warrants it. Start/open the viewer only for a requested interactive preview or browser check. `serve` binds only to 127.0.0.1; the viewer is http://127.0.0.1:8765/. On Windows use `start-viewer.cmd` for a retained background server. On Linux use `sh start-viewer.sh` and retain its terminal. Opening a browser does not start the server. Selecting a revision in the viewer records its Three.js load/draw result; that is not visual approval.

Use actual sampled frame PNGs for agent animation review; a static browser draw does not validate motion.

`assess` optionally records a purpose/representation/playback contract and evaluates selected final GLB clips with critical-frame selection. Read [QUALITY.md](../../../../docs/QUALITY.md) for budgets, actual measurement scope and evidence coverage. Static contracts do not start Blender; motion assessment needs Blender only. MCP equivalents are `assess_asset` and `asset_usage`. `usage.json`, `assessment.json` and `assessments/q.../` are sidecars; the GLB/source/manifest are unchanged. Usage metadata follows clip renames/selection on completed-revision merges without inheriting quality approval.

## A lighter copy for delivery

`pack-textures` writes `packed/asset.glb` into the folder of a finished revision. Pictures become JPEG and, with `--size`, smaller. Geometry, rig, clips and material settings stay exactly as they are, and the revision itself is not touched. Packing again replaces the copy. MCP name: `pack_asset_textures`.

- **`--size`** is the longest side of colour and normal pictures; roughness, metalness and occlusion get half of it. Without it every picture keeps its pixels. 1024 suits background props, 2048 a face or anything seen close up. When the user asked for full texture quality, deliver the original and make no copy.
- **Cut-outs** with transparency stay PNG and only shrink. **Left as they are:** pictures drawn without smoothing, such as pixel art and palettes, pictures up to 64 pixels, pictures that serve both as colour and as data, and WebP or KTX2 pictures with their stand-ins.
- **Look at the result.** `before-front.png`, `before-perspective.png` and `before-detail.png` lie beside the same views of the copy. Compare the close view first: blurred grain, blocks, coloured rims or stains on smooth metal call for a larger size or a higher quality. `report.json` lists the PNG and JPEG pictures with use and size. Its `mean_change`, from 0 to 255, is what the encoding changed after any shrinking; a high number on a noisy picture is normal. The picture memory is an estimate for uncompressed pictures with mipmaps.
- **Work on from the original,** never from the packed copy: edits, rigging and a later repack start from the finished revision.

For first installation, personal-skill links or MCP client setup, read the repository's [INSTALL.md](../../../../INSTALL.md). This wrapper requires the shared checkout and its `.venv`; copying only the skill folder is insufficient.

Each completed revision lives in `<runtime-root>/.assets/<asset_id>/<revision>/`:

- `source.blend`: editable source; named parts survive procedural generation.
- `asset.glb`: self-contained Y-up, meter-scale engine/web export.
- `front.png`, `back.png`, `left.png`, `right.png`, `perspective.png`: actual Blender renders.
- `inspection.json`: measured geometry, per-part dimensions (Blender Z-up), materials and warnings.
- `manifest.json`: immutable generation/edit metadata, parent revision, source/tool versions, file hashes.
- `review.json`: explicit agent/human visual observations, when recorded.
- `godot.json`: real Godot import/instantiation/material/convex-collision check, when run.
- `three.json`: browser-reported GLTFLoader + WebGL draw check, when viewed.
- `packed/`: the lighter copy with its report and comparison views, when made.
- Worker requests/logs, copied input references and raw generated GLB for inference providers.
- `comfy-bridge.json`: request ID, state, requested and applied options of the revision's bridge job; `bridge/<id>/` holds the verified download with its private `receipt.json`. The manifest summarizes a generation as `local_generation` and other jobs inside `local_processing`.
- `tripo.json`: Tripo task ID, status and provenance for paid cloud generation, including an interrupted/incomplete revision.
- `processing.json`: exact parent request and source hash. Completed manifest retains original generation provenance and adds `local_processing` or `remote_processing`.
- `local-process.json`, `local-motion.json`: local method, bindings, output hashes and checks. Rigging and segmentation also have `comfy-bridge.json` and `bridge/<id>/`. The presets' `local-motion.json` includes dense grounding checks. `rig-input.glb` is the joined copy sent for a model of several objects.
- `authoring-request.json`: bound request/input hashes for `blender-build`, `blender-edit` or `merge-animations`; `input.glb`, `input.blend`, `script.py`, `input-NAME.*` or `animation-N.glb` are immutable snapshots as applicable.
- `authored.blend`, `authoring-executed.json`: script execution checkpoint; `authoring.json` or `animation-merge.json` records the result, retained as manifest `local_processing`.
- Tripo processing checkpoints retain free/paid stage task IDs for remote recovery.
- `animation-previews.json`: up to 8 clips × 3 sampled frame paths from one perspective camera, marked `single_view_overview`. Compare `sampled_clips` and `total_clips`; these overviews do not establish multi-angle motion quality. `assess` defaults to front/right/back of selected moments, within its total image budget, and records missing views.
- `motion-request.json`, `motion-video.*`, `motion-inference.json`, `motion.npz` and the other received motion files, `retarget-map.json`: motion request and inputs, received motion with hashes, and target mapping with the corrections made; kept separately from mesh-generation provenance.
- `part-previews.json`: up to 32 individual part PNGs for segmentation and subsequent static part review; `truncated: true` marks incomplete preview coverage.

An incomplete revision has no manifest and is excluded from the library. Jobs retain success/failure and results under `.assets/jobs/`. Inspect failure logs before retrying; a failure never replaces the previous completed revision. For Tripo, preserve the task record and use known-task resume to avoid another charge.

The runtime configuration is optional, local, and ignored by Git: `asset-system.local.json` with `blender`, `comfy_bridge`, `trellis`, `godot`, `browser`, `models` path overrides. Environment overrides: `ASSET_AUTO_ROOT`, `ASSET_AUTO_BLENDER`, `ASSET_AUTO_BROWSER`, `ASSET_AUTO_COMFY_BRIDGE`, `ASSET_AUTO_TRELLIS`, `ASSET_AUTO_GODOT`, `ASSET_AUTO_MODELS`. Without an override `comfy-bridge` is found on PATH; its own gateway settings stay in its private configuration. Relative tool/model paths resolve against the runtime root.

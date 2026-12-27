# Architecture and data flow

[한국어](ARCHITECTURE.md) | **English**

The system splits the work three ways.

| Who | What |
| --- | --- |
| **LLM + 3d-assets skill** | Decides what to make and the acceptance criteria, chooses the method, looks at results, judges and corrects |
| **comfy-bridge** | Local AI inference that finishes from its input without a decision: model generation, rig drafts, part segmentation, motion drafts |
| **This runtime** | Validates requests, submits and resumes bridge jobs, runs Blender, stores revisions, measures and renders |

Work that needs looking and correcting does not go into the bridge, and inference that finishes on its own does not go into the skill. A model upgrade then touches only the bridge, and a change in judgment touches only the skill.

```mermaid
flowchart TD
    A[Request] --> B[LLM: goal, acceptance criteria, method]

    B -- usual path --> G1
    B -. user names Tripo .-> T[Tripo API, paid]
    B -. user asks for direct modelling .-> D[LLM models directly in Blender]
    B -. existing file .-> I[Import]

    subgraph CB[comfy-bridge: inference without decisions]
        G1[Model generation<br/>TRELLIS.2 / Pixal3D]
        R1[Rig draft<br/>SkinTokens]
        S1[Part segmentation<br/>GeoSAM2 / shape]
        V1[Motion draft<br/>GEM-X / Kimodo / transition]
    end

    G1 --> F[Blender: clean up, export, measure, render]
    T --> F
    D --> F
    I --> F
    F --> REV[New revision: GLB, editable source, renders, records]
    REV --> L{LLM looks and judges}

    L -- something to fix --> E[LLM edits<br/>shape, material, rig, motion, clip merge]
    L -- needs a rig --> R1
    L -- needs parts --> S1
    L -- needs human motion --> MO[Motion goal<br/>LLM is free to choose the means]
    MO -- video or text --> V1
    MO -- its own work --> E
    L -. hair requested .-> H[AnyHair, runs on this machine]

    R1 --> F
    S1 --> F
    V1 --> F
    E --> F

    L -- accepted --> K[Deliver GLB]
    K -. when needed .-> X[Target engine check / web preview]
```

Solid lines are the default path. Dotted lines are taken only on request or when needed. Paid Tripo also offers rigging, presets and segmentation, all of which the user must name. Generation and processing provenance are recorded separately.

## Implementation map

| Location | Responsibility |
| --- | --- |
| [Skill](../.agents/skills/3d-assets/SKILL.md) | Intent, provider choice, review and shared-runtime wrapper |
| [models.py](../src/asset_auto/models.py) | Validated requests, field bounds and rejection of extra fields |
| [cli.py](../src/asset_auto/cli.py), [mcp_server.py](../src/asset_auto/mcp_server.py) | CLI and optional stdio MCP |
| [jobs.py](../src/asset_auto/jobs.py) | Submission, worker process, status and logs |
| [pipeline.py](../src/asset_auto/pipeline.py) | Tools, input copies and completion |
| [comfy_bridge.py](../src/asset_auto/comfy_bridge.py) | `comfy-bridge` submission, queries and hash checks, shared by generation, rigging, segmentation and motion |
| [blender_worker.py](../src/asset_auto/blender_worker.py) | Static authoring/editing, normalization, reduction, renders and export |
| [blender_character_worker.py](../src/asset_auto/blender_character_worker.py) | Rig/weight/clip preservation, shared transforms and motion previews |
| [authoring.py](../src/asset_auto/authoring.py) | Hash-bound script/merge requests, parent validation and recovery |
| [Authoring worker](../src/asset_auto/blender_authoring_worker.py), [context tools](../src/asset_auto/blender_authoring_tools.py) | Trusted local Python and execution checkpoints |
| [animation_merge.py](../src/asset_auto/animation_merge.py) | Compatible named clip transfer while retaining the base GLB |
| [animation_compare.py](../src/asset_auto/animation_compare.py) | Read-only exact clip/model preservation comparison |
| [assessment.py](../src/asset_auto/assessment.py), [motion_quality.py](../src/asset_auto/motion_quality.py), [assessment worker](../src/asset_auto/blender_assessment_worker.py) | Usage-driven final-GLB measurements and critical renders |
| [usage.py](../src/asset_auto/usage.py) | GLB-bound intent propagation through clip selection/renaming |
| [tripo_process.py](../src/asset_auto/tripo_process.py) | Paid processing stages, remote checkpoints and recovery |
| [local_process.py](../src/asset_auto/local_process.py) | Rig and segment requests, bound to source and view hashes |
| [blender_rig_parts_worker.py](../src/asset_auto/blender_rig_parts_worker.py) | Joins a model of several objects for rigging and returns the skeleton and weights to the original objects |
| [motion.py](../src/asset_auto/motion.py), [blender_motion_retarget.py](../src/asset_auto/blender_motion_retarget.py) | Applies motion from a video, text or an earlier job to an existing rig as a new clip |
| [blender_motion_worker.py](../src/asset_auto/blender_motion_worker.py) | Observed bone mapping, procedural IK and dense floor checks |
| [store.py](../src/asset_auto/store.py) | Revisions, completed library and atomic JSON |
| [Godot validator](../src/asset_auto/godot_validate.gd) | Import, scene, mesh and collision checks |
| [web.py](../src/asset_auto/web.py), [web client](../web/src/main.js) | Loopback API, file routes and Three.js rendering |
| [bootstrap.py](../scripts/bootstrap.py) | Pinned core downloads |

## Generation and editing

Default `local` requires one `image` or 2–4 `views` including front, and submits through the installed `comfy-bridge` CLI to the operator's gateway (`engine`: `trellis` by default or `pixal3d`); the verified result becomes `generated.glb` and enters Blender processing. The request ID is written to `comfy-bridge.json` before submission, and `resume-generate` only queries that ID for an interrupted revision. `provider: "trellis"`, which runs trellis.cpp on this machine, is kept for older revisions and is used for new work only when the user names it. Selection and `detail` levels are in [generation choices](../.agents/skills/3d-assets/references/generation.md). Explicit `tripo` uploads one image or 2–4 named views including front, then uses the same processing path. Keys/GPU failures do not select a fallback. The skill prohibits reconstructing references from primitives or bypassing inference through imports; requests combining `image` with `procedural`/`import` are also rejected.

Tripo planning is local/read-only. The default 100-credit guard compares estimates only; standard generation is estimated at 30. Explicit standard work proceeds without repeated confirmation. Upload/submission/poll/download are separate stages, and task IDs are saved before polling. Resume known tasks; unknown submission outcomes are not automatically retried. See [Tripo](TRIPO.en.md).

`procedural` is for explicitly requested primitive assemblies. `import` accepts supplied GLB/Blend files. The static path flattens hierarchy for normalization and rejects rigs/animation. `character` requires a rig; `animated` preserves actual object/morph clips without one. Both use the character worker to retain hierarchy/motion. Existing static edits do not repeat inference; rigged/animated editing uses `blender-edit`.

Static generation/import aligns floor origin and requested height after final reduction. Edits read the parent's `source.blend` without repeating whole-model height/origin normalization. Characters are not automatically flattened/reduced. Required scale/floor alignment uses a common Empty parent for mesh and rig, preserving relative binding/motion.

Material edits isolate selected parts so color/roughness changes do not spread unintentionally. `part: "*"` scale still acts around individual object origins, not a shared assembly pivot. Reduction is not texture rebaking, and welding/smooth shading does not automatically repair holes or damaged geometry.

`process` verifies the parent's current GLB hash and saves rig/animate/segment output in a new revision. Rig and segment inference runs in comfy-bridge; the job ID is recorded before submission, and an interrupted job is queried by that ID. SkinTokens accepts one mesh, so a model of several objects is sent as a joined copy and the result is put back on the original objects. The `animate` presets use no inference; they use observed bones and compatible merging to preserve other clips. The character worker reimports final GLB motion for dense floor checks, distinguishing intermediate/final evidence by SHA256.

`blender-edit` snapshots GLB/Blend/script into a hash-bound `authoring-request.json`. It runs trusted local Python with `context` and `bpy`, not a sandbox. Existing actions are protected by default. An `authored.blend` execution checkpoint separates script execution from recoverable rendering/export. Intended object/morph rest changes use `capture_rest()`.

`merge-animations` validates the completed base and revision/external source copies, transferring only compatible clips. Base geometry/skin/rest state is preserved and conflicting names fail by default. Different rigs need explicit mapped constraint/bake authoring. See [Blender](BLENDER.en.md).

`compare-animations` and MCP `compare_asset_animations` call one read-only function, returning input hashes, intended clip edits and time/interpolation/transform/core-model differences. They do not run Blender, enqueue a job, create a revision or write review records. Unknown/changed data is not automatically equivalent; actual deformation/playback review remains separate. See the [comparison contract](BLENDER.en.md#editing-one-clip-and-comparing-preservation).

`motion` puts motion from one of a video of one person, text or a finished motion job on an existing rig as a new clip. The received files and the transferred result are stored separately and bound by hash, and only the new clip is merged into the original GLB, so other clips keep their data. The automatic result is a draft; correction and approval belong to the agent. See [making human motion](MOTION.en.md).

Named segmentation first prepares twelve 1024px views bound by hash to the source. The agent names parts and supplies observed positive/negative pixels; end-user annotation is not required. GeoSAM2 propagates masks, preserving unclassified faces and original triangles/UVs/materials/normals/positions even above budget. Individual parts need inspection before semantic approval; disconnected components alone are not semantic segmentation. Without points the model is split automatically by shape and the names carry no meaning.

Local operations record `local_processing`, retaining original generator provenance. Explicit Tripo records `remote_processing` with orientation, rig ID and paid-stage checkpoints. See [characters](CHARACTERS.en.md) and [Tripo processing](TRIPO.en.md#rigging-animation-and-segmentation).

## Execution state and quality state

Optional `assess` writes GLB-bound `usage.json`, latest `assessment.json` and per-call `assessments/q.../` evidence. Static usage does not run Blender. Usage follows surviving/renamed clips through edits/merges but does not inherit approval. Numerical, visual, functional and project evidence remain separate; see [quality](QUALITY.en.md).

| State or record | Meaning |
| --- | --- |
| `submitted` | A job/process was created |
| `queued` / `running` | Waiting or executing, potentially waiting for the gateway or a Blender slot |
| `succeeded` | Pipeline completed, not automatic visual approval |
| `failed` / `interrupted` | Execution failed or worker disappeared |
| Manifest `numeric_checks_passed` / `needs_repair` | Numerical inspection state |
| `review.json` | Actual agent visual judgment |
| `tripo.json` | Remote task/provenance, including incomplete revisions |
| `processing.json`, stage checkpoints | Requested processing and free/paid stage state |
| `local-process.json`, backend records | Source/context binding and local inference/checks |
| Preview indexes | Actual animation-frame or segmentation-part image paths |
| `godot.json` / `three.json` | Separate importer or browser-render evidence |

Manifest review/engine values are completion-time snapshots. Later sidecars provide current validation; library/API data merges relevant sidecars and the browser shows current loading results. Missing optional checks do not mean failed generation.

Review five overview views for new results and affected views for narrow edits, plus relevant motion/part evidence. Runtime generation/editing produces five overview renders, while Godot/web startup remains explicit. The shared viewer's static loading does not validate motion playback.

Job files survive restarts, but lost computation is not automatically continued. A vanished running worker becomes `interrupted`. Inspect logs before retrying. Known Tripo tasks may still be running remotely and are resumed without duplicate spending. `resume-process` follows the saved incomplete child's provider/request; bridge jobs are queried by their recorded ID and never submitted again, and received files are reused after a hash check. Completed revisions are immutable.

## Files on disk

```text
.runtime/                  Tools, models, caches and installation provenance
.assets/
  jobs/<job_id>/           job.json and worker.log
  <asset_id>/<revision>/
    manifest.json         Completion marker, parent, request and hashes
    source.blend          Authoring source
    asset.glb             Delivery file
    inspection.json       Measurements and warnings
    tripo.json            Optional remote task/provenance
    processing.json       Processing request and parent hash
    local-process.json    Local method, output hashes and checks
    comfy-bridge.json     Bridge job ID and state; received files in bridge/<id>/
    motion-request.json / motion-inference.json / retarget-map.json
                          Motion request / received motion / bone map and corrections
    animation-previews.json / part-previews.json
    front.png ...         Five overview renders
    review.json           Actual visual review
    godot.json / three.json
    godot/                Optional integration-check project
.work/                    Temporary specs, smoke evidence and viewer logs
.secrets/                 Private credentials, excluded from Git
web/dist/                 Local viewer build
```

Do not overwrite completed source/GLB/manifest files. Review sidecars and verification projects can be updated separately. Keep failed partial directories for diagnosis instead of blanket cleanup.

## Runtime boundaries

Core bootstrap installs Blender only. Local inference runs on the gateway that `comfy-bridge` is connected to, which also manages GPU order and model versions, so this machine needs neither an inference GPU nor model weights. Input images, models and videos are sent to the operator's gateway. Blender renders use CPU Cycles. The viewer binds to `127.0.0.1` with explicit file routes; it has no generation/script-execution API.

Only two things run inference on this machine: the [hair tool](../.agents/skills/3d-assets/references/hair.md), used only on request, and `provider: "trellis"`, kept for older revisions. The latter serializes GPU work with a file lock per runtime root.

An explicit Tripo-only setup needs Python, Blender and a key. It uploads inputs and incurs paid work while retaining the same local storage, review and editing rules.

General automatic retarget solvers, retopology and texture rebaking are not implemented. Inference/execution success and final quality are checked separately for every method.

# Optional Tripo3D API

[한국어](TRIPO.md) | **English**

The default generator is TRELLIS.2 through comfy-bridge. Select `provider: "tripo"` **only when the user explicitly requests Tripo/Tripo3D**. A key, unavailable GPU or multiview references do not automatically select it. Tripo uploads input images to an external service and consumes paid credits.

The generation adapter accepts a single image or 2–4 views including front, then runs Blender processing, five-view renders and GLB export. Selecting Tripo generation does not select paid editing. Subsequent work can use [local Blender authoring/merging](BLENDER.en.md) or [local rigging/segmentation](CHARACTERS.en.md). Paid processing below requires its own explicit selection. No automatic engine/viewer startup is included. Direct text-to-model and advanced generation-quality options are not implemented.

An explicit standard-generation request covers **one generation per requested asset**, without repeated credit confirmation. The optional `tripo.max_credits` estimate guard defaults to 100; the standard-generation estimate is 40. A 100-credit guard is not a retry allowance. If the user requests both single-image and multiview tests, one of each is within that scope. A smaller user budget takes priority. Unrequested variants, upgrades and additional paid regeneration are not included.

## Setup and credentials

Reuse an existing installation. For a Tripo-only setup, follow [INSTALL](../INSTALL.md#optional-tripo-cloud-provider): Python and Blender are needed, without comfy-bridge.

Configure one of:

- Process environment variable `TRIPO_API_KEY`.
- A file containing only the key at `<runtime-root>/.secrets/tripo_api_key`.
- An alternate private file selected by absolute `TRIPO_API_KEY_FILE`.

Enter credentials through a local editor/secret manager, not chat, request JSON, command arguments, logs or shared MCP configuration. Ensure the CLI/MCP process can read the selected environment/file. `.env` is not automatically loaded.

```sh
uv run --no-sync python -m asset_auto.cli doctor
uv run --no-sync python -m asset_auto.cli tripo-balance
```

`doctor` checks local readiness. `tripo-balance` reads account credits without creating a generation. Without credentials, complete local validation and report live tests as unfinished.

## Inputs and cost estimates

| Item | Adapter contract |
| --- | --- |
| Model | `v3.5-20261108` (H3.5, default) or `v3.1-20260211` (H3.1) |
| Single image | `image`: local PNG/JPG/JPEG |
| Multiview | `views`: required `front` plus at least one of `left`, `back`, `right` |
| Upload | At most 20 MB per image; no WebP |
| Output options | Standard geometry, textures and PBR; original-image texture alignment |
| Seed | Request `seed` is used for model and texture seeds |
| Estimate | Per single-image or multiview generation: 40 credits with v3.5, 30 with v3.1 |
| Guard | Optional integer `tripo.max_credits`, 1–100000, default 100 |

Estimates were checked on **2026-12-27** and can change with service/model pricing. H3.5 is the model Tripo currently recommends, so it is the default. When the user's limit is at least 30 but below 40, `"model": "v3.1-20260211"` fits it; say so in the report when you do this. The guard blocks locally estimated over-budget submissions; it is **not a server-enforced spending cap, guaranteed charge or account-wide budget**. See [official pricing](https://developers.tripo3d.ai/en/pricing).

Views must depict the same object/design/colors/proportions as separate named images. A collage is not multiple input views; do not duplicate images to fill missing directions. Adapter limits follow the referenced official [upload](https://developers.tripo3d.ai/en/docs/files), [single-image](https://developers.tripo3d.ai/en/docs/generation-image-to-model/standard) and [multiview](https://developers.tripo3d.ai/en/docs/generation-multiview-to-model/standard) interfaces.

## Requests

> `$3d-assets` Use Tripo3D with these front/back chest images and inspect the model renders.

Save `.work/tripo.json`, replacing the image path:

```json
{
  "asset_id": "chest-tripo",
  "provider": "tripo",
  "image": "/absolute/path/chest.png",
  "prompt": "A 75 cm wooden treasure chest",
  "triangle_budget": 12000,
  "target_height": 0.75,
  "seed": 42
}
```

For multiview, use `views` instead of `image`; front/back alone is sufficient:

```json
{
  "asset_id": "chest-tripo-multiview",
  "provider": "tripo",
  "views": {
    "front": "/absolute/path/chest-front.png",
    "back": "/absolute/path/chest-back.png"
  },
  "triangle_budget": 12000,
  "target_height": 0.75,
  "seed": 42
}
```

Both examples use the default model `v3.5-20261108` and guard 100. If the user supplies a smaller cap, include it, such as `tripo: {"max_credits": 20}`. Below-estimate budgets reject submission and must not be silently increased.

`image` and `views` are mutually exclusive. `prompt` records intent/provenance, not image generation or text-to-model. TRELLIS `resolution`/`atlas` are not Tripo quality controls. `triangle_budget` applies to local Blender processing; review silhouette and texture after reduction.

## Plan, submit and review

```sh
uv run --no-sync python -m asset_auto.cli tripo-plan .work/tripo.json
uv run --no-sync python -m asset_auto.cli tripo-balance
uv run --no-sync python -m asset_auto.cli generate .work/tripo.json --async
uv run --no-sync python -m asset_auto.cli job JOB_ID
```

`tripo-plan` checks local inputs/model/estimate without uploads or API calls. The agent checks plan/balance internally and proceeds within authorized scope. Do not stop to request `max_credits` or repeated approval for the same standard request.

Poll the returned job through completion instead of resubmitting a slow request. Then inspect measurements and five actual PNG views following the [quick start](../QUICKSTART.en.md#4-inspect-the-model), and record observations with `review`. API availability does not establish superior quality or speed.

## Interruption and recovery

`tripo.json` records the remote task, progress and provenance. Remote work may continue after a local worker stops. Incomplete revisions are absent from the library; query `job JOB_ID`. Saved `recovery.asset_id`/`revision` identifies the child even after failure/interruption and is also exposed by MCP `asset_job_status` and synchronous errors. That location alone does not prove a paid submission occurred; resume requires a recorded task ID.

For an incomplete revision with a **known task ID**:

```sh
uv run --no-sync python -m asset_auto.cli resume-tripo ASSET_ID REVISION --async
uv run --no-sync python -m asset_auto.cli job JOB_ID
```

Resume polls the existing task, downloads and processes its result without creating another paid task. Completed revisions are immutable; static `edit` or broader `blender-edit` creates a new local revision without paid regeneration.

**Fetch results within 7 days.** Tripo deletes the files seven days after a task finishes. A later resume says that they can no longer be downloaded; files that already arrived stay usable.

**When a submission got no answer**, nobody knows whether the server created the task, so it is never submitted again. A unique ID is written down before every paid request and sent with it. A resume looks for that ID in Tripo's usage history and continues the task it finds. The history lists **only tasks that succeeded**, so a running or failed one is not found: resume again after about 30 minutes, or check the vendor dashboard. Repeating `generate` before that can cause duplicate charges.

**When Tripo refuses a request** (balance, invalid input, rate limit and so on), no task exists and nothing is charged. The error gives the reason. Continue processing with `resume-process` after fixing the cause; for a generation, start a new request. Resume does not revive a remote task that failed or was canceled, and another generation is a separate spending decision. See official [task query](https://developers.tripo3d.ai/en/docs/task-query) and [usage history](https://developers.tripo3d.ai/en/docs/account-usage-history).

## Rigging, animation and segmentation

Say “rig it with Tripo”, “split this model into parts with Tripo” or “add a walk with Tripo”. Where the model came from does not matter: a locally generated model can be rigged or split by Tripo, and the other way round. General `process` defaults to local, so the agent then sets `provider: "tripo"` explicitly. Save `.work/tripo-rig.json`:

```json
{
  "asset_id": "my-character",
  "revision": "EXACT_STATIC_REVISION",
  "operation": "rig",
  "provider": "tripo"
}
```

```sh
uv run --no-sync python -m asset_auto.cli process-plan .work/tripo-rig.json
uv run --no-sync python -m asset_auto.cli process .work/tripo-rig.json --async
```

Legacy `tripo-process-plan`/`tripo-process` remain explicit Tripo aliases and do not convert local requests to paid work. Processing uses top-level optional `max_credits`, default 100. Respect smaller user limits without repeated approval for the selected stage.

| Operation | Supported behavior | Estimate |
| --- | --- | --- |
| `rig` | Free suitability check, then the rig. `rig_type` defaults to `biped`, `rig_model` to `v3.0-20260909` | 25 credits |
| `animate` | One preset clip on a parent rigged by Tripo; see the [available motions](#rig-types-and-motions) | 10 credits |
| `segment` | `v2.0-20260430` beta. `segmentation_granularity` simple/balanced/detailed, parts named in words with `segmentation_prompt`, or a split by color with `segmentation_mode: "color"` | 40 credits |
| `smartsegment` | Uploads the GLB; `smartsegment_granularity` coarse/medium/fine, optional `smartsegment_hint` text. Records the vendor part list as `smartsegment_prompt` | 55 credits |
| `texture` | `/models/texture`. An unprocessed Tripo generation revision is textured from its own generation task (parts kept); otherwise the GLB is uploaded. Needs one of `texture_reference`, the parent's reference image or `texture_text`. `texture_model` defaults to `v3.5-20260815`; `texture_quality` standard/detailed (default), `texture_pbr`, `texture_delight` | 10 / detailed 20 credits |

### Rig types and motions

| `rig_type` | `animation` on a v3.0 rig |
| --- | --- |
| `biped` (default) | `idle` `walk` `run` `dive` `climb` `jump` `slash` `shoot` `hurt` `fall` `turn` |
| `quadruped`, `hexapod`, `octopod` | `walk` |
| `serpentine`, `aquatic` | `march` |
| `avian`, `others` | None; rigging only |

- **`rig_model`:** the earlier `v1.0-20240301` handles bipeds only but has more than 90 biped motions. For one that is not in the list above, rig with that version and use a name from the [official list](https://developers.tripo3d.ai/en/docs/animations-retarget), writing only the part after `preset:biped:`.
- **`rig_spec`:** the bone naming of a biped rig: `tripo` (default), `mixamo`, `actorcore`, `unity`, `unreal` or `vrm`. Match the target engine or the clips you have.
- **Input limit:** 100,000 triangles and 150 MB. A larger model is refused before upload; import that GLB again with a `triangle_budget` (`provider: "import"`) or reduce it in Blender first.
- **The result is an ordinary rig.** `blender-edit` and `merge-animations` work on it, and so do local [`motion`](MOTION.en.md) and presets when it is humanoid. Tripo `animate`, on the other hand, works only on a rig made by Tripo.

### Choosing how to split

- **Parts named in words:** write `segmentation_prompt`, such as `"head, torso, backpack"`.
- **With a reference image:** give `segmentation_reference`. Tripo then ignores `segmentation_granularity`, `split_by_connectivity` and any text, so the image and a prompt cannot be combined.
- **By color:** use `"segmentation_mode": "color"` together with a prompt.

`segment` also accepts `split_by_connectivity` (default true) and a reference image `segmentation_reference` (local PNG/JPEG path, uploaded as `ref_image`). New optional fields at their defaults are left out of the request fingerprint, so previously recorded paid tasks still resume; a copy of each reference image is kept in the revision and bound by hash. Moving or editing the original does not affect a resume; a changed copy is refused.

For parts that can be named, supply `segmentation_reference`. Without an image, set `split_by_connectivity` to `false`. In October–November 2026 `detailed` with connectivity splitting left on broke three characters into 168–256 shards; one of them split again with a reference image gave 8–9 parts. `smartsegment` (17 parts) had the most accurate boundaries on that character. The sample is small, so inspect every resulting part.

**Part-level generation**: `"tripo": {"generate_parts": true}` asks Tripo to generate editable parts. The vendor requires `texture` and `pbr` off and no `quad`/`smart_low_poly`, so the result is an **untextured part mesh** (estimate with v3.5: 60 credits = untextured 30 + parts 30; with v3.1: 20 + 20 = 40). A following `texture` operation textures the same generation task with the original reference image. When the option is off it is not written to the spec (manifest format unchanged). For new layered items such as clothes or armour, prefer this over splitting a finished model, following [characters that change clothes](CHARACTERS.en.md#characters-that-change-clothes).

**Texture:** `S-v1.0-20261209` works only with `texture_quality: "standard"`. `texture_delight` (default true) removes light and shadow that are baked into the reference image. When a generation is older than seven days and Tripo has deleted its files, the local GLB is uploaded instead, and its parts may not be kept.

Tripo part completion (`/mesh/complete`) is not connected. Newly filled faces came back black or wrongly painted, and neither trial result survived into a finished asset. Use the methods in [the same guide](CHARACTERS.en.md#characters-that-change-clothes) for hidden surfaces.

Rigging/segmentation use an exact completed static parent. Segmentation uploads the current GLB. Rigging uploads a geometry/material-preserving copy rotated from its observed input front to provider +X. `rig_forward_axis` specifies the actual GLB front (`+x`, `-x`, `+z`, `-z`; default `+z`). Record both hashes and restore orientation with a common mesh/skin parent transform. This reflects the observed zombie rig check changing from rejection to acceptance after a +90° Y rotation alone.

Animation inherits its parent's `rig_task_id` and orientation. Unlike local motion, it needs that remote rig record. One rig plus animation is estimated at 35 credits; rig, animation and segmentation once each total 75. Remaining guard capacity is not authorization for more variants/retries.

The paid adapter returns one requested clip. Merge compatible output locally with existing clips for final delivery. Local authoring/presets need no remote rig task. Tripo segmentation does not accept GeoSAM2 context/points. Inspect individual output parts before renaming; see [common processing](CHARACTERS.en.md). Official references: [rig check](https://developers.tripo3d.ai/en/docs/animations-rig-check), [rigging](https://developers.tripo3d.ai/en/docs/animations-rig), [animation](https://developers.tripo3d.ai/en/docs/animations-retarget), [segmentation](https://developers.tripo3d.ai/en/docs/mesh-segment), [smart segmentation](https://developers.tripo3d.ai/en/docs/mesh-smartsegment), [texture](https://developers.tripo3d.ai/en/docs/models-texture). Prices were checked on 2026-12-27 in the [official price list](https://developers.tripo3d.ai/en/pricing).

Resume an incomplete child with `resume-process ASSET_ID REVISION --async` or `resume-tripo-process`. If only a free check finished, the originally requested paid stage may be submitted for the first time; known paid tasks are not duplicated. A stage with an unknown submission outcome is looked up by its recorded ID [as above](#interruption-and-recovery). MCP tools are `tripo_process_plan`, `process_tripo_asset` and `resume_tripo_processing`.

## Recorded validation

**What changed on 2026-12-27 has not run against the live service.** H3.5 generation, v3.0 rigs and their motions, segmentation by prompt or color, the v3.5 and S-v1.0 texture models and finding a task through the usage history were checked only against the official documentation and a mock API. Every live result below comes from the earlier versions (v3.1 generation, v1.0 rig).

Not connected: P2 generation models, retopology, Smart UV and part completion.

Mock API tests and maintenance smoke checks using Blender 4.5.13/Godot 4.7.2 passed. They check shared processing, not live API success, and do not make Godot mandatory per asset.

One live single-image zombie generation completed upload → remote task → download → Blender, using 30 credits. Separate live processing results were:

- Segmentation: 40 credits, 13 regions and 18,984 triangles, inspected from five overview views plus thirteen part views and renamed in a new revision. Fused arm/clothing and boot/leg areas and open cuts remained; these were not thirteen finished watertight parts.
- Rigging: 25 credits, 41 bones, one skin and no unweighted vertices. Front orientation, materials, one-meter height and static appearance passed the recorded review.
- Walking: 10 credits, a 1.875-second output clip. Feet in the remote source penetrated the floor by about 0.32–0.35 m; ground-walking quality failed despite API completion.

Processing totaled 75 credits; free checks cost zero. Actual reviews are in local `review.json`, separate from initial pending inspection snapshots. Live `idle`/`run`, actual multiview generation and quality/speed comparisons against TRELLIS remain untested. Report mocks, remote completion and visual quality separately; requested live test modes are exercised once each within scope.

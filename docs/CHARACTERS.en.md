# Rigging, animation and segmentation

[한국어](CHARACTERS.md) | **English**

Editing is chosen separately from generation and defaults to **local processing**. The agent picks static geometry, object motion, an existing rig, a SkinTokens draft or Blender scripts from the request and the model. This guide covers `process` rigging, presets and part segmentation. Human motion is in [Making human motion](MOTION.en.md); rig and weight edits and clip merging are in [Blender authoring](BLENDER.en.md).

Rigging, preset motion and segmentation can **also be done with Tripo**. It is paid and used only when the user says so, as in “rig it with Tripo” or “split it into parts with Tripo”, for a model from any source. The request then carries `provider: "tripo"`. A failed job or an available key never switches providers. Rigs for quadrupeds and other bodies, the available motions and the costs are in [Tripo processing](TRIPO.en.md#rigging-animation-and-segmentation).

## Inference runs in comfy-bridge

Like [model generation](../.agents/skills/3d-assets/references/generation.md), inference for rigging, segmentation and human motion is sent by `comfy-bridge` to the operator's Comfy3D server. This repository installs none of those models. The one exception is the [hair tool](../.agents/skills/3d-assets/references/hair.md). Blender work is not inference and runs directly in this runtime.

The roles are split as follows.

- **comfy-bridge:** automatic jobs that turn an input into a result without a decision by a person or an LLM
- **This skill and the LLM:** deciding what to make, looking at results, choosing part points and bone names, correcting, and judging acceptance

| Operation | What it does | Input |
| --- | --- | --- |
| `rig` | SkinTokens predicts a skeleton and skin weights | Completed static GLB |
| `animate` | Procedural biped IK/rotation on actual Blender bones (no inference) | Completed rig and observed bone names |
| `segment` with points | GeoSAM2 separates the named parts as mesh faces | Prepared views of a static GLB and agent-selected points per part |
| `segment` | Automatic split by shape alone | Static GLB |

Provide an exact completed `asset_id` and parent `revision`. Results go to a new revision that preserves the parent, source and hashes. The job ID is recorded before submission, so an interrupted job is picked up again and not resent. Do not record manual bones or a shape split as semantic inference by a learned model.

## Rigging

Save a static parent in `.work/rig.json`. Omitted provider defaults to local:

```json
{
  "asset_id": "my-character",
  "revision": "EXACT_STATIC_REVISION",
  "operation": "rig"
}
```

```sh
uv run --no-sync python -m asset_auto.cli process-plan .work/rig.json
uv run --no-sync python -m asset_auto.cli process .work/rig.json --async
uv run --no-sync python -m asset_auto.cli job JOB_ID
```

SkinTokens accepts a model made of one mesh. For a model of several objects the runtime sends a joined copy and puts the returned skeleton and weights back on the original objects. Their names, separation and materials stay, and the result records `rigged_as_one_mesh`. Hidden objects are left out, and an object with modifiers takes its applied shape. Inspect skins, unweighted vertices, hierarchy and five actual overview renders for preserved silhouette/materials. Success is not automatic rig approval. Numeric `bone_...` names do not establish anatomy. Refine the draft with `blender-edit` when needed.

## Animation

Local presets accept imported or Tripo rigs without a remote task ID. They require one armature, valid weights for all mesh vertices and positive uniform armature scale. Rig only when deformation needs it; use [object keyframes](BLENDER.en.md#scripted-editing) for rigid motion.

```json
{
  "asset_id": "my-character",
  "revision": "EXACT_RIGGED_REVISION",
  "operation": "animate",
  "animation": "walk",
  "animate_in_place": true
}
```

Save `.work/walk.json`, then use `process-plan` and `process --async`. `animation` is `idle`, `walk` or `run` (default `walk`); `animate_in_place` defaults to `true`. A new revision adds/replaces only the requested preset while retaining other clips. Sequential `idle` → `walk` → `run` accumulates all three; use [merging](BLENDER.en.md#several-motions-in-one-glb) for separate outputs.

Recognized bone names can map automatically. Otherwise the agent reads actual `head_world`, `tail_world` and hierarchy to supply `bone_map`, without asking the user to annotate or inferring anatomy from numbers. Example format:

```json
{
  "asset_id": "my-character",
  "revision": "EXACT_RIGGED_REVISION",
  "operation": "animate",
  "animation": "walk",
  "bone_map": {
    "left_thigh": "observed_left_thigh",
    "left_shin": "observed_left_shin",
    "left_foot": "observed_left_foot",
    "right_thigh": "observed_right_thigh",
    "right_shin": "observed_right_shin",
    "right_foot": "observed_right_foot"
  }
}
```

`walk`/`run` require both thigh→shin→foot chains; `idle` requires chest. Other roles include root, pelvis, chest, head and both upper arms/forearms. Match `rig_forward_axis` to the inspected model. Supported aliases live in the [motion worker](../src/asset_auto/blender_motion_worker.py).

Probe required chains/deformation before complex motion on new, changed or unverified rigs. Use [staged diagnosis](QUALITY.en.md#staged-rig-and-motion-diagnosis) for source motion, mapping, weights, equipment and export; reuse only relevant unchanged evidence.

Inspect overview views, animation PNGs and dense floor checks in `local-motion.json`. `ground_checks` refers to the reimported final GLB; `generated_ground_checks` refers to the intermediate. Each artifact records file/stage/SHA256, also retained in inspection/manifest. Review IK limits, correction magnitude and actual surface deformation together. Foot-sliding prevention, heel-to-toe gait and continuous self-collision checks are not implemented; floor correction does not establish natural walking.

Automatic previews cover at most eight clips × three frames. Imported clips remain preserved, but `sampled_clips < total_clips` means missing visual coverage. Samples do not prove the full timeline.

## Segmentation and part names

There are two ways.

| Way | When | Result |
| --- | --- | --- |
| **Named parts** | Splitting by meaning, such as head, arm or bag | Parts with the agent's names, plus `unclassified` |
| **Automatic split by shape** | A rough split of clearly shaped lumps, such as gears or plates | Parts numbered by size. The agent looks and decides what they mean. |

A shape split of a model that already has several objects regroups them and loses their separation and names. When the original objects are already meaningful, keep them or only rename them.

For a shape split, leave out `segmentation_*`.

```json
{"asset_id": "my-gear", "revision": "EXACT_STATIC_REVISION", "operation": "segment"}
```

For named parts, the agent observes prepared views, names parts and selects points; GeoSAM2 propagates masks. **The end user is not required to draw masks/points.** Start from a completed static parent:

```sh
uv run --no-sync python -m asset_auto.cli prepare-segment ASSET_ID REVISION --async
uv run --no-sync python -m asset_auto.cli job JOB_ID
```

The returned `context` is a hash-bound `.work/segment-contexts/.../context.json` with the source GLB, twelve views and the ID of the job that rendered them. Inspect 1024×1024 `color_0000.png` through `color_0011.png`, choose a useful `segmentation_view` (0–11), and specify actual original-resolution pixels. Replace these example coordinates:

```json
{
  "asset_id": "my-character",
  "revision": "EXACT_STATIC_REVISION",
  "operation": "segment",
  "segmentation_context": "/absolute/runtime/.work/segment-contexts/CONTEXT_ID/context.json",
  "segmentation_view": 0,
  "segmentation_parts": [
    {"name": "head", "positive_points": [[512, 240]], "negative_points": [[512, 600]]},
    {"name": "torso", "positive_points": [[512, 540]], "negative_points": [[512, 240]]}
  ]
}
```

Save `.work/segment.json`, then use `process-plan` and `process --async`. Positive points include a region; negative points exclude it. Spread several points over each part: too few leave large areas unclassified, and a point on the background fails the job with `point is on the context background`. To change points, send a **new** `process` request; `resume-process` keeps the saved points. Convert displayed coordinates back to the original image scale if needed. Running `prepare-segment` again for the same revision reuses the views already received. Changed source/context files require new preparation.

Names are proposed semantics, not proof of correct segmentation. Retain uncertain faces in `unclassified`. This path preserves triangles, UVs, materials, normals and positions, reporting budget excess without automatic reduction. Inspect all overview and individual `part-previews.json` images for boundaries, overlap, missing regions and texture changes. Connectivity splits alone do not establish semantic parts.

Rename inspected static parts using `edit`:

```json
{
  "asset_id": "my-character",
  "revision": "EXACT_SEGMENTED_REVISION",
  "description": "Name the left-arm part confirmed in individual renders",
  "changes": [{"part": "actual_mesh_name", "rename": "left_arm"}]
}
```

Part previews are limited to 32. `truncated: true` leaves remaining parts unreviewed. Segmentation does not create a rig or joint-ready topology. Report open cuts, fused regions and material defects as observed.

## Characters that change clothes

When clothes or hair will be swapped, **generate the body, clothes and hair separately from the start**. A dressed model has no body under its clothes, and cutting the clothes out of it leaves skin along the edges that overlaps the real body. An NPC or monster with a fixed look is simpler to generate in one piece and less likely to show clipping.

1. **Body:** generate from a reference with a bald head, plain close-fitting underwear or a bodysuit, and the pose intended for rigging. If the character is already designed, edit that image this way while keeping its face, proportions and pose.
2. **Clothes image:** dress the body image, then remove the body so only the clothes remain (an invisible mannequin). It should show no skin, with hollow neck, sleeve and hem openings.
3. **Clothes and hair:** default local generation makes one garment per request. When the user selected Tripo, use [`generate_parts`](TRIPO.en.md#rigging-animation-and-segmentation) to receive the garments as parts, then apply `texture`. With v3.5 these two steps cost 60 + 20 = 80 credits, more than one standard generation, so do this only when the user asked for garments as parts or set a budget that covers it; otherwise state the cost first. Make hair a separate model too.
4. **Fit:** image editing can move or enlarge the clothes, so align to 3D references (floor, arm axis, shoulders) instead of pixels. Move the outer surface and its lining together; pushing them separately makes them overlap or flicker.
5. **Check:** transfer the body's weights to the clothes and look for clipping from several angles in the motions that will be used. Keep fully covered body faces separable so they can be hidden.

### When a hidden surface has to be filled

Fill surfaces only when parts must be taken from an already combined model and cannot be generated again. Look at each hole and sort it first.

- Leave **openings that belong to the design** (neck, sleeves, hems, boot tops) open.
- Close only the **holes left by the separation**, or continue the surrounding surface, with a [Blender edit](BLENDER.en.md).
- For **large surfaces whose shape must be guessed**, such as the body under clothes, generate that part again with the steps above instead of filling it.

Automatic completion that rebuilds a whole part as a closed solid is not part of the normal workflow. In the 2026-12-23 HoloPart trial it also capped sleeves, necks and boot tops, and results varied by seed.

## Character preservation and edit boundaries

Import external rigs explicitly:

```json
{
  "asset_id": "imported-character",
  "provider": "import",
  "asset_kind": "character",
  "source": "/absolute/path/character.glb"
}
```

Use `asset_kind: "animated"` for unrigged object/morph motion. `character` requires a rig; `animated` requires actual clips. Default static import rejects rigs/animation.

The character path preserves bones, weights and clips without static flattening or automatic reduction. An explicit target height uses a common Empty parent for scale/floor alignment. Local processing keeps existing size/position; Tripo orientation restoration also uses a shared parent. Multiple Armature modifiers on one mesh are rejected.

Use `blender-edit` for rigged/animated parents and broader character geometry/material/weight/motion edits. Preserve existing clips by default and declare intended replacements. When appropriate, major shape repair can happen on a static parent before rigging.

## Records and recovery

```sh
uv run --no-sync python -m asset_auto.cli resume-process ASSET_ID REVISION --async
uv run --no-sync python -m asset_auto.cli job JOB_ID
```

Resume the saved incomplete child using its exact provider/request/source/context. Keep local processing provenance separate from generation and retain verified intermediate outputs. Local inference is continued by its recorded bridge job ID and never submitted again. Explicit Tripo uses stage checkpoints and resumes known remote tasks; an unknown submission outcome requires reconciliation, not automatic POST retry. Completed revisions are not overwritten.

## Review and recorded validation

Choose purpose-specific criteria from [QUALITY](QUALITY.en.md). Optional assessment adds conditional loop/activity/root checks and critical renders, not automatic contact, naturalness or integration approval. Deliver Blend, GLB and findings; record only inspected images/playback as visual evidence. The shared viewer's static loading does not validate animation.

**2026-12-27, comfy-bridge 1.13.0:** four paths were run with a goblin model. Rigging finished for a one-mesh version (52 bones, 32 seconds) and a 36-object version (49 seconds, all 36 objects kept, no unweighted vertices). A shape split of the 36-object version regrouped it into 3 parts and lost the original names. Marking head, sack and body with a few points left 32,151 of 47,938 faces unclassified. This confirms that the paths run; part quality was not reviewed.

The results below predate the bridge, when this repository installed the models itself:

- GeoSAM2 preserved 18,984 triangles with ten agent-observed names plus `unclassified` (2,283 faces, about 12%). Five overviews and eleven part images were reviewed. Overall appearance was preserved, but missed/misclassified regions and open boundaries left semantic part quality a draft/failed visual review. The original model came from an earlier Tripo generation; this processing made no API calls. Static segmentation smoke checks preserved geometry/UV/material/normal/transforms and did not decimate over-budget assets.
- SkinTokens on that zombie produced 46 bones, 15,741 weighted vertices and no unweighted vertices, with source hashes and five-view static appearance checked.
- Local `idle`/`walk`/`run` passed the recorded prototype appearance/deformation review across nine sample images. These are short-stride, mostly flat-foot presets; natural gait, continuous self-collision and absence of sliding were not established.
- Reimported final-GLB floor checks at authored and half frames used 121/61/41 samples, with maximum penetration 0/0.128/0.661 mm within that model's 2 mm tolerance. Maximum rest-position difference was about 2.58×10⁻⁷ m; normalized weight L1 difference about 3.73×10⁻⁸. Material/image bytes were preserved. No paid calls were used for local rigging or these clips.
- An unrelated MIT Microsoft Rocketbox adult model produced 80 bones, 7,440 triangles and 4,803 weighted vertices, with no unweighted vertices, preserved source hash and five-view static review. Adult motion remains untested.
- Windows tests, Linux process-lifetime checks, Ruff/web builds and static Blender/Godot, character, motion and segmentation smoke checks passed. Readiness, mocks, actual inference and visual quality remain separate claims.

Earlier paid Tripo generation/segmentation/rigging/walking used 30/40/25/10 credits. Its 13 segmented regions retained fused areas/open cuts; the remote walk penetrated the floor and failed gait review. See [Tripo evidence](TRIPO.en.md#recorded-validation).

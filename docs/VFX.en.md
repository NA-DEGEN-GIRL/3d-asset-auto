# VFX authoring and experiments

[한국어](VFX.md) | **English**

Game effect authoring uses the separate [game-vfx skill](../.agents/skills/game-vfx/SKILL.md). Inspect the actual project's renderer, version, target device, camera, interactions and quality goals before choosing authoring and playback methods. Blender is a preferred available local tool for relevant ingredient authoring and baking; procedural fields, curves, shaders and native engine tools are also valid. Connect `3d-assets` when a separate physical model is needed; effects without model requirements need no model generation. [Design and execution](GAME_VFX_DESIGN.en.md) covers setup, commands and licensing for the supplied examples; [independent-session testing](VFX_TESTING.en.md) covers evaluating the skill with real requests.

## Current game-vfx implementation

| Component | Actual role and boundary |
| --- | --- |
| [Blender ingredient helper](../.agents/skills/game-vfx/scripts/prepare_blender.py) | Creates periodic 3D noise and lightning curves/paths, preserving Blend, static path GLB, settings and hashes. It does not generate complete fire/ice animations |
| [Fire playback](../examples/game-vfx/effects.js) | Spatial flame shader sampling Blender noise, plus embers. Neither Mantaflow simulation nor video on a plane |
| Ice playback | Reuses an existing TRELLIS model and Blender rigid-body bake for three staggered falls. Not real-time fracture/collision against arbitrary terrain |
| Lightning playback | Blender paths become spatial trunks/branches of different widths with staggered discharges. Not a physical electrical solver |
| [Web gallery](../examples/game-vfx/preview.js) | Effect, camera, time, scale, speed, background, occlusion, overlap and primary/secondary-layer review. Reference images/videos appear separately for comparison |

Follow the [execution steps](GAME_VFX_DESIGN.en.md#run-the-fire-ice-and-lightning-examples) and [exact data contract](../.agents/skills/game-vfx/references/runtime.md). The full gallery requires `noise.png`, `recipes.json`, `ice.glb`, `fire.png`, `ice.png` and `lightning.png`; per-effect MP4 references are optional. Generated media is not included in Git. An individual fire/lightning request does not require the gallery's ice model or rebuilding every example.

The skill separates [per-effect authoring and review](../.agents/skills/game-vfx/references/workflow.md). Seeds, scale, speed and components are reusable, while substantial palette, motion or style changes require the relevant authoring/playback source to be edited. There is no general VFX CLI/MCP in `asset_auto` or automatic cross-engine conversion. For GLB-only requests, design with supported mesh/material/animation representations; do not claim the web fire shader is embedded in the GLB.

New [web example source](../examples/game-vfx/LICENSE.txt) is MIT; the Blender `bpy` helper is [GPL-3.0-or-later](../.agents/skills/game-vfx/scripts/COPYING.txt). These notices do not relicense the rest of the repository, external models or reference media. Preserve input provenance/terms and distribution dependency notices. Available code or passing automated checks are separate from browser visual/performance approval, which requires reviewing the actual result.

## Retained authoring experiments

Earlier experiments cover **falling, separating and moving 3D fragments and effects for a destination renderer**. The [falling and breaking example](#example-falling-and-breaking-objects) and [small capability check](#3d-fragment-physics-and-glb-check) distinguish authoring possibilities from verified behavior. The existing `examples/vfx-web/` [shockwave](../examples/vfx-web/effect.js) and [flame flipbook](../examples/vfx-web/soul-effect.js) are separate from the new `examples/game-vfx/` gallery. The old flame flipbook remains a 2D study.

A separate local fireball experiment converted Mantaflow flight/impact bakes into density/flame volumes and reviewed multiple angles, occlusion and contact in Three.js. Smooth cores, rounded impacts and fine-flame detail remained below the visual target; production performance, Godot and liquids were not validated. This experiment does not add a maintained Mantaflow exporter or player to the supplied helper or gallery.

## Establish capabilities and required work first

Before implementation, separate the request into **primary spatial forms, motion and state changes, environmental interactions, supporting effects and delivery target**. Identify which parts use callable operations, require custom authoring or lack a needed capability; explain the production path and unverified scope. `doctor` discovers installation state, not feasibility or quality of an entire effect. Use a small capability check when an unverified connection determines whether the result can work.

| Stage | Current support and boundary |
| --- | --- |
| Appearance and timing references | Make and analyze them with the [image and video skills](MOTION_REFERENCES.en.md#skills-that-handle-images-and-video) within authorization, or use existing material. Images/video are design inputs, not automatically extracted 3D geometry, particles or collision data |
| Physical chunk models | Existing meshes, or a new model through `3d-assets`, which decides the generation method. Ice shading and interior cut surfaces need separate finishing |
| Fragments, falling and physics | Trusted Python in `blender-edit` can edit Blender meshes, evaluate rigid bodies and author keyframes. No dedicated fracture request schema; semantic part segmentation is not fracture |
| Playback files | Evaluated fragment transforms → shared clip → GLB is covered by the check below. Blender physics caches, colliders and arbitrary shaders do not travel with that GLB |
| Game terrain and collision events | Collision handling, fragment release and lifecycle require implementation and testing in the destination project. No universal adapter exists |

**Do not substitute footage on a plane for requested falling and breaking 3D objects.** Being inside a Three.js scene or having an orbit camera does not make the content 3D. Implement the primary form's depth, rotation, occlusion and contacts across the requested operating range; use sprites or flipbooks for suitable supporting layers. State any viewing restrictions of the chosen representation.

## Choose the representation first

Inspect the purpose and actual project to establish renderer/version/rendering path, target device/resolution, camera range, origin/direction/scale and interactions. Define anticipation, release, dissipation and gameplay-event relationships, adopted reference expression and required quality, then choose authoring tools and final playback separately. A short impact, persistent aura and moving projectile need different criteria. If the engine is unknown, prioritize producing the requested output format with suitable textures, meshes and timing notes; do not add a web app or choose an engine without a preview request.

| Expression needed | Authoring and delivery |
| --- | --- |
| Moving debris/objects or deforming effect meshes | Blender object/morph/rig animation and GLB; verify playback in the destination |
| Repeated sparks, smoke or explosion particles | Destination particle/sprite system with emission, lifetime, randomization and materials |
| Shockwave, slash trail, magic circle or distortion | Shaders, ribbons/trails or carrier surfaces with material, timing and orientation settings |
| Complex surface changes such as painted flames or smoke | Reviewed textures/flipbooks from generated imagery, simulation or hand-authored images as appropriate |

A VFX request includes authoring its rendering points, quads, rings, ribbons and shaders. Do not force model generation or a rig onto these rendering carriers. **New physical models such as ice chunks, meteors, weapons or buildings follow the `3d-assets` generation policy.** Cutting fragments and interior faces from an existing mesh is editing and does not require regeneration. Backend selection and the conditions for paid generation or external uploads stay with `3d-assets`.

Reuse editable sources, materials, visual intent and contracts for scale, timing, event positions and start/impact/end behavior. Implement and test these through each engine's shaders, particles, scenes and playback API. GLB carries meshes and supported animation; it does not preserve every arbitrary shader, emitter, screen distortion, postprocessing operation or gameplay behavior. Deliver native effects with the necessary code/shaders/textures and settings. Do not require both Godot and Three.js for every effect.

Blender simulation or baking is an option for obtaining needed forms and flow. Authored curves, fields, shaders, textures and engine particles can also meet the goal. Installation or a successful simulation does not approve quality: verify the path into the destination renderer and inspect actual playback.

## Effects defined by texture and flow

Do not substitute recolored default particles or geometric shapes for fire, water, ice or spirits when form, surface and temporal change determine quality. Reuse sufficient existing material or **prepare relevant image and temporal references during initial design**. Define adopted silhouette, texture, flow direction, release speed and aftermath as appropriate. Do not require new image/video generation for every intentionally geometric effect or simple range indicator.

- **Images:** Use `hub-imagegen` to design the expression or create production textures. Distinguish reference artwork from runtime textures; inspect transparency, padding, edges and repeatability before using the latter. Wobbling a single fire image does not reproduce newly forming and splitting flame tongues.
- **Video:** Adopt onset, peak expression, disappearance and intervening flow from generated or existing footage. Generate it with `hub-videogen` under the [video generation](MOTION_REFERENCES.en.md#video-generation) guidance and within authorization; `hub-video-understanding` can [analyze](MOTION_REFERENCES.en.md#video-analysis) the order and times of events, and [checks the finished effect](MOTION_REFERENCES.en.md#check-finished-motion-as-video) the same way. For 3D objects, apply event times, trajectories, rotation and speed changes as authoring references. Consider flipbooks only where a planar representation suits the selected layer, checking camera, scale, background and frame consistency. A generated multi-panel image is not automatically a temporally coherent frame sequence. **Always analyze a supplied reference video as video before building.** Note the time of each event and how it spreads, cools and disappears in a table, and use that table for both production and the final comparison. Extracted stills alone do not replace this.
- **Implementation choice:** Flipbooks can suit flames or smoke under limited viewing conditions. Free-view volume, water refraction/intersections, spatial trails or collisions may need Blender simulation/meshes or destination depth, normal, particle and shader features. Do not assume video automatically reconstructs 3D flow, depth or normals.
- **Compositing:** Select relevant primary shapes, detail particles, trails, grounding and aftermath. Coordinate their onsets/lifetimes and preserve the main effect's readability rather than simply adding layers. Camera shake, light, sound and damage are separate integration elements; add them only when relevant to the request and destination. For effect sounds follow [the skill's sound steps](../.agents/skills/game-vfx/references/workflow.md#sound).

Preserve and verify flipbook frame order, FPS, source timestamps, grid layout, texel borders, alpha/color space and memory cost. Wrapping to the first frame does not establish a seamless loop. Brightness-based compositing of luminous footage on black is **an approximation used by this sample**, not a general solution for water, opaque smoke or black materials. Use a separate alpha/mask or another production method when needed.

For commercial ARPG-level goals, a particular game's tool choices do not guarantee quality. Compare reference and final effect at corresponding shape/timing/intensity events, then iterate under actual combat backgrounds, concurrency and budgets. **Do not report the quality of a generated reference as the quality of the implementation.**

## Example: falling and breaking objects

This is a production path for ice chunks falling and breaking on the ground. Reuse the relevant decisions for meteors, rocks or destructible props without fixing fragment counts, speed, materials or authoring methods.

1. **Turn references into production targets.** Adopt silhouette, thickness, surface and interior appearance from images; take descent order, acceleration, impact, fragment spread and persistence from video. Record event times and targets to compare with implementation. Exclude disappearing objects, impossible contacts and inconsistent fragments in generated footage. Reuse sufficient material rather than generating a new reference for every fragment.
2. **Prepare fragments from the source mesh.** Preserve the generated or supplied chunk and choose suitable Blender operations such as cutting and capping. Check outer and inner materials, closed pieces, overlaps, origins and collision shapes. Verify installation, compatibility and invocation before depending on an extension for complex fracture. The check below uses built-in mesh operations and does not assume Cell Fracture is installed.
3. **Choose playback and the break event.** A repeatable effect on a known surface can use precomputed animation. Arbitrary terrain or moving targets need game code to detect contact and switch to fragments. A clip that breaks at an authored time is not a runtime collision response. Rigid chunks and fragments use object transforms; they do not need a humanoid rig or learned human motion.
4. **Connect descent to fragment motion.** Release assembled fragments at impact, or replace an intact model with fragments matching its position and pose. Check spatial pops, double rendering and a lingering original. Author trajectories or calculate rigid-body motion, then adjust to the expression targets. For a playback GLB, bake evaluated positions and rotations so all pieces move in one clip on a shared clock. Do not assume `hide_render`, physics caches or material-node keyframes export intact; choose supported transforms or tested engine events. Preserve both simulation source and baked source.
5. **Combine destination materials and supporting effects.** Check ice transmission, refraction and roughness in the destination. GLB materials alone do not guarantee the Blender render's appearance. Frost, powder and glow can use particles/flipbooks at impact, while the primary chunks and fragments retain their 3D motion. With no engine selected, deliver meshes, baked clips, references and event notes; leave engine integration explicitly untested.
6. **Compare and repair at matching events.** Match descent, first contact, separation, spread and settling between references and final playback. Inspect the same moments from the usage camera and revealing side, rear or overhead views. Check fragments against the original chunk, depth and occlusion, ground penetration, suspended pieces, impact character, persistence and termination. Exercise restart, cancellation and concurrency under the requested conditions. A technically successful export remains incomplete if adopted shapes, speed or break expression are missing.

### 3D fragment physics and GLB check

The maintenance fixture [smoke_vfx_rigidbody.py](../scripts/smoke_vfx_rigidbody.py) uses the installed Blender and existing GLB export path. It needs no model inference, paid calls or web app and is not mandatory for every asset request.

```sh
uv run --no-sync python scripts/smoke_vfx_rigidbody.py
```

It cuts a small procedural fixture into closed pieces and evaluates rigid-body motion after an authored descent and release. Evaluated transforms are baked into a shared Blender Action, exported as one GLB clip, reimported and compared with the original calculation at multiple times. It also checks volume conservation, closed pieces, post-release movement and bounded ground penetration. Outputs are `report.json`, `simulation.blend`, `baked.blend` and `asset.glb` under `.work/smoke-vfx-rigidbody-*/`.

The check establishes **mesh cuts → rigid-body evaluation → one baked clip → preserved GLB transforms**. It does not test impact/stress-driven automatic fracture, generated ice quality, shading or naturalness, the full CLI revision workflow, or engine collision, damage and lifecycle behavior. Do not present the fixture as a generated asset or a completed spell effect.

## Design, author and review

1. **Define observable targets.** Choose relevant criteria such as readable onset, intended maximum extent/direction, impact/release timing and a clean ending. Track multiple effects individually. For difficult or creative effects, inspect [image and temporal references](MOTION_REFERENCES.en.md) during initial design. Generated video is an expression reference, not an alpha-ready texture or actual particle data.
2. **Author layers and timing.** Record anticipation, key events and aftermath in seconds. Separate gameplay and visual events; a visual effect does not establish collision or damage behavior. Define looping/one-shot use, local/world space, attachment/travel, cancellation and restart. Retain adopted scale, silhouette and speed changes instead of shrinking expression to conceal defects.
3. **Play in the actual destination.** Review matching important states and transitions at the intended scale/camera and revealing alternative angles, on light and dark backgrounds. Inspect rectangular alpha borders, sorting, intersections, depth occlusion, flipbook seams, unintended flicker and abrupt disappearance. A thin ground effect becoming narrow from the side is a representation property; do not require identical silhouettes from every angle.
4. **Check lifecycle and cost.** Exercise repeated activation, cancellation, reverse seeking when supported, concurrent instances, cleanup and bounds. Measure relevant particle counts, overlapping transparent area and draw calls/frame costs on the target device/resolution. A small example's draw count does not establish mobile or large-battle performance.
5. **Repair and review under matching conditions.** Follow [quality principles](QUALITY.en.md): record defects, times, views, changes and remaining issues. Judge numerical checks, actual visual review and gameplay integration separately. Shader compilation or an HTTP success does not approve an effect. Paid references/generation must remain within existing authorization.

Deliver source and dependency versions, entrypoint, coordinates/scale, playback/termination contract, event timing, randomization policy, target and review coverage. Do not hand off a scene that cannot run or textures of unknown provenance. Generated results and review captures remain local by default.

## Small Three.js web test

Run from the repository root. Skip `npm ci` if web dependencies are already installed. No model downloads, Blender, Godot or paid APIs are required.

```sh
npm --prefix web ci
node examples/vfx-web/build.mjs
uv run --no-sync python -m http.server 8775 --bind 127.0.0.1 --directory .work/vfx-web/site
```

Open the [local preview](http://127.0.0.1:8775/). Keep the server terminal running and press Ctrl+C to stop it. This is separate from the GLB library viewer and serves only the static files in that directory. Choose another available port if needed.

The example is a **2.4-second arcane shockwave**: charge, release, expansion and dissipation. Controls include play/pause, speed, seeking, key-event buttons, oblique/side/top cameras, two backgrounds, per-layer visibility, an occluder and a delayed second instance. Users with `prefers-reduced-motion` start on a still frame. Source lives under `examples/vfx-web/`; the bundle goes to ignored `.work/vfx-web/site/`. The running preview does not contact a CDN or remote generation service.

### Reuse in a project

Import `effect.js` with the project's Three.js bundler. This repository's dependency version is resolved by `web/package-lock.json`.

```js
import { createArcanePulse } from './effect.js';

const pulse = createArcanePulse({ seed: 17, color: '#57eadb' });
scene.add(pulse.group);
pulse.group.position.set(0, 0, 0);
// Each frame: seconds since activation; hidden at zero and at/after duration.
pulse.update(elapsedSeconds);
// Cancel/return to a pool: hide, then restart time from zero on the next activation.
pulse.update(0);
// Permanently remove: detach and release this instance's owned GPU resources.
pulse.dispose();
```

Coordinates are Three.js **Y-up**, ground XZ, with sizes in world units; the default outer wave radius is about 3.5. Place it using the group's transform. Each instance owns its materials/randomization and updates from absolute elapsed seconds, allowing backwards and forwards seeking. The reference event time is `pulse.impact` (0.46 seconds). This is visual design metadata; `update()` does not emit gameplay callbacks. The game must define event handling during pause, seeking and reactivation.

### Image/video-based soul flame

This is a **2D flipbook study**. It is not evidence of a completed volumetric flame or freely viewed 3D effect.

The local test used built-in ImageGen for one transparent soul-flame image and one Grok `image_to_video` call for a six-second reference. The observed video is 544×544 at 24 FPS with 145 frames. Inspected overview frames retain cyan fire, violet edges and branching shapes. It was converted to 96 frames at 16 FPS, each 256×256, in an 8-column/12-row PNG. These are sample choices, not universal quality thresholds. Originals and generation prompts remain in `.work/vfx-soul/reference/`, outside Git.

With local media matching that contract:

```sh
ffmpeg -hide_banner -loglevel error -n -i .work/vfx-soul/reference/soul-flame.mp4 -vf "fps=16,scale=256:256,tile=8x12" -frames:v 1 .work/vfx-soul/reference/soul-atlas.png
node examples/vfx-web/build.mjs --media-dir .work/vfx-soul/reference
```

The directory must contain `soul-flame.png`, `soul-flame.mp4` and `soul-atlas.png`. The example's `--media-dir` copies only these three files and configures the layout, frame count and FPS above. Other formats require matching settings/code. A fresh checkout has no generated media and opens the geometric sample. **Running that media-free default is not evidence of image/video-based production.**

After reloading, the soul flame is selected with its source image/video below; switch effects to compare the geometric shockwave. Runtime additions are frame blending, start/end fades, black-background removal and a ground halo, not true 3D volume or fluid solving. The camera-facing plane has depth, occlusion and intersection limitations. The uncompressed GPU RGBA8 atlas footprint is about 24 MiB without mipmaps; compressed file size differs from GPU cost.

`createSoulFlame({ texture, columns, rows, frames, fps })` exposes `group`, `duration`, `update(seconds)`, `setLayer(name, visible)` and `dispose()`. Layers are `body` and `halo`. The caller owns the texture and disposes it separately after removing its last instance. Frame selection supports reverse seeking and clamps to the final frame. UI looping retriggers the effect; it is not a continuous flame loop.

### Falling ice using generated meshes

`ice-effect.js` plays a named clip from an actual GLB, with independent instances, reverse seeking, retained final fragments and supporting frost particles. Reference footage is comparison material; the primary effect is 3D geometry. The local study used ImageGen shape design → TRELLIS.2 → source-surface repair and fragment cuts → Blender rigid-body evaluation and baking, with a separately generated ice texture on interior faces. Three.js interior material adjustments are separate from the GLB material.

Generated results are not in Git. Supply a local directory containing `ice.glb`, `ice.png`, `ice.mp4` and `ice-events.json`. The event file contains `clip`, positive `duration`, an `impact` within the clip, four `moments` for timeline buttons and `fragments` for display. Set `start_offset` to the GLB start time when needed. This study's Blender 24 FPS clip starts at `1/24` seconds; all event/button times are relative to that start.

```sh
node examples/vfx-web/build.mjs --ice-dir .work/vfx-ice/delivery
```

Add `--media-dir .work/vfx-soul/reference` to the same command to retain existing flame media. Serve the same `.work/vfx-web/site/` directory as above. Compare assembly, separation, spread and settling at matching times from multiple angles; disable particles to inspect the meshes alone. Impact time is authored playback, not runtime fracture responding to arbitrary terrain. This does not establish commercial-game quality or performance with many simultaneous effects.

### Small automated checks and limits

Ice playback checks also cover reverse seeking after clip end, retained settled pieces, instance independence and shared GLB resource ownership.

```sh
node examples/vfx-web/build.mjs --test
node .work/vfx-web/effect.test.cjs
```

Checks cover reproducible reverse seeking, independent instance seeds/materials/layer settings, finite particle coordinates, start/end/restart, resource disposal events after repeated creation, and flipbook blending/texture ownership. **They do not measure GPU memory or approve actual rendering/performance.** Inspect key moments, transitions, backgrounds, occlusion and overlap in the browser separately. Fluid simulation, soft-particle intersection handling, collision/damage logic and cross-engine conversion are outside this example. Media generation uses available external tools; the example build itself does not call a generation service.

## Official references

- [Three.js ShaderMaterial](https://threejs.org/docs/pages/ShaderMaterial.html): Custom shaders and material settings.
- [Three.js resource cleanup](https://github.com/mrdoob/three.js/blob/r183/manual/en/cleanup.html): Removing objects and releasing GPU resources.
- [Godot 3D particles](https://docs.godotengine.org/en/stable/tutorials/3d/particles/index.html): A separate native representation for Godot projects.

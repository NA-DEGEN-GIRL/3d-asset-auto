# Authoring and review

## Project and representation

Inspect the existing engine/renderer, relevant version/backend, release platform, camera range, interaction and output contract before choosing implementation. A web project may use different rendering backends; Godot desktop and web exports may expose different features. Check the actual configuration and needed features rather than inferring capability from an engine name. Reuse working project materials/particles when they fit; do not install a second engine or a new effect library merely to follow an example.

Use the game's own effect guide or trace one comparable shipped effect if available. Local decisions include palette and contrast, typical screen size, what remains visible under overlap, how gameplay reports outcomes, and how to replay the case. Reuse these conventions across a batch; don't require a new project document for each effect.

Keep two concerns distinct: producing ingredients (meshes, textures, fields, baked motion) and assembling their target playback (materials, emitters, trails, lighting and events). Choose them together early enough to avoid an unplayable bake. If the target is unknown, an explicit portable-format request can still be completed; clarify only missing constraints that materially change the result. Shared ingredients and effect intent are not an automatic shader/scene conversion contract.

## Expression before implementation

For a new effect or substantial redesign, briefly define what the player should perceive, the main moving form that conveys it, and the behavior over time that makes it recognizable. Use supplied references or infer a suitable direction from the request and project. Describe observable form and action, not only adjectives such as "powerful." For related variants, identify their deliberately shared identity and intended perceptual differences.

Play the defining form and motion in the target camera as soon as they can be meaningfully judged, before investing heavily in secondary detail. Include the layers needed for that expression; the main form need not be a solid mesh. For replacement work, save or locate a comparable view of the current result first. Name what to improve and what to keep. Compare at the same beat, including any older version the user prefers; neither a port nor its source is automatically the quality target. A narrow edit retains the existing direction and needs only the relevant check.

Useful example criteria:

| Effect | Expression to test | Likely technical failure |
| --- | --- | --- |
| Fire | An evolving hot core, curling tongues and an energetic rise or burst; cooling material reads differently | A static glowing cone, opaque shell, rectangular volume boundary or detached sparks |
| Ice | Readable mass and descent, coherent contact, a decisive breakup and debris settling | A flat splash replacing the chunk, hovering fragments, premature shattering or loss of scale |
| Lightning | Directed strike, hierarchical branches, brief varied pulses and a clear endpoint | A smooth tube, evenly spaced decorative twigs, disconnected flash or branches visible only from one view |

These are diagnostic examples, not requirements for every style. For forceful effects, check whether the defining beat has enough change in motion or intensity to read at normal game speed; equally strong activity throughout may feel flat. Adjust relationships between phases where appropriate without changing authoritative timing. For quiet or sustained effects, judge the intended continuity, cadence and state readability instead. Color may carry identity, and related tiers need not always become brighter or larger.

## Image and temporal references

Use supplied or existing references when sufficient. Images can establish shape, palette and material; authorized video generation can clarify acceleration, secondary motion and event order. The [shared guidance](../../../../docs/MOTION_REFERENCES.en.md#skills-that-handle-images-and-video) hands image creation and editing to `hub-imagegen`, video to `hub-videogen` and questions about what happens when in footage to `hub-video-understanding`. A reference-generation request is not permission for unlimited variants or paid retries.

Prepare adequate references per effect. A combined mood board may establish a common style, but it cannot demonstrate each effect's temporal behavior. Inspect the actual returned media and reject unintended shape changes, reversed causal order, inconsistent scale or implausible contacts. Generated frames are design candidates, not captured 3D trajectories or proof of realizable physics.

Separate adopted expressions from rejected artifacts. If still images leave timing or spatial relationships unclear, use a short temporal reference or a rough animated study; do not keep adding panels that repeat the same ambiguous pose. Match important events rather than frame numbers when reference and final durations differ. Keep usable media and generation metadata, excluding tokens and raw credential-bearing logs.

### Read a supplied reference video

Do this before building a new effect or a redesign from the user's video. Stills show what the effect looks like, but hide how fast it spreads, cools and breaks up.

1. Hand the original clip to `hub-video-understanding`. It uses the session's own video tool when that fits and the Hub otherwise; either counts. Leave out player controls, repeats and other parts that do not belong to the effect.
2. Ask for the order and time of every event. For each main form ask how it appears, spreads, changes color and brightness, breaks up and disappears. Use short windows for fast parts.
3. Confirm the important times on the original frames. Then write a short table of events, times and what to reproduce. Build from it and use the same table for the final comparison.

If the video may not be uploaded or the analysis fails, use dense frames and the brightness curve [below](#motion-evidence-without-watching-playback), and report that the reference was not analyzed as video. A narrow edit that does not depend on the reference needs none of this.

## Choose the production path

Use the simplest representation that meets the intended camera, interaction and quality requirements:

- **Authored fields and shaders:** flowing fire, magical energy and distortion can use procedural fields sampled in spatial geometry or volumes. A renderer's field or ray-marching shader is not a Blender fluid simulation. Preserve the field recipe and target shader together.
- **Curves, ribbons and meshes:** arcs, trails, blades, rings and branches benefit from reusable trajectory/width/time controls. Test perspective and occlusion; a ribbon may be appropriate while still requiring thickness or additional orientations for the expected camera range.
- **Mesh animation or baked physics:** use existing models plus Blender object animation, cuts or rigid bodies for solid fragments. A precomputed contact with a flat ground is not live collision with arbitrary terrain. Reuse `3d-assets` sources without changing completed revisions.
- **Particles and flipbooks:** appropriate for embers, mist, smoke accents and camera-constrained elements. Test transparency and overlap. A whole reference video on one plane does not satisfy a free-camera spatial spell.
- **Existing effect middleware:** when the project already ships a particle or effect runtime, follow its authoring format, version and integration. This skill supplies no installer, converter or example for one, and a working engine particle system need not be replaced.
- **Offline simulation:** use Blender/Mantaflow when fluid evolution contributes to the target shape or motion. Gas/fire/smoke and liquid paths produce different ingredients and require suitable conversion. Ice solids or lightning do not become fluid tasks simply because this tool is installed. Use the [bake workflow](#simulation-ingredients) when chosen; the supplied gallery is not a general volume-cache exporter/player.

Build these layers where they will play. Geometry and shaders authored in the engine can read live bones, terrain, scene depth and gameplay results directly. Check the backend's depth, transparency sorting and tone mapping before tuning a look, because a shader tuned on one backend can read differently on another. Reuse the project's noise, easing and base-material helpers across a batch, and factor one out when a second effect needs it.

Choose per layer. An illustration can retain a recognizable face or emblem while the mouth, outline and emitted breath move in space. If a mass must roll, split or hide parts of itself, test its changing silhouette and internal occlusion through the shot. Extruding the same image may add thickness without supplying that motion. Drawn animation may suit a fixed or deliberately graphic view. Before spreading a treatment across a batch, try it in motion on subjects with different demands. Keep the existing layer where the replacement loses on the agreed criteria. Honor the user's choice for the subject and behavior it concerned: if they want the original back, restore it without blending in the rejected treatment. Liking an emblem says little about rolling smoke. A promising sample does not approve the rest.

Adapt fitting components and connect dependent visual layers to the relevant [gameplay or authored events](#from-authoring-to-game-playback). For multiple contacts, releases or moving sources, verify that each response follows its own cause; a shared decorative burst can conceal missing behavior. Decompose combined spells into named layers/events for inspection. If adjustments cannot recover the intended expression, change the relevant structure, representation or source rather than repeating small parameter edits.

## Combine model authoring and effect playback

When a solid ingredient fails the intended look, isolate it from glow, mist and other secondary layers where useful. Determine whether the missing quality comes from silhouette/surface geometry, material/lighting, motion/contact or their composition. More particles do not repair a poor main form, and a new generated mesh does not by itself supply convincing transparency, refraction or timing. Change the responsible ingredient; procedural geometry authored for the effect itself remains a valid choice.

Reuse or refine an adequate mesh. If a distinctive new object is needed, hand the requirement to [`3d-assets`](../../3d-assets/SKILL.md) within the requested production scope, even when the object is only one layer of the effect. That skill owns the generation method, its authorization and cost rules, execution and recovery, base finishing and provenance. Forward a backend the user explicitly selected and any stated limits such as a cost cap, local-only work or no uploads; a mention or comparison is not a selection. Otherwise leave the choice there. A VFX request alone does not authorize paid generation or external uploads, and VFX does not switch backends after a failure.

Brief it with what the effect needs, as far as known: the object's role, intended screen size and viewing range, silhouette and surface character with an inspected reference where one exists, and the project's units and scale. Where relevant add the pivot and axes, the surface or point that must visibly meet a contact or emitter, a bare form without baked glow, flames or particles when engine shaders supply them, a closed volume for planned cuts, UV or material separation for shader replacement, and the project's budgets. These are conditional notes, not a required schema; record assumptions instead of questioning the user about unknowns.

Take back the reviewed GLB and source paths, provenance, what was checked and what remains unresolved, plus clip names and event times for any animation. Keep that delivered source intact; do effect-specific cuts, fragments, bakes or animation with Blender in a new revision. Model generation is not finished VFX: review the ingredient at its intended screen size before composing it, then review the complete effect through the existing per-effect loop.

Choose the mesh's playback representation for its actual material and interaction needs. For example, an ice spell may combine a generated/refined main chunk, simpler reusable or instanced fragments and procedural mist; it need not generate every shard. This is a composition workflow, not a supplied automatic mesh-to-spell adapter.

## Simulation ingredients

First prove a bounded authoring → bake → conversion → target-playback path for the relevant behavior. Preserve the editable scene, source cache, settings, frame times, units/bounds and conversion provenance. Match original and converted samples at the same source time before judging the final composition. Inspect domain clipping, quantization/filtering and source-to-playback time mapping when shape or rhythm changes. Neither a completed bake nor a cache file proves that the expected field or mesh was rendered.

Choose the delivery representation for the camera and budget: mesh animation, particle textures/flipbooks, sampled volumes or another supported representation. A view-dependent bake needs an explicit camera contract; it cannot silently replace a requested spatial main effect. The maintained helper in this skill produces procedural ingredients, not Mantaflow caches. Task-specific Blender scripts and conversion/runtime work are needed for a fluid route; a local experiment does not establish a shipped one-command tool or a tested liquid adapter. Consult the [Blender fluid manual](https://docs.blender.org/manual/en/latest/physics/fluid/introduction.html) for the selected Blender version rather than inventing helper flags.

Simulation is a source for artistic shaping. Inspect the primary layer without glow/secondary particles where useful: a smooth hot rod, broad puff or washed-out core can survive a successful solver run. Locate the first loss of expression in source, conversion, material or composition, then change that cause. Spatial taper, color/opacity transfer or moving material detail may help; label them as authored treatments rather than additional solved turbulence. Recheck that they retain the adopted mass, motion and rhythm. Preserve revisions instead of repeatedly rebaking over the source.

For a baked volume played back in a renderer, budget the decoded memory and first load as well as the download. A procedural field, particles or a flipbook is usually cheaper for small, frequent or numerous effects. When the volume expands quickly, blending two stored frames cell by cell makes the moving front flicker: store each frame's extent, map both frames onto the interpolated extent, then blend, and check display steps between stored frames. Stop the ray at scene depth. State which floor or obstacles the bake contained, since it cannot react to others.

## From authoring to game playback

Keep the `.blend` or other editable source alongside the exported geometry, textures, parameters and target code. Record seed, input hashes, coordinate conversion, size, duration, event times and resource ownership. Blender uses Z-up; glTF and these web examples use Y-up. Avoid converting an imported GLB twice.

Plan how the effect starts, stops, restarts and finishes, and seeks when supported. A seeded absolute-time update is useful for reproducible review, but target gameplay may also need live endpoints, attachment transforms or collision callbacks. Keep visual responses distinct from damage logic. State when scene lighting, post-processing or a particular shader is required for the shown result.

When the project supplies authoritative events, identify their source, time units and coordinate frame, with positions/targets where supplied, and bind contact responses to those anchors. The authority may be a collision callback, animation marker, server event or authored timeline. Decorative propagation must not silently postpone an accepted contact or change its target. Missing trajectory data remains unknown; identify inferred paths as cosmetic. Standalone art can use its own declared event timeline.

Bind causally related layers to the same event positions and playback clock. Distinguish an object's center from its visible contact surface, and source-frame time from game time. A moving local volume can drag its old wake with it; use appropriate world/local placement for trails and lingering material. For directed motion, check the visible emitting surface as the source turns, the authored forward axis against the actual path, and the point that first touches the recipient. Correct pivots or orientation instead of disguising a gap with light. Record artistic scaling, retiming, clipping and fades separately from source physics.

For conditional or repeated effects, distinguish a cue for the attempt from evidence of its result. A zone can persist with no targets; a hit belongs to the struck target at contact, a status to whoever actually acquired it, for as long as it lasts. Check a contrasting outcome that would expose a false cue. In a preview, reproduce the trigger when possible; say which events are simulated.

For an existing game project, implement or adapt only its renderer path. A web viewer's material override or particle layer is not embedded in the GLB. Engine-agnostic delivery can preserve ingredients and intent, but should not claim untested portability.

## Sound

Make sound when it is requested. A visual-only request stays silent; the report may offer it.

**Tool.** `hub-soundgen` makes effect sounds, ambience and music. If the user names another tool for the sound, use that one for the sound only. If they leave the sound tool to you, choose it yourself for each sound; the `game-audio` skill's “When the choice is yours” section says by what. That skill also handles ElevenLabs, songs with lyrics, every spoken word, and trimming, layering and loops. If the needed skill is missing, deliver the visual effect with a cue list and say what is missing. Do not synthesize placeholder beeps or noise.

1. **Settle the visual timing first** and list the events with their seconds: each swing, the hit, the burning tail. Retiming later moves the cues; it rarely needs new recordings.
2. **Make one file per game event** so the game can trigger, vary and cut them separately. Give a repeated event, such as a three-swing combo, different takes or clearly different weights. One timed clip for everything suits only a fixed sequence such as a cutscene.
3. **Describe what is seen:** material, weight, size, speed, distance, a clean start and how long it rings out, matched to the visible duration. Exclude voices and music unless they are wanted.
4. **Place each file by its audible start.** Recordings often begin with a short silence, and an impact may build up before its peak. Measure both in the file, then schedule the file early enough that the sound meets the picture. Record the file, event time and offset.
5. **Finish the file for the game.** Keep the original and apply any trim, fade or level change to a copy. Preview-only adjustments are lost on import. Deliver WAV and OGG. Importing into `game-audio` writes both, otherwise convert the WAV to OGG with FFmpeg. A web build plays the OGG. Unity and Unreal take the WAV. Exclude nearly silent takes and replace them only when authorized.
6. **Check the mix:** the main hit stands out without covering the beats after it, overlapping cues do not clip, and tails last as long as the visible fire or debris, then end or fade naturally. Not every visual maximum needs a sound.

**Listen when it changes a decision.** Use `hub-audio-understanding` for a standalone reference, a choice between takes or an unresolved question about a finished cue, such as whether the hit has the intended weight or the tail cuts off. Listen to related files together where possible. Respect sharing limits. Skip a separate listen if existing observations or the planned video check cover the same question. Use the findings to select or adjust cues within scope. They do not authorize extra takes.

For timing against the picture, use the [video check](../../../../docs/MOTION_REFERENCES.en.md#check-finished-motion-as-video) with audio enabled. Apply sharing limits to the combined clip too. Measure precise offsets and levels locally.

Separate scheduled cues, measurements and listening in the report. Attribute tool observations and identify unheard files or passages. If only some takes were heard, keep any recommendation based on measurements separate and leave the listening comparison open. Missing listening access need not block delivery.

## Web preview

When a web preview of a new effect is requested, build a separate page for that effect in its own output folder. Use the project's renderer, or an already installed one when none is specified. Bundle every dependency and data file so it runs without external requests, and serve only that folder on loopback.

Provide play/pause, restart, speed, time seeking and orbit, plus the background switch or reference comparison the request calls for. Make seeking deterministic: the same time must render the same frame, so that review can reach exact moments. Align a reference video to the effect at shared events instead of starting both together. Show loading and failure states, and state how to rebuild and serve the page.

Follow [runtime.md](runtime.md) only when building, changing or reusing the supplied fire/ice/lightning gallery. Its required media and all-three build do not apply to another effect.

## Delivery format constraints

An explicit format is a design input. For example, a three-second blue fire pillar requested **only as GLB** can be authored using animated emissive meshes, morph targets or bones, with embedded textures where useful. It needs no learned mesh generation or pre-existing model. Choose and review that representation against the requested silhouette and motion; it will not automatically reproduce a spatial shader's appearance.

The supplied helper's `recipe-geometry.glb` contains static lightning geometry. It is neither an animated fire effect nor a container for the web shader. A GLB-only fire request therefore needs additional Blender authoring/export, not an invented helper flag, a renamed example file or an unrequested viewer. Inspect the final exported animation; do not assume Blender procedural material nodes, animated shader values or simulation caches transferred.

Keep editable working sources locally, but honor the requested delivered files. If the required look cannot be met in the requested format, describe the concrete missing behavior and the available representation/runtime tradeoff before changing the delivery contract. An unspecified engine alone does not block portable GLB authoring or justify choosing an engine for the user.

## Per-effect quality loop

Reuse the project's playback/capture path, verifying that it reaches the intended effect and state. Add only capabilities needed for review. Where seeking is unavailable, retain available replay inputs or seed and state repeatability limits.

Use the project’s review record or short local notes. Keep only the context needed to repeat or distinguish cases: effect/variant/tier, source/input revision, event or time, camera/resolution and scene/screen settings, capture path and actual rendered state, inspection status and observation. Link corresponding before/after cases for repairs and reuse unchanged context for narrow edits. Confirm the requested state has rendered; selected controls or file counts do not establish coverage. Distinguish captured from inspected; an adapter cannot assign artistic approval.

1. Inspect the final rendered effect at normal game distance and any revealing close-up. Compare reference and result at the adopted events: buildup, peak, contact/release and decay where relevant. Match camera and framing enough for a useful comparison.
2. For spatial work, hold the same defining instant across revealing angles. Watch transitions and pulses at the intended speed. Step across a suspect change, including the first visible frame and either side of a handoff, to catch stale or duplicate layers. If you cannot watch playback, use the [motion evidence](#motion-evidence-without-watching-playback) below, including a video check of the complete effect, and leave real-time feel to the user.
3. Test relevant scene conditions: bright/dark backgrounds, foreground occluders, nearby geometry, ground contact, simultaneous instances and supported scale changes. When optional screen treatments contribute, compare the spatial effect with them disabled and in the final composition; required materials or post-processing remain part of its representation. Check empty/prestart time, cancellation, restart and post-lifetime behavior when part of the contract. Choose coverage from the effect's risks, not a universal number of images.
4. Record the defect, moment, view, failed criterion and likely source. For a meaningful visual repair, identify the improvement sought and any visible strength at risk. Correct the responsible authoring, bake/export or runtime component, then compare under the same relevant conditions, including plausible regressions in untouched effects. Record the observed tradeoff: a repair is incomplete if the defect remains or a defining feature no longer reads as intended. Keep or restore a useful prior version and change the responsible layer or approach when needed.
5. Separate structural correctness, visual expression and target integration. Compare the complete result with the adopted quality target at normal playback and viewing distance, beyond isolated details or defect-free frames. A working component study remains incomplete when its defining shape, timing or material character is missing. Record the remaining visible difference and repair its cause, or report the concrete limit preventing completion.

Treat excessive brightness, geometry and particles as costs, not substitutes for expression. A user-rejected or visibly inadequate example is not an acceptance baseline just because its runtime works. Completion requires both the adopted expression and the applicable technical criteria; bounded test artifacts may remain explicitly incomplete.

### Motion evidence without watching playback

Separate stills hide timing errors: each frame can look right while the effect peaks too early or dies too soon. Combine these checks as the risk requires:

- **Dense steps:** render every display step, such as 1/60 s, across launch, contact and layer handoffs. Look for pops, stale frames and gaps.
- **Event-aligned pairs:** place effect and reference frames side by side at the same offset from the same event, including several offsets after the peak.
- **Curves over the whole timeline:** from a fixed camera, measure how much of the frame is lit, and compare the shape with the reference: rise, peak time, hold and decay. Absolute values are not comparable across different cameras. A sudden spike, an early collapse or a flat hold tells you where to look; it does not say which version is better. One way, for a clip or numbered frames:

  ```text
  ffmpeg -v error -i <clip> -vf "format=gray,lutyuv=y='if(gt(val,150),255,0)',signalstats,metadata=print:key=lavfi.signalstats.YAVG:file=-" -f null -
  ```

  Dividing each `YAVG` by 2.55 gives the lit percentage. Choose a threshold that separates the effect from its scene, and hide interface overlays.
- **Video check of the complete effect:** when the upload is permitted, record the effect and hand it to `hub-video-understanding` with the reference and questions answered with a time, as in [checking finished motion](../../../../docs/MOTION_REFERENCES.en.md#check-finished-motion-as-video). Confirm its answer against frames. It reads sampled frames, so it is a second observer, not proof of impact or feel.

A clip assembled from seeked frames shows authored timing only; stutter needs a real-time recording or frame-time measurement. Intentional differences from the reference are fine when recorded with a reason. Finish by naming the seconds, speed and camera the user should watch to judge what remains unverified.

## Runtime cost and target checks

Identify target constraints early and measure before claiming game readiness. Choose representative resolution/device, viewing distance and concurrent effects from the project; avoid universal particle limits or automatic quality reductions for every web game. Separate compressed download size from decoded CPU memory, GPU resources/upload cost and rendering time. Transparent screen coverage, overlap, ray-marching and repeated instances can dominate even with small geometry or compressed files.

For the actual target, check required depth/blending, scene lighting, loading/first-use behavior and lifecycle/resource ownership. Warm up only where relevant, and confirm that stopping or disposing an instance does not corrupt shared resources. Record what was measured and what remains unknown. After optimization, repeat the same visual comparisons; a faster but flattened or weakened effect is a regression if it loses the agreed expression.

Check only the requested or project-relevant adapter. Moving a reviewed web effect to Godot requires review of that export/backend; the source ingredients and event intent can transfer without implying identical materials or performance. Do not build both engines on every asset request. Engine feature limits change: consult the installed version and official documentation when selecting features rather than embedding timeless claims such as “web supports only CPU particles.”

## Licensing and provenance

Prefer the existing local Blender toolchain, original authored materials and explicitly compatible dependencies. Record the origin and terms of models, textures, fonts, reference media and reusable code; distinguish study-only references from shipped content. Model/provider output terms still apply when a generated asset is reused, and a public URL alone does not grant redistribution rights.

Blender's license does not apply its GPL to ordinary artwork/export data, while its published Python API scripts have separate GPL-compliance requirements. Follow the [official Blender license guidance](https://www.blender.org/about/license/) when distributing the helper or add-ons. Preserve applicable runtime dependency notices. This distinction does not clear third-party material embedded in an output or require licensing an entire existing repository anew.

Keep actual tool runs and output hashes as provenance. Label authored shaders, procedural geometry, simulation bakes and learned model output accurately. Do not infer license clearance, model inference, fluid simulation or visual approval from a file's existence.

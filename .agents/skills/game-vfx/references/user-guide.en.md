# game-vfx user guide

[한국어](user-guide.md) | **English**

Ask `$game-vfx help` for a short guide to capabilities, tool choices and example requests. A help-only request does not start installation, generation, baking, a web preview or paid calls. If you also request production work, the explanation is followed by that work.

## What can it do?

Create or edit game effects such as fire, ice, lightning, shockwaves, trails and auras. It designs shape, motion, color/material and activation, impact and decay timing, then combines shaders, particles, meshes and animation **for the actual project's renderer**. It preserves the required sources and playback code and reviews each effect's important moments and transitions from complementary angles.

This is not a single dedicated AI VFX model that automatically produces complete effects. The supplied fire, ice and lightning examples are reusable starting points, not a guarantee of universal coverage or commercial-game quality. Actual terrain collision, damage and gameplay-event connections require separate implementation and verification in the destination project.

## Which tools and models are used?

| Tool or path | Role and selection |
| --- | --- |
| Destination shaders, particles and mesh systems | The default authoring and playback path. Effects are written in that engine's code, materials and particle systems, following the existing effect system, renderer/version, device, camera and interactions. An unspecified engine is not chosen automatically. |
| Blender | A preferred local tool for needed curves, meshes, noise ingredients, object animation, rigid-body motion and baking. It is not a mandatory step for every effect. |
| Supplied Blender helper + Three.js examples | The helper creates 3D noise and lightning paths. Fire uses a spatial field shader, ice replays an existing fracture clip, and lightning combines paths with discharge timing. The three complete effects are not stored in one GLB. |
| Blender Mantaflow — optional when useful | Can provide gas/fire/smoke or liquid simulation ingredients. Conversion to the target playback representation requires work; the supplied helper has no general fluid-cache exporter/player. Not every fireball needs simulation. |
| Image creation and editing (`hub-imagegen`), authorized video generation (`hub-videogen`: Muse Video or Grok Imagine), video analysis (`hub-video-understanding`) | Supports references for shape, color, material and timing, or reviewed texture ingredients. Images/video do not automatically reconstruct 3D fluids, collisions, trajectories or game effects. Selection depends on available tools and the task's authorization. |
| Effect sounds and ambience (`hub-soundgen`), voices, songs and audio editing (`game-audio`) | Used only when you ask for sound. `hub-soundgen` is the default for effects; name another tool, such as ElevenLabs, to use that instead. Say “you choose the sound tool” and the agent picks one for each sound and tells you why. |
| Reviewing effects audio | When needed, `hub-audio-understanding` helps select takes or check the weight of a hit or its tail. For sync, `hub-video-understanding` checks the video with audio enabled. The agent respects file sharing limits and identifies any unheard passages. |
| `3d-assets` skill + Blender | Used when a physical ingredient such as the main ice chunk or meteor needs a model or better form. Existing meshes are reused or edited first; when a new model is needed, `3d-assets` decides the generation method and finishing. A generation method and limits named in the request (cost cap, no uploads and so on) are forwarded unchanged. See the [3d-assets user guide](../../3d-assets/references/user-guide.en.md) for choices, defaults and cost. Effects without model requirements do not need this path. |

Procedural fields, ribbons, particles and lightning branches are normal VFX authoring techniques, distinct from `3d-assets` policy for generating standalone models. A VFX request alone does not start paid generation or external uploads. Houdini, EmberGen, Effekseer and similar tools are not default dependencies or supplied automated adapters.

## How should I request work?

When known, include **the desired appearance and behavior, destination project, duration/size, camera range and required files**. Unknown details can be omitted. Point to existing files or image/video references when available. A supplied reference video is first analyzed as video, to note when each event happens and how it changes, before anything is built.

| Goal | Example request |
| --- | --- |
| Recall capabilities and tools | `$game-vfx help. Briefly explain the default tools and optional paths.` |
| Check current installation | `$game-vfx check which tools are available in this execution environment using read-only inspection. Do not install or generate anything.` |
| Create for an existing game | `$game-vfx create a one-second blue lightning strike in this Godot project. Its branches and impact timing must read clearly from the game camera.` |
| Specify output format | `$game-vfx deliver a three-second blue fire pillar only as GLB. It will be viewed from several angles.` |
| Focused repair | `$game-vfx launch projectiles from the barrel tip even as it turns. Keep the existing flash and timing.` |
| Reuse an existing model | `$game-vfx use this meteor GLB for a falling impact effect and integrate it into the current project.` |
| Select a production method | `$game-vfx bake a smoke explosion with Mantaflow and convert it for playback in this project.` |
| Improve model and effect together | `$game-vfx improve this ice spell's shape and material. If needed, generate its main ice model with 3d-assets, refine it in Blender and combine it with the existing effect.` |
| Combine explanation and work | `$game-vfx briefly explain your tool choices, then improve the readability of this project's sword trail.` |
| Include sound | `$game-vfx make a three-slash combo with a ground-slam explosion, and add the sound effects.` |
| Request a web preview | `$game-vfx also open a web preview where I can rotate and play the completed effect.` |

## Deliverables and verification

- **Default delivery:** The requested format and required playback resources, editable source, size/coordinate/time/event notes and actual review coverage. The requested files take priority even without a selected engine; a web preview is built only when requested.
- **Expression and repairs:** For new work, establish the intended form and motion early in the game camera. Repairs compare matching conditions and preserve useful strengths; quiet effects and narrow edits do not require a dramatic peak or full redesign. Follow the project’s conventions. The finished effect is also checked as a real-speed video. When only stills have been inspected, readability at game speed remains unverified.
- **Gameplay and requested sound:** Distinguish attempts, hits and applied states. An ice attack can hit a target that resists immobilization; only show restraints if applied. Visuals do not change gameplay outcomes. When sound is requested, `hub-soundgen` makes a separate file for each event, placed on the same anchors after measuring the delay inside the recording. If you name another tool, that tool makes the sound; `game-audio` handles spoken words. Visual quality, event correctness, actual listening and measured performance remain separate claims.
- **GLB boundaries:** It can carry meshes and supported materials/animation, but engine shaders, particle systems and Blender fluid caches are not automatically embedded. GLB-only requests are designed around representations that the format can carry.
- **Installation versus verification:** This guide describes supported paths, not proof that everything is installed on the current machine. An explicit availability request can use the shared runtime's read-only `doctor`, where available, and relevant resource-plan inspection. Detected files, successful execution, visual quality and destination-game performance are reported separately. Credentials and private device identifiers are not disclosed.
- **Leaving a default:** what is only set as a default, such as the order of work or a tool, may be changed by the agent when the result clearly gets better, with the reason in one line. Your words, cost, permissions and the checks before delivery stay.
- **Sources and licensing:** Check the terms for external models, textures, footage, code and service outputs individually and preserve provenance. A free or installed tool does not establish redistribution rights for every output.

Read more: [authoring and review](workflow.md), [supplied example runtime contract](runtime.md), [design and execution](../../../../docs/GAME_VFX_DESIGN.en.md), [VFX authoring and experiments](../../../../docs/VFX.en.md), [separate 3D asset skill](../../3d-assets/SKILL.md).

---
name: game-vfx
description: Create and refine game spell and impact effects for the target project's renderer, using suitable shaders, particles, meshes and optional Blender baking, with matching sound when requested. Use for fire, ice, lightning, trails and related VFX, or explain this skill's tools and usage; request 3d-assets when a physical model ingredient is needed.
---

# Game VFX

## Start with the task

For help (“설명서”, “도움말”, “사용법”) or tool questions, use the [Korean](references/user-guide.md) or [English](references/user-guide.en.md) guide. Answer in the user's language with capabilities, defaults, options and useful examples. Help alone authorizes no checks, installation, generation, baking, viewer or paid work. For explicit availability requests, inspect read-only and distinguish support, detection and verified execution without disclosing private identifiers or credentials. Continue any requested production work.

### Fixed rules and defaults

- **Fixed:** the user's words, how far you may change things, permissions, cost and uploads, resource limits, existing files, which skill owns what, and every check and honest report before delivery. A rule without a mark is fixed.
- **Defaults:** sentences marked *Default*; the mark covers that one sentence. In the references also recipes, the order of steps and recommended numbers, but never limits, licences, permissions or checks. The project's own conventions come before a default.
- **Leave a default** when another way clearly gives this effect a better result. Do not ask; say in one line what gets better and why. Less work, a missing tool or a failed attempt is never such a reason.
- **Try it small first,** next to the default, when the work is long or hard to undo.
- The same checks decide at the end. In doubt, or when it turns out no better, use the default.

### Kinds of work

For production, start with the target project's own effect conventions, renderer/backend, release platform, cameras, and a working example where available. Honor the requested format. For unknown targets keep the ingredients portable; don't choose an engine or add a viewer by default.

- **Narrow edit:** reproduce the defect or identify the requested delta. Preserve the existing direction and unrelated behavior. Repair the responsible layer and compare the same case.
- **New effect, migration or redesign:** decide [what players should see](references/workflow.md#expression-before-implementation), what must stay readable alongside it, and what would expose a weak result. When replacing work, compare with the best existing version at matching moments. For variants, identify the shared signature and the difference players should notice. *Default:* play the defining motion at game scale before polishing accents.
- **Game integration:** trace the actual [events and attachment points](references/workflow.md#from-authoring-to-game-playback). Separate what is attempted, what connects and what persists. Keep gameplay authoritative; check visible origins, facing and contacts in motion. Check a case that would expose a false cue as well as the intended response when outcomes can differ.

## Choose and make the effect

- Reuse suitable project components. Choose [ingredients and playback](references/workflow.md#choose-the-production-path) together, by the required motion, depth, interaction and viewing range. Respect explicit choices for that effect; don't generalize them to unrelated subjects. A flat accent cannot stand in for required spatial motion. Keep or restore the stronger layer if a replacement falls short.
- When the user supplies a reference video, [analyze it as video](references/workflow.md#read-a-supplied-reference-video) with `hub-video-understanding` before building, and work from the event times and changes it shows. Extracted stills alone do not replace this.
- For unfamiliar, complex or creative effects, inspect [image and temporal references](references/workflow.md#image-and-temporal-references) during design. Reuse adequate material. Hand images and textures to `hub-imagegen`, reference video to `hub-videogen` and footage analysis to `hub-video-understanding`, as the [shared guidance](../../../docs/MOTION_REFERENCES.en.md#skills-that-handle-images-and-video) describes. They can inform form and movement; none supplies reliable geometry, physics or timing. Stay within existing authorization for generation, uploads and paid work.
- Procedural fields, particles, shaders, ribbons and meshes are valid. *Default:* use local Blender for ingredients or [offline baking](references/workflow.md#simulation-ingredients) when needed. If a physical model falls short, distinguish form from material, motion or placement before replacing it. Reuse or refine suitable models. For a new physical model, hand the requirement to [3d-assets](../3d-assets/SKILL.md) through the [model handoff](references/workflow.md#combine-model-authoring-and-effect-playback): it owns the generation method, authorization, recovery and base finishing. Forward the user's explicit backend selection and constraints; otherwise leave the choice there. A VFX request alone does not authorize paid generation or external uploads, and a failed run is no reason to switch backends.
- *Default:* author effects in the target engine's own code, materials and particle systems: generated or instanced geometry, shaders, particles and illustration-mapped meshes, driven by the project's live events, transforms and scene depth. Set up a [repeatable playback case](references/workflow.md#per-effect-quality-loop) in that engine before refining; reviewed iteration there decides more than the technique chosen. Use separate effect middleware only where the project already ships it. Add tools only for a demonstrated benefit.
- Before rendering or baking, check the execution host's private [resource policy](../../../docs/RESOURCES.en.md), GPU selection and CPU/thread budgets. Use the guarded Blender launcher. Wait for busy permitted resources; do not switch devices or widen limits without authorization. CUDA masks alone do not constrain graphics adapters. Keep machine details local and report any unsupported enforcement.
- For requested [sound](references/workflow.md#sound), use `hub-soundgen` once the visual timing is settled. *Default:* make one file per game event. Honor a named tool or a request to choose one. Spoken words, songs, a named audio tool and audio editing go to `game-audio`. Use `hub-audio-understanding` when listening to a reference or choosing between cues would change the result. Check sync in the video with audio enabled.
- A requested web preview of your own effect follows the [preview guidance](references/workflow.md#web-preview), not the gallery build. Only for the supplied fire/ice/lightning gallery: resolve this file through symlinks or junctions to find the shared repository and read [runtime.md](references/runtime.md). Detached copies lack its Blender helper and examples/game-vfx runtime. The examples are starting points. Build and launch the example web app only on request, serving the generated site rather than the repository root.

## Review and deliver

Use the project’s capture path or a permitted headless re-import of the exported file for internal checks. This does not require shipping or opening a separate viewer.

Judge [each requested effect](references/workflow.md#per-effect-quality-loop) in its final playback representation. Compare corresponding events at normal game distance and intended speed. For spatial effects, hold the same revealing moment across complementary angles. Check relevant occlusion, backgrounds, contact, repeat and simultaneous use. Diagnose a visible failure, repair its cause, and recheck under matching conditions without trading away the defining motion or material.

Before delivery, check the complete effect in motion, not only in stills. If you cannot watch playback, record it at real speed and [check the video](../../../docs/MOTION_REFERENCES.en.md#check-finished-motion-as-video) with `hub-video-understanding`, next to the reference when there is one. Use the answer to find moments to inspect again, not as approval.

Identify the evidence for each consequential judgment: sampled instants, motion watched at speed, audio actually heard. File counts and matching logs cannot clear a visible defect. If blocked, specify the unresolved effects or untested conditions and how to reproduce the check. Distinguish [measured runtime cost](references/workflow.md#runtime-cost-and-target-checks) from appearance. A working preview does not prove performance or another engine's compatibility.

Preserve completed sources. Use separate local revisions for new artifacts. Retain editable source, inputs, seed, timing, resource provenance, [licenses and attribution](references/workflow.md#licensing-and-provenance). Deliver the [requested format](references/workflow.md#delivery-format-constraints), required resources, coordinates, event timing, playback controls and integration limits. Distinguish authored motion, baked simulation and live collision. Keep models, references, raw logs and credentials local unless publication of the relevant assets was requested; never publish credentials.

When evaluating or improving this skill, use the [independent-session test guide](../../../docs/VFX_TESTING.en.md). Ordinary effect requests need no additional session.

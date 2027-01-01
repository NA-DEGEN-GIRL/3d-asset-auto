# 3d-assets user guide

[한국어](user-guide.md) | **English**

Ask `$3d-assets help` for a short guide without starting production. Ask for `help in detail`, `just the available model choices`, or `how to add motion` to focus the answer.

Generate props, buildings and characters or edit existing models, with rigging, animation and part segmentation when needed. The default delivery is **a reviewed GLB and Blender source**. Multiple motions are delivered as named clips in one GLB.

## Models and tools

**comfy-bridge** runs all local AI inference automatically on your own Comfy3D server; looking, choosing and correcting is the agent's work. Only the hair tool runs separately on this computer. The whole flow is drawn in the [architecture guide](../../../../docs/ARCHITECTURE.en.md).

| Goal | Model or tool | Selection and role |
| --- | --- | --- |
| Generate a new 3D model | **TRELLIS.2** or **Pixal3D** | Local generation on your own machines through comfy-bridge, from one reference image or 2–4 directions including the front. Unless you say otherwise it runs TRELLIS.2 with the bridge's defaults; say “with Pixal3D” to choose the other. |
| Parts made by code | **A Blender script written by the agent** | Chosen without being asked for parts whose form a picture or numbers decide: wings and banners, emblems and pixel art, modular walls and voxels. “By code” also selects this path when you leave the authoring tool open. [What is made by code](#what-is-made-by-code) |
| Model directly instead of generating | **Blender by default, Three.js on request** | “Build it directly” selects Blender. “Model it with Three.js” selects Three.js. Repeats a same-camera comparison with the reference and fixes. At most 6 rounds by default, and it ends earlier once the judge sees no fault left that any viewer would notice; say “use all six rounds” to use them all. State another number, or no limit until your criteria are met. Where possible, a judge other than the AI that built it decides every round. Without a limit that judge is required, and the run stops after 6 rounds in a row without improvement. You can also set a time, such as “3 hours at most.” Best for clear structures and resizable objects such as gates, machines and furniture. |
| Paid Tripo | **Tripo / Tripo3D API** | Used **only when you say “with Tripo.”** Generation, rigging, preset motion, part segmentation and texturing can each be given to it separately, also for a model made locally. It rigs quadrupeds, birds and other bodies too. Requires configured credentials and credits. |
| Draft a rig | **SkinTokens** (comfy-bridge) | Used when a deforming mesh needs bones and skin weights. Existing rigs or Blender authoring are also valid choices. |
| Human motion | **GEM-X** (video) · **Kimodo** (text) · the agent's own work | Say which motion you want and the agent chooses the method. **A method you name is followed**: “with GEM-X”, “with Kimodo”, “follow this video” or “make it by hand.” “Use GEM-X where it helps” means it is considered first, and another method is used where it does not fit. A video of that character performing the motion pins it down best. Automatic results are drafts and get corrected. Needs an already rigged humanoid. |
| Edit geometry, materials, rigs or motion | **Blender** | Default local editor. Supports custom motion, clip edits/merging and task-appropriate `idle`, `walk`, `run` presets. |
| Separate parts | **GeoSAM2** or an automatic split by shape (comfy-bridge) | To split by meaning, such as head or arm, the agent supplies names and points from inspected renders. A split by shape only numbers the parts. |
| Hair strands and wind video | **AnyHair** | Installed **only on request** (Windows or Linux). Turns an existing hair mesh into strands for a video of hair in the wind or an Unreal file. It is not real-time game hair. |
| Prepare shape or motion references | Image creation and editing (`hub-imagegen`), video generation (`hub-videogen`: Muse Video or Grok Imagine), video analysis (`hub-video-understanding`) | Images inform shape/poses; video informs sequence/timing. Video analysis also checks finished motion. Name a tool to choose it. A generated video can also feed GEM-X for a motion draft. |
| Validate a project or preview on the web | **Godot / Three.js** | Use for relevant destination-project checks or requested web previews. Neither is required on every job. |

These are **supported capabilities**, not a claim that everything is installed or inference-tested on your host. Ask `Check which tools are available in this environment` for a read-only distinction between installation and verified execution.

## Defaults to remember

- New meshes follow **reference image → local generation (TRELLIS.2 or Pixal3D) → Blender → render review**. For text requests, `hub-imagegen` prepares the reference first. A form that the eye judges is not put together from Blender primitives instead.
- Say how detailed the result should be: **“preview”**, **“low-poly/lightweight”**, **“high quality”** or **“full source density”** selects a matching level, and saying nothing uses the local generator's default. A triangle count you state, or your project's budget, takes priority. This sets a triangle count, not hand-modelled low-poly topology, and thin walls or openwork such as buildings can collapse at low counts. Triangle counts per level, and the evidence, are in [generation choices](generation.md).
- When a character's face or small patterns on gear matter, the texture is made at **2048** instead of the default 1024. Saying it is a character is enough, and the triangle count stays the same. If a face is smeared but the overall shape is right, raise the texture size before the triangle count.
- Prepare several directions as **one image per direction**, with the same pose, scale and framing. Images need not be square: keep their original aspect ratio. Margins are added automatically, so do not add your own. The front is required, and front and back alone are enough. Cut a turnaround sheet into separate images first. Rules per engine are in [generation choices](generation.md#give-it-one-image-or-named-views).
- **Paid Tripo is used only when you say so.** A Tripo mesh does not select paid Tripo processing automatically.
- Editing existing models does not require regeneration. Static props stay unrigged.
- Eyes, teeth, hands, blurred skin and faceted outlines of a finished model can be refined with the same comparison. Every round is compared with the model before the changes, and the original stays when nothing got better. If the pose or proportions are wrong, generating again is better. Rig after refining.
- Direct modelling takes longer than generation and uses many tokens. For furry animals, generation is recommended first. The comparison and round settings are in [direct modelling](direct-modelling.md).
- **“Build it with Three.js code”** selects [Three.js authoring](direct-modelling.md#author-in-threejs) for a new static model that is shaped by eye; walls and steps follow [the way below](#in-a-threejs-game). You get the GLB, `build.mjs` and its parameters. Blender opens the exported GLB for inspection. “For Three.js” only specifies the destination. A web preview needs its own request. Refinement of existing models uses Blender.
- Default inspection uses local renders. Add **“show it on the web”** when you want an app. Setup, inference and numerical checks are separate from actual quality approval.
- An explicit Tripo request covers one standard generation per asset. Estimates: generation 40 credits (30 with the earlier H3.1), rig 25, one motion 10, segmentation 40, texture 10–20; one credit is $0.01. The default `max_credits: 100` is a **local estimate guard**, not a server spending cap or permission for unlimited retries. Reference images are uploaded to Tripo. See [costs, credentials and recovery](../../../../docs/TRIPO.en.md).
- GPU selection, CPU threads and parallel Blender jobs follow the execution host's **private resource policy**. Busy selected resources cause waiting, not an automatic switch to another GPU. See [resource settings](../../../../docs/RESOURCES.en.md).

## What is made by code

For a new model the agent looks at **what decides the form** of each part and chooses the way. It says the way and the reason in one line and starts. In doubt it generates.

| What decides the form | Way | Suits |
| --- | --- | --- |
| The eye: free forms, sculpture, wear | **Generation** (default) | characters, creatures, statues, rocks, ordinary props, furniture, weapons |
| A drawing on something thin: lines, pattern, outline | **Artwork**: the drawing on a bent surface that bones move | wings, banners, capes, leaves, stained glass, rune circles |
| A picture that shows the form: outline and holes, pixels, heights | **Relief** computed from it | emblems, badges, signs, pixel-art items, terrain from a height map |
| Numbers: sizes that must fit, a grid, variants by value, a faceted style | **Rule** computed by a script | voxel chests, modular walls, stairs, fences, gears, gems |

- **A way you name is followed**: “make it by code”, “generate it”, “put this drawing on it as it is”. If the result falls short, you see it and get another way proposed instead of a silent switch.
- **Creatures and characters in voxel or faceted style** are generated first, then a script turns them into cubes or flat faces. “Low-poly” alone means a generation with fewer triangles.
- **Ways can be mixed in one asset**: the knight is generated, and only the cape whose crest must stay crisp and flutter is artwork.
- **A failed generation or a server that is off never switches to code.** The other way round, when the agent chose code and the part still looks wrong after about three corrections, it generates it and tells you.
- You get a GLB and its Blender source. Light trails, sparks and reactions to the game do not fit into a GLB; name your game engine when you need them.
- **Old stone and timber are made to look old**: plain solids are merged, their edges broken, and corners, foot and top get shade, dirt and moss.
- **“Build it directly” means something else**: [direct modelling](direct-modelling.md), corrected round by round against a reference picture.

The script and its input files are kept with the asset, so that it can be made again with other numbers or another picture. The method and example code are in [parts made by code](code-built.md).

## In a Three.js game

When a game is built for Three.js from the start, **props that numbers settle, such as walls, fences and steps, are made in JavaScript without going through Blender.** This applies when you say “it is for our Three.js game” or the agent works in that game's folder.

- **They are checked in Three.js.** The pieces stand in one scene with generated gravestones or characters and are seen through the game's camera. An installed Chrome or Edge is used without a window and without the GPU.
- **A GLB is the default delivery.** The game loads it at once, and it can move to another engine later. The code stays with it.
- **When play settles the size,** the code itself goes into the game. Say, for example, “a wall should appear as long as the line the player draws.”
- Gravestones, statues, barrels and characters are still generated. Repair, rigging, motion and complicated models built by hand stay in Blender. Say “in Blender” and a wall is made there too.

The method and a test are in [props for a Three.js game](threejs-games.md).

## Background prop sets

Props that fill one place, such as a graveyard, a camp or a market, are **planned as a set**, not one by one. What people look at, such as gravestones, statues and crates, is generated; walls, fences and steps that must meet are made by code and share their stone, wood and iron. Realistic sets may also use free (CC0) scanned rocks and materials. All pieces are judged together in one scene. The method and a test are in [background prop sets](prop-sets.md).

## A lighter copy

Textures make up most of a file. Say **“make the file smaller”** and you get a GLB beside the original whose textures are compressed while shape, rig and motion stay the same. Five generated models that were tried became about 4 times smaller without a visible loss. Shrinking the pictures to 1024 as well, which suits background props, makes the file smaller still. Before and after are compared in pictures, and the original is not changed.

## What is fixed and what is a default

Your words, how far something may be changed, cost and uploads, resource limits and the checks before delivery do not change. **Defaults**, such as the order of work or the tool, give way when another way clearly makes the result better; the agent says in one line what gets better and why. It never switches to save work or because a generation failed.

## How far a generated model is changed

Only as far as you say. The result is inspected equally closely every time, and flaws that were left alone are reported with a render.

| You say | What is changed |
| --- | --- |
| “use it as generated” | Shape, colour and texture stay; problems are only reported. You get the untouched GLB and one that is only placed on the floor and centred. |
| nothing about it | Only what really fails the requested use, in one small repair. For example a hole visible from the normal view, or a web between the legs that ruins the walk. Face, proportions, hair and textures stay. If only a remade hand or face would solve it, it is left alone and you are told that the request is not met yet. |
| “fix whatever is wrong” | Also faults anyone would notice, such as a smeared face or fused fingers, without asking. Sound areas stay as they are. If the whole form or pose is wrong, it is generated again locally. |
| “refine it” | The whole look, compared with the original in every round. Takes longest. |

This covers only the look of a generated model. Requested rigs and motion are made and corrected in every case. If “as generated” and rigging conflict because the mesh would have to change, you are asked first.

## Requests you can reuse

> `$3d-assets` Make a stone house for a fantasy village. Inspect renders and deliver a GLB.

> `$3d-assets` Make a zombie from this picture and fix whatever is wrong with it. Rig it and add idle, walk and attack. Use GEM-X where it helps.

> `$3d-assets` Make a statue from this picture. Do not edit it; give it to me as generated.

> `$3d-assets` Make phoenix wings to wear on the back, with splendid feathers and a wing beat.

> `$3d-assets` Make a metal wall ornament from this guild emblem PNG. The holes must stay open.

> `$3d-assets` Make a stone wall set for a dungeon: a straight 2 m piece, a corner and a doorway that fit together exactly.

> `$3d-assets` Make a set of background props for a foggy graveyard: four kinds of gravestone, a fence, an iron gate and a lantern.

> `$3d-assets` Make a stone wall and stone steps for the Three.js game in this folder. The wall comes in 2 m and 4 m sections that join.

> `$3d-assets` Make this chest GLB small enough for the web and show me the difference in quality.

> `$3d-assets` Make a dragon in voxel style.

> `$3d-assets` Make this character so its clothes can be changed: body, clothes and hair as separate models.

> `$3d-assets` Make this potion bottle with Pixal3D, lightweight for a mobile game.

> `$3d-assets` Make a shield from these front and back images.

> `$3d-assets` Build this iron gate directly, without generating it. The gate must really open and its width must be adjustable. Up to 10 rounds.

> `$3d-assets` Model this gate directly in Three.js. Check it opens 75 degrees around the hinge and deliver the GLB with editable code.

> `$3d-assets` Refine the goblin you just made: clear eyes and teeth, rounder nose and ears, at most 100,000 triangles.

> `$3d-assets` Build this chair directly, with no round limit, until the back pattern matches the reference and it has at most 20,000 triangles.

> `$3d-assets` Use Tripo to make a shield from these front and back images.

> `$3d-assets` Rig this character with Tripo and add Tripo's walk.

> `$3d-assets` Split this robot into head, torso, arms and legs with Tripo.

> `$3d-assets` Take the motion from this video with GEM-X and put it on the character.

> `$3d-assets` Make a video of this character smashing a rock with a hammer, then give it that motion. Refine it side by side with the video.

> `$3d-assets` Use Tripo to create an explorer character, rig it and add a greeting. Show it on the web.

> `$3d-assets` Edit only this character's attack. Preserve the other motions and deliver them together in one GLB.

> `$3d-assets` Make a video of this character's ponytail blowing in the wind.

> `$3d-assets` Briefly check available models and GPU/CPU limits on this host. Do not install or generate anything.

## More detail

Help requests are natural-language conversation, not new CLI subcommands. See [runtime.md](runtime.md) for commands, [specs.md](specs.md) for request fields and [execution-setup.md](execution-setup.md) for host setup and connections.

See [making human motion](../../../../docs/MOTION.en.md) for motion and [Blender](../../../../docs/BLENDER.en.md) for editing and merging. For effects such as fire or lightning, start with the separate **`$game-vfx help`**; use this skill alongside it when an effect needs a standalone 3D model.

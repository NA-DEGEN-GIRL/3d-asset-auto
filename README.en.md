# 3D Asset Auto

[한국어](README.md) | **English**

Local tools for asking an LLM to generate, edit and review 3D assets. The default workflow is **reference image → generation through comfy-bridge (TRELLIS.2) → Blender processing → agent review of measurements and renders, with necessary corrections → GLB delivery**. A destination game project is optional. The whole process and its defaults are in the [flow chart below](#flow-and-defaults).

**For a new model the agent first chooses the way that suits each part.** Forms that the eye judges, such as characters, statues and furniture, are generated with TRELLIS.2, and so is anything in doubt. Parts whose drawing is their look (wings, banners), whose form a picture states (emblems, pixel art) or that numbers settle (modular walls, voxels) are made by code. Props that fill one place, such as a graveyard or a camp, are planned together as a set. Say “by code” or “generate it” and that is followed. See [what is made by code](.agents/skills/3d-assets/references/user-guide.en.md#what-is-made-by-code).

**“Build the gate directly” selects Blender. “Build the gate directly in Three.js” selects [Three.js modelling](.agents/skills/3d-assets/references/direct-modelling.md#author-in-threejs).** Three.js authoring supports new static models. For such a model “a gate for Three.js” alone still means Blender, and “show it on the web” requests a preview.

**In a Three.js game, props that numbers settle, such as walls, fences and steps, are made in JavaScript instead of Blender.** They are checked in Chrome through the game's own camera and light and delivered as GLB, so that another engine can use them too. When the size is settled during play, such as a wall the player draws, the code itself goes into the game. Gravestones and characters are generated as before. [Props for a Three.js game](.agents/skills/3d-assets/references/user-guide.en.md#in-a-threejs-game)

**Tripo is a paid alternative only when the user explicitly selects Tripo/Tripo3D.** A configured key, missing GPU or failed local inference does not select it automatically. A failed generation is not replaced with Blender primitives that resemble the reference either. Supplied meshes and existing revisions can be edited without generating a new mesh.

The agent uses a supplied image or prepares one with the `hub-imagegen` skill. This runtime does not include a text-to-image service. **Godot checks are for relevant destination projects; an interactive viewer or browser check requires a user request.** The default review uses local renders without a browser.

**Local AI inference belongs to [`comfy-bridge`](https://github.com/NA-DEGEN-GIRL/comfy-bridge).** It sends model generation, rig drafts, part segmentation and human-motion drafts to your own Comfy3D server and runs them automatically. The one exception is the hair tool, used only on request. Looking, judging and correcting is done by the agent with this skill and Blender. A Tripo-generated model is also edited locally, without new paid work.

**For human motion only the goal is set; the agent chooses the means.** It can take motion from a video (GEM-X), make it from text (Kimodo), build it itself after watching a video, or combine these. A method you name, such as “with GEM-X”, is followed. Automatic motion is a draft that is reviewed and corrected for the character. See [making human motion](docs/MOTION.en.md).

## Flow and defaults

One request can use all three skills. The agent picks them from what you ask for. **★ marks a skill supplied by [AI Account Hub](https://github.com/NA-DEGEN-GIRL/ai-account-hub).**

```text
Request
 │
 ▼
[Agent] picks the skills that fit the request
 │
 ├─ 3D model, rig, motion ─────────── 3d-assets  → reviewed GLB
 ├─ effects: magic, impacts, fire ─── game-vfx   → effect in the game engine / web preview
 │   ├ needs a solid object ───────── handed to 3d-assets, which returns a GLB
 │   └ sound requested too ────────── ★ hub-soundgen / voices and editing: game-audio
 └─ sound, music, voices ──────────── game-audio → WAV + OGG
```

Go to: [repositories and how they connect](#repositories-and-how-they-connect) · [3D models](#3d-models-3d-assets) · [game effects](#game-effects-game-vfx) · [sound](#sound-game-audio) · [tools behind the Hub skills](#tools-behind-the-hub-skills)

In the charts below, saying the words in quotes takes that path. Otherwise the path marked “default” is used.

### Repositories and how they connect

```text
[Agent session] Claude, GPT, Gemini. Reads the skills, judges, passes files from tool to tool
 │
 │  Skills that decide what to make and how
 ├─ 3d-assets, game-vfx ─────────── 3d-asset-auto (this repository)
 ├─ game-audio ──────────────────── game-audio-auto
 │
 │  Where the skills send work
 ├─ comfy-bridge ────────────────── AI models on your own GPU server, used by 3d-assets and game-audio
 │   └ SSH or same machine ──────── Comfy3D gateway → ComfyUI
 │       ├ model generation ─────── TRELLIS.2, Pixal3D
 │       ├ rigging ──────────────── SkinTokens
 │       ├ part split ───────────── GeoSAM2, split by shape
 │       ├ human motion ─────────── GEM-X, Kimodo, transitions
 │       └ voices, on request ───── ZONOS3-Small
 │
 ├─ AI Account Hub ──────────────── outside AI services on your accounts, shared by all three skills
 │   ├ ★ hub-imagegen ───────────── make or edit images: OpenAI, Gemini
 │   ├ ★ hub-videogen ───────────── make reference video: Muse, Grok
 │   ├ ★ hub-video-understanding ── analyze video: GPT
 │   ├ ★ hub-audio-understanding ── listen and compare (GPT by default, Gemini on request)
 │   └ ★ hub-soundgen ───────────── effects, ambience, instrumentals: OpenAI Sound
 │
 ├─ direct API calls ────────────── game-audio: ElevenLabs, Gemini TTS / 3d-assets: "with Tripo"
 └─ on this machine ─────────────── Blender, Three.js modelling, game engine and web preview, sound editing, hair tool
```

**`comfy-bridge` and the Hub are not connected to each other.** The agent checks each result and carries the file across: an image from `hub-imagegen` goes into `comfy-bridge` to become a model, and a clip from `hub-videogen` goes into GEM-X to become motion. When the session has a matching tool of its own, a ★ skill [uses that first](#tools-behind-the-hub-skills) instead of the Hub.

| Repository | What it does | Without it |
| --- | --- | --- |
| **3d-asset-auto** (this repository) | The `3d-assets` and `game-vfx` skills and the Blender runtime | |
| [game-audio-auto](https://github.com/NA-DEGEN-GIRL/game-audio-auto) | The `game-audio` skill, voices and songs, sound editing | Effects, ambience and instrumentals can still be made with `hub-soundgen` alone |
| [comfy-bridge](https://github.com/NA-DEGEN-GIRL/comfy-bridge) | Sends model generation, rigging, part splitting, human motion and local voices to your GPU server and collects the results | These five cannot run as local AI jobs. Parts made by code, imports, Blender editing, “with Tripo” and ElevenLabs or Gemini voices still work |
| [ai-account-hub](https://github.com/NA-DEGEN-GIRL/ai-account-hub) | The ★ skills above and the connection to several AI accounts | Use the session's own image, video and sound tools, or supply the material |

The `comfy-bridge` repository contains only the program that sends jobs. **You need to provide a compatible Comfy3D gateway and the AI models yourself**; a stock ComfyUI does not connect as it is. The requirements are in the [comfy-bridge guide](https://github.com/NA-DEGEN-GIRL/comfy-bridge#readme). Local voices need 1.17.0 or later. As of 2027-01-01 the published version is 1.13.0, so they are not available from it yet; the other four work with 1.13.0.

### 3D models: `3d-assets`

```text
Request
 │
 ▼
[Agent] sets the goal and acceptance criteria
 │
 ├─ props that fill one place ────── background prop set: list, sizes and materials settled at once, then each piece below
 │   ├ things people look at ─────── generation (gravestones, statues, crates)
 │   ├ pieces that must meet ─────── code, rule (walls, fences, steps)
 │   └ common rocks and stumps ───── generation, or free scans in a realistic set
 ▼
[Agent] asks for each part "what decides its form?" → says the way and the reason in one line and starts
 │
 │  Ways the agent chooses itself ("generate it" or "by code" is followed)
 ├─ the eye, or in doubt ─────────── generation (default): characters, creatures, statues, furniture, weapons
 │   ├ reference image ───────────── the supplied one, otherwise made with ★ hub-imagegen
 │   ├ model ─────────────────────── comfy-bridge: TRELLIS.2 / "with Pixal3D"
 │   ├ server is off ─────────────── finish what needs no inference, report and stop; never look for another address
 │   ├ code might look better ────── make both, compare them in the same views, deliver the better one
 │   └ voxel or faceted style ────── a script converts the generated model
 ├─ a drawing on something thin ──── code, artwork: laid on a bent surface (wings, banners, capes)
 ├─ a picture that states the form ─ code, relief: from outline, pixels or heights (emblems, pixel art)
 ├─ sizes, grid, repetition ──────── code, rule: computed from numbers (modular walls, voxel chests, gems)
 │   ├ old stone and timber ──────── broken edges, with shade, dirt and moss
 │   └ Three.js game ─────────────── JavaScript instead of Blender, delivered as GLB; live code when play settles the size
 │
 │  Ways taken only when you say so
 ├─ "with Tripo" ─────────────────── Tripo API: generation (paid, default H3.5 / "with H3.1")
 ├─ Direct modelling
 │   ├ "build it directly" ───────── Blender (build.py)
 │   ├ "model it with Three.js" ──── Three.js in Node.js (build.mjs)
 │   └ Both ──────────────────────── export GLB → measure and render from matching views in Blender → review
 │       ├ revise ────────────────── rebuild with the same tool (up to 6 rounds by default)
 │       └ finish ────────────────── deliver the selected GLB and source. Import below if needed
 │
 └─ existing file ────────────────── import
 │
 ▼
[Blender] join parts · clean up · render · check → save a new revision   ◀── every ↩ below returns here
 │
 ▼
[Agent] looks at the result and decides
 │
 ├─ fix a generated model ────────── agent edits in Blender and reports the flaws it leaves
 │   ├ default ───────────────────── only what fails the requested use ↩
 │   ├ "fix what's wrong" ────────── also faults anyone would notice ↩
 │   ├ "refine it" ───────────────── the whole look, compared with the original ↩
 │   └ "as generated" ────────────── no changes
 │
 ├─ fix a part made by code ──────── correct the script or the picture and run it again ↩
 │   └ code the agent chose still looks wrong after about three corrections → generate it and say so ↩
 │
 ├─ needs a rig
 │   ├ default ───────────────────── comfy-bridge: SkinTokens ↩
 │   └ "with Tripo" ──────────────── Tripo API: rigging (paid) ↩
 │
 ├─ split into parts
 │   ├ by meaning ────────────────── agent points at the parts → comfy-bridge: GeoSAM2 ↩
 │   ├ by shape ──────────────────── comfy-bridge: automatic split ↩
 │   └ "with Tripo" ──────────────── Tripo API: segmentation (paid) ↩
 │
 ├─ needs human motion ───────────── only the goal is set, the agent picks the method (a named method is followed)
 │   ├ video ─────────────────────── supplied / ★ hub-videogen → comfy-bridge: GEM-X ↩
 │   ├ text ──────────────────────── comfy-bridge: Kimodo ↩
 │   ├ join two motions ──────────── comfy-bridge: transition ↩
 │   ├ own work ──────────────────── agent studies a video with ★ hub-video-understanding, animates in Blender ↩
 │   └ "with Tripo" ──────────────── Tripo API: motion preset (paid, only on a Tripo rig) ↩
 │
 ├─ check finished motion ────────── renders from several angles + ★ hub-video-understanding when useful
 │
 ├─ hair on request ──────────────── AnyHair (not through the bridge) → wind video / Unreal file
 │
 ├─ check a prop set ─────────────── all pieces in one scene, seen from the game's distance
 │   └ Three.js game ─────────────── in Chrome through the game's camera; the exported GLB is loaded again and compared
 │
 └─ accepted ─────────────────────── GLB delivery
     └ "make the file smaller" ───── pack-textures: a copy beside the original with only its textures compressed
```

**What is set as a default, such as the order of work or the tool,** gives way only when the result clearly gets better, and the agent says why in one line. Your words, how far something may be changed, cost and permissions, and the checks before delivery stay. See [what is fixed and what is a default](.agents/skills/3d-assets/references/user-guide.en.md#what-is-fixed-and-what-is-a-default).

**The colour and surface of parts made by code** are chosen and mixed by the agent: numbers for simple materials such as metal or gems, formulas for simple patterns, and pictures from `hub-imagegen` for drawings and for wood or stone. A generated model gets its shape and texture together. **A failed generation or an unreachable server is no reason to switch to code.**

| Step | When you say nothing | Ways to change it |
| --- | --- | --- |
| The way it is made | The agent chooses per part and says so in one line. In doubt it generates | “make it by code”, “generate it” |
| New model | TRELLIS.2, about 30,000 triangles, 1024 texture (2048 with several views). The agent raises it to 2048 for faces and small patterns | “with Pixal3D”, “10,000 triangles”, “maximum quality” |
| New model, Tripo | H3.5 with texture and PBR, at most 40,000 triangles. **Estimated 40 credits** | “with H3.1” (estimated 30 credits) |
| Background prop set | Props asked for one place are planned as a set. Things people look at are generated, pieces that must meet are code | “make the gravestones by code too”, “generate the wall as well” |
| Walls, fences and steps in a Three.js game | Made in JavaScript, delivered as GLB, checked in Chrome | “make it in Blender”, “build it inside the running game” |
| Fixing a generated model | Only what fails the requested use, in one small repair. Face, proportions and textures stay, and flaws are reported | “as generated”, “fix whatever is wrong”, “refine it” |
| Direct modelling | Blender, at most 6 rounds, ending earlier when no visible fault is left | “build it in Three.js”, “run all 3 rounds”, “until it meets the criteria” |
| Existing file | Limit of 40,000 triangles. Above it a plain model is reduced; a rigged or animated one is left alone and the import stops with a message | “keep the source density”, “up to 100,000 triangles” |
| Rigging | SkinTokens draft | “rig it with Tripo” (biped by default, quadrupeds and others possible, estimated 25 credits) |
| Splitting into parts | GeoSAM2 when named parts are needed, a split by shape when separate pieces are enough | “split it with Tripo” (estimated 40 credits) |
| Human motion | The agent picks the method, usually GEM-X when there is a video. The character's own posture and its travel are kept. Kimodo makes 3 seconds | “with GEM-X”, “5 seconds”, “in place” |
| Simple walk | `walk`, in place, authored in Blender without inference | “make it run”, “an idle” |
| Tripo cost guard | Up to an estimated 100 credits per job. It does not cap the actual charge | “within 30 credits” |
| Delivery | GLB, Blender source, renders from five directions. No game engine check and no web viewer | “check it in Godot”, “show it on the web” |
| A lighter copy | Made when the file size is limited, and offered for a model that goes into a game or onto the web | “make the file smaller”, “textures at 1024” |

Checked on 2026-12-27 against comfy-bridge 1.13.0 and Tripo's price list. The bridge owns the defaults of local generation and Kimodo, so they can change with its version. Tripo is used only when you say so, and generation, rigging, segmentation and motion are chosen separately. The [architecture guide](docs/ARCHITECTURE.en.md) has a flow chart with the role of each file.

### Game effects: `game-vfx`

```text
Request
 │
 ▼
[Agent] settles the target engine, the camera and what players should see
 │
 ├─ small edit ────────────────────── repair only the faulty layer, compare under the same conditions
 └─ new effect or rebuild
     │
     ├ reference video supplied ───── analyzed first with ★ hub-video-understanding (required)
     │   ├ event table ────────────── time, spread, cooling, fade per event → checked on source frames
     │   └ analysis unavailable ───── closely spaced frames instead, and the report says so
     └ too little reference ───────── ★ hub-imagegen / ★ hub-videogen (within what you allowed)
 │
 ▼
[Agent] chooses how to make each layer
 │
 ├─ flames, lightning, trails, sparks shaders, meshes and particles of the target engine
 ├─ artwork, textures ─────────────── ★ hub-imagegen
 ├─ solid objects ─────────────────── 3d-assets
 └─ fluids, destruction ───────────── baked in Blender when needed
 │
 ▼
[Engine / web] combined in the real playback view   ◀── every ↩ returns here
 │
 ▼
[Agent] reviews
 │
 ├─ stills ────────────────────────── same moments as the reference, several angles, backgrounds, occlusion
 ├─ whole motion ──────────────────── recorded at real speed → compared with ★ hub-video-understanding
 ├─ looks wrong ───────────────────── repair the layer that causes it ↩
 ├─ sound requested too ───────────── starts once the visual timing is settled
 │   ├ effects, ambience ──────────── ★ hub-soundgen (default): one file per event
 │   ├ speech, "with ElevenLabs" ──── game-audio
 │   ├ "you choose the sound tool" ── the agent picks a tool for each sound
 │   ├ take selection and impact ──── listen with ★ hub-audio-understanding when needed
 │   └ picture sync ───────────────── measure onset and peak → check video with audio enabled ↩
 └─ accepted ──────────────────────── effect files and sources, event times, sound
```

### Sound: `game-audio`

This skill lives in its own repository, [game-audio-auto](https://github.com/NA-DEGEN-GIRL/game-audio-auto). Without it, `hub-soundgen` can still make effect sounds.

```text
Request
 │
 ▼
[Agent] settles which event the sound belongs to, its length and its mood
 │
 │  Default tool for each kind of sound
 ├─ effects, ambience ─────────────── ★ hub-soundgen (default) / "with ElevenLabs"
 ├─ instrumental music ────────────── ★ hub-soundgen (default, up to 180 s) / "with ElevenLabs"
 ├─ song with lyrics ──────────────── ElevenLabs Music (default): your lyrics as given, or written by the agent
 ├─ speech, narration ─────────────── ElevenLabs v4 (default) / "with Gemini" / "with the local model"
 │   ├ a named character ──────────── 3 voice candidates from a description → one is stored and reused
 │   ├ passers-by, narration ──────── a native speaker from the public voice library
 │   ├ shouting, strong emotion ───── settle who hears it and when → 3 takes, faulty ones dropped, one delivered
 │   └ "with the local model" ─────── comfy-bridge → ZONOS3 on your GPU server. For minor parts; a dialect needs a recording that speaks it
 │
 │  Words that change how the tool is chosen
 ├─ "you choose" ──────────────────── the agent picks for each sound → says what it used and why
 ├─ a voice you already accepted ──── that voice and model are kept
 │
 └─ existing recording ────────────── import
 │
 ▼
[Edit] trim · level · fade · loop → save a new version, keep the original   ◀── ↩ returns here
 │
 ▼
[Review] measurements → every take is heard before delivery
 │
 ├─ the session can hear files ────── it listens itself
 ├─ it cannot ─────────────────────── ★ hub-audio-understanding: a listening AI takes several files in one call
 │   ├ speech ─────────────────────── feeling without the script → compared with the script → doubtful words again
 │   ├ effects ────────────────────── what it sounds like, cuts and stray noise, missing stages
 │   └ ambience, music ────────────── what it sounds like, the loop join, sounds that stand out, mood
 ├─ must fit a picture ────────────── ★ hub-video-understanding: a video with its sound
 ├─ nothing may be sent out ───────── marked as not reviewed, you get files to listen to
 │
 ├─ sounds wrong ──────────────────── fixed by editing ↩, or made again within the request
 └─ accepted ──────────────────────── WAV (master, for editing) + OGG (small copy for web and similar builds) and playback information
```

### Tools behind the Hub skills

The same skill uses different tools depending on the model that handles your request. A matching tool of the session's own comes first, otherwise the Hub. Saying “with Hub MCP” uses only the Hub.

| Skill | GPT session | Gemini session | Claude session |
| --- | --- | --- | --- |
| `hub-imagegen` | own tool | own tool | **Hub** → OpenAI |
| `hub-soundgen` | own Sound plugin, otherwise Hub | **Hub** → OpenAI Sound | **Hub** → OpenAI Sound |
| `hub-video-understanding` | own tool | own tool | **Hub** → GPT |
| `hub-audio-understanding` | native listening if available, otherwise Hub | native listening if available, otherwise Hub | native listening if available, otherwise Hub |
| `hub-videogen` | **Hub** → Muse, otherwise Grok | **Hub** → Muse, otherwise Grok | **Hub** → Muse, otherwise Grok |

Hub uses GPT by default for standalone audio and Gemini on request. Each Hub skill owns its routing rules, which may change with the version.

## Documentation

| Task | Guide |
| --- | --- |
| Recall model choices, options and request examples | `$3d-assets help` — [in-skill user guide](.agents/skills/3d-assets/references/user-guide.en.md) |
| Recall VFX tools, production choices and request examples | `$game-vfx help` — [VFX user guide](.agents/skills/game-vfx/references/user-guide.en.md) |
| Make a first asset in an installed runtime | [Quick start](QUICKSTART.en.md) |
| Install on another computer or delegate installation to an LLM | [Installation](INSTALL.md) |
| Use paid Tripo single-image or multiview generation | [Tripo](docs/TRIPO.en.md) |
| Rig, animate or segment an asset locally | [Character processing](docs/CHARACTERS.en.md) |
| Author custom motion, edit rigs or combine clips | [Blender editing](docs/BLENDER.en.md) |
| Diagnose damaged surfaces and reuse a finishing approach | [Finishing](docs/FINISHING.en.md) |
| Make human motion from a video or text | [Making human motion](docs/MOTION.en.md): GEM-X, Kimodo or the agent's own work, applied to an existing rig as a new clip |
| Protect shared GPUs and set CPU budgets | [Resource policy](docs/RESOURCES.en.md) — private operator settings and actual worker enforcement |
| Define functional criteria and review each motion | [Quality](docs/QUALITY.en.md) |
| Plan image/video references for difficult or creative motion | [Motion references](docs/MOTION_REFERENCES.en.md): image and video skills (`hub-imagegen`, `hub-videogen`, `hub-video-understanding`), frame review and Blender application |
| Author and review game effects | [game-vfx skill](.agents/skills/game-vfx/SKILL.md), [design and execution](docs/GAME_VFX_DESIGN.en.md), [VFX authoring and experiments](docs/VFX.en.md): choose authoring and playback for the destination project, with [sound](.agents/skills/game-vfx/references/workflow.md#sound) on request |
| Evaluate the VFX skill in a fresh LLM session | [Independent-session testing](docs/VFX_TESTING.en.md): real requests, per-effect results and failure evidence |
| Maintain the repository | [Agent instructions](AGENTS.md) |
| Understand data flow and validation states | [Architecture](docs/ARCHITECTURE.en.md) |
| Resolve setup, generation or viewer failures | [Troubleshooting](docs/TROUBLESHOOTING.en.md) |
| Read the asset skill | [3d-assets/SKILL.md](.agents/skills/3d-assets/SKILL.md) |
| Find documentation from an agent | [llms.txt](llms.txt) |

To delegate installation, provide the repository URL and ask:

> Read INSTALL.md and AGENTS.md. Install the default runtime in my chosen folder, connect the skill, generate a TRELLIS.2 model from a reference image, and inspect its rendered images.

## Implemented capabilities

| Capability | Current scope |
| --- | --- |
| Default image-to-3D | TRELLIS.2 (default) or Pixal3D from one reference image or 2–4 directions including the front, submitted through comfy-bridge to your own Comfy3D gateway |
| Explicit Tripo generation | One image or 2–4 named views including the front; paid standard PBR generation |
| Parts made by code | Chosen by the agent per part, or on “by code”. Moving surfaces that carry a drawing, solids from a picture's outline, pixels or heights, and geometry computed from sizes and rules. Can also turn a generated model into voxel or faceted style; [method and examples](.agents/skills/3d-assets/references/code-built.md) |
| Background prop sets | Props for one place planned together: things people look at are generated, walls, fences and steps that must meet come from code with shared materials, common rocks and stumps also from free scans; [method and test](.agents/skills/3d-assets/references/prop-sets.md) |
| Props for a Three.js game | Walls, fences and steps in JavaScript, seen in Chrome together with generated models and saved as GLB; [guide and test](.agents/skills/3d-assets/references/threejs-games.md) |
| Direct modelling (on request) | Build a new model with Blender or explicitly request Three.js. Refining an existing model uses Blender. Compare each round’s GLB through the same camera and keep the chosen script and `params.json` with the model. [Round limits and authoring](.agents/skills/3d-assets/references/direct-modelling.md) |
| Import | GLB/Blend; `character` preserves rigs/clips, `animated` preserves unrigged object/morph clips |
| Static edits | Named-object rename, size, position, material, normals and small-gap welding |
| Rig drafts | SkinTokens skeleton/weights through comfy-bridge; models of several objects keep their separation and names |
| Basic motion presets | Procedural Blender IK without inference: `idle`, `walk`, `run`, preserving other clips |
| Human motion | `motion`: motion from a video (GEM-X), text (Kimodo) or an earlier job applied to an existing rig as a new clip, preserving others |
| Blender authoring | Object/custom motion and rig/weight/material edits in a new revision |
| A lighter copy | `pack-textures` stores a GLB beside the original with only its textures compressed; shape, rig and motion stay, and before and after are compared in pictures |
| Clip merging | Compatible revision or external GLB clips combined in one GLB |
| Clip preservation comparison | `compare-animations` compares time, interpolation, transforms and model data; no Blender required |
| Purpose-based assessment | Optional `assess`: usage/playback contracts, loop/activity checks, critical moments from multiple views and missing coverage |
| Part segmentation | Through comfy-bridge: named parts from agent-selected points (GeoSAM2) or an automatic split by shape → review of each part |
| Explicit Tripo processing | On requests such as “rig it with Tripo” or “split it with Tripo”: paid rigging (bipeds, quadrupeds and more), motion presets, segmentation and texturing, also for locally made models |
| Revisions and delivery | Preserved parents, editable Blend, self-contained GLB, five overview PNGs and inspection/provenance records |
| Optional project adapters | Godot import/mesh/material/collision checks; requested Three.js preview with orbit, zoom, wireframe, revision selection and downloads |
| Separate `game-vfx` skill | Blender noise/lightning-path authoring, reusable ice clips, fire/ice/lightning Three.js playback and requested web previews |
| Agent access | CLI, linked personal skill and optional stdio MCP |

`process` motion presets are procedural. `motion` matches leg length and ankle and hip height only; fingers, tool contact, intersections and loops need the agent's review and correction. General automatic retarget solvers, automatic retopology and texture rebaking are not implemented. Several input directions are supported through comfy-bridge and Tripo. Inspect actual geometry, part boundaries, materials and motion; retain unclassified faces.

Numerical checks, visual review and engine/browser checks provide different evidence. An importer or renderer succeeding does not prove useful game motion or artistic quality.

Game VFX uses a separate [game-vfx skill](.agents/skills/game-vfx/SKILL.md) to **inspect the actual project's renderer, version, device, camera, interactions and quality target before choosing authoring and playback methods**. Blender is a preferred available local tool for relevant ingredient authoring and baking; procedural fields, curves, particles and shaders are also valid methods. Simulation is an option for achieving the requested expression, not a quality guarantee. The initial implementation provides a spatial fire shader, an existing ice-fracture clip, branching lightning and a [Three.js gallery](docs/GAME_VFX_DESIGN.en.md). Use `3d-assets` when a separate physical model such as an ice chunk or meteor, or mesh animation, is needed; effects without model requirements need no TRELLIS.

The fire example is not fluid simulation, and the ice uses precomputed movement on a flat surface. Separate reusable sources, materials, visual intent and event contracts from engine-specific shaders, particles and scenes; the latter do not all fit in a GLB. This is not a general VFX generation CLI/MCP, arbitrary-terrain collision system, automatic cross-engine converter or commercial-quality guarantee. Existing [VFX experiments](docs/VFX.en.md) remain available, with references, multiview/playback review and repairs performed per effect. With no engine selected, prioritize the requested output format and include suitable ingredients and specifications; launch a web preview only when requested.

For several motions, complete **references → authoring → multiview/playback review → repair and recheck for each clip**, then deliver them together. Repeated or side-swapped generated poses need diagnosis; use existing motion or video when images cannot resolve sequencing. Do not compress the entire requested set into one or two overview sheets. See [per-clip completion](docs/QUALITY.en.md#complete-each-requested-clip).

For difficult or creative motion, plan image and temporal references during initial design. The `hub-videogen` skill from AI Account Hub (Muse Video or Grok Imagine) can film the character itself performing the motion, as a reference or as input for a GEM-X draft, after the video's structure and contacts are inspected. The `hub-video-understanding` skill reports the order and times of events in footage and [checks finished motion and effects](docs/MOTION_REFERENCES.en.md#check-finished-motion-as-video) as real-speed video. Video tools and FFmpeg are optional reference tools and are not added to the default installation.

After a scoped clip edit, [compare preservation](docs/BLENDER.en.md#editing-one-clip-and-comparing-preservation). A data change calls for diagnosis: the tool does not replace pose/timing comparison of resampled motion or visual review.

## Get started

Follow [INSTALL.md](INSTALL.md) on a new machine. The default installation is **the Python environment, Blender and a comfy-bridge connected to your gateway**; no AI model is downloaded to this computer. Godot, Node.js and the web build are optional.

An explicitly selected Tripo-only installation needs Python, Blender and a key, without comfy-bridge. Images are uploaded to Tripo and credits are charged. An explicit standard-generation request covers one generation per requested asset without repeated credit approval. The estimated cost is 40 credits and the default estimate guard is 100; see the dated estimate and spending limits in the [Tripo guide](docs/TRIPO.en.md).

Prepare `.work/asset.json` from the [quick-start example](QUICKSTART.en.md), then run from the runtime root:

```sh
uv run --no-sync python -m asset_auto.cli doctor
uv run --no-sync python -m asset_auto.cli generate .work/asset.json --async
```

Inspect the completed local PNGs and deliver the GLB/source. For a requested web preview, complete the [optional installation](INSTALL.md#optional-project-checks-and-viewer), then use `start-viewer.cmd` or `sh start-viewer.sh`.

Example requests after connecting the skill:

> `$3d-assets` Make a wooden treasure chest within 12,000 triangles. Inspect the renders and deliver a GLB.

> `$3d-assets` Make phoenix wings to wear on the back, with splendid feathers and a wing beat.

> `$3d-assets` Change only the grip of this existing sword to burgundy and preserve the previous revision.

> `$3d-assets` Use Tripo3D with these front/back images to make a chest and review the renders.

> `$3d-assets` Rig this character and add a walk. Inspect joint deformation before delivery.

> `$3d-assets` Segment this model locally and name the parts after inspecting their individual renders.

Copying the skill folder alone does not install the runtime. Follow the [skill-link procedure](INSTALL.md#4-connect-the-agent-skill) to use the shared checkout from another project.

For VFX, connect the separate `game-vfx` skill and follow [design and execution](docs/GAME_VFX_DESIGN.en.md). Existing Blender can author the ingredients; procedural fire/lightning work does not need comfy-bridge. Example request: “`$game-vfx` Create a game fire pillar, refine it against references, and show it in a web preview.”

## Recorded validation

On **2026-12-31**, all 12 Three.js scripts for the gate, fox and goblin reproduced byte-identical GLBs on the test host. All four gates rotated about their hinges and rebuilt with a different bar count. Every fox and goblin had non-manifold edges on the body. See the [Blender and Three.js comparison](.agents/skills/3d-assets/references/direct-modelling.md#threejs-and-blender).

On **2026-12-27**, after rigging, segmentation and human motion moved to comfy-bridge 1.13.0, the paths were run with one goblin model: rigging a 36-object version, splitting by points and by shape, and applying motion from a video (GEM-X) and from text (Kimodo). The motion needed one correction of posture and ground contact, and one foot still hovers slightly. See the [rigging and segmentation record](docs/CHARACTERS.en.md#review-and-recorded-validation) and the [motion record](docs/MOTION.en.md#what-was-checked).

The results below predate that, from the v0.1 implementation as of **2026-09-15**, when this repository ran the models itself. These are development records, not mandatory steps for every asset:

- Existing Windows/Linux tests and web builds passed. Actual Blender processing, two types of edits, source preservation, GLB reimport and Godot checks passed on Windows and Linux CI.
- The 19 new clip-comparison tests cover data changes, resampling, interpolation, weights, morphs and CLI/MCP access. A real seven-clip GLB comparison distinguished one intended edit from six preserved clips and unchanged model data. This does not reapprove visual quality.
- One TRELLIS inference using F16 weights at resolution 512 took about 79 seconds on an RTX 5090. This excludes overall processing time and is not a performance guarantee for other hardware. Linux TRELLIS GPU inference remains untested.
- Browser checks loaded the sample chest, sword, AI chest and revisions. Remaining holes/color differences in the AI chest were recorded as a failed visual review.
- Real GeoSAM2 inference preserved 18,984 triangles and produced ten agent-observed names plus unclassified faces. Missed/misclassified regions remain; semantic part quality is a draft. The original mesh was an existing Tripo asset, while this processing used no API.
- SkinTokens inference and five-view static review passed on a 46-bone zombie and an unrelated 80-bone Microsoft Rocketbox adult model. Adult motion remains untested. The zombie's local presets passed a bounded prototype deformation review and floor checks; foot sliding, natural heel-to-toe gait and continuous collisions were not established. See [character validation](docs/CHARACTERS.en.md#review-and-recorded-validation).
- Kimodo generated a real text-conditioned four-second, 120-sample motion on an RTX 5090 and applied it to the existing zombie, preserving its four clips. Despite multiview review and local corrections, hand/head contact and arm deformation remained; visual quality was recorded as failed.
- Live Tripo single-image generation used 30 credits; segmentation used 40 and yielded 13 inspected/named regions with fused areas/open cuts. Rigging used 25 credits and walking used 10. The remote walk itself penetrated the floor, so visual gait review failed. Live `idle`/`run`, multiview generation and quality/speed comparisons against TRELLIS remain untested. See [Tripo validation](docs/TRIPO.en.md#recorded-validation).

The GitHub checks were removed on 2027-01-01. Run the commands in [AGENTS.md](AGENTS.md#validation-matched-to-the-change) yourself. Example specs are tracked; generated assets, references and local run records are not. A fresh clone has an empty library.

## Storage and dependencies

`.runtime/` holds portable tools/models, `.assets/` holds assets/jobs, `.work/` holds temporary specs and evidence, and `.secrets/` can hold private keys. They are excluded from Git. Back up `.assets/` separately to preserve generated work.

Core pins are in [bootstrap.py](scripts/bootstrap.py). Installed hashes/provenance are recorded under `.runtime/installed/`. The models used for local inference, and their versions, are managed by comfy-bridge and its gateway.

- [Blender](https://www.blender.org/): modeling, inspection, rendering and GLB export.
- [TRELLIS.2](https://github.com/microsoft/TRELLIS.2): image-to-3D (comfy-bridge).
- [Tripo](https://developers.tripo3d.ai/en/docs): explicitly selected paid cloud generation.
- [SkinTokens](https://github.com/VAST-AI-Research/SkinTokens), [GeoSAM2](https://github.com/VAST-AI-Research/GeoSAM2): rigging and segmentation (comfy-bridge).
- [GEM-X](https://github.com/NVlabs/GEM-X), [Kimodo](https://github.com/nv-tlabs/kimodo): human motion from video or text (comfy-bridge).
- [Godot](https://godotengine.org/) provides optional engine checks. [Three.js](https://threejs.org/) supports props for Three.js games, and direct modelling and web previews on request.

Tools, model weights and components such as DINOv3/BiRefNet have their own terms. This repository does not redistribute binaries or model weights.

The new `game-vfx` [web example source](examples/game-vfx/LICENSE.txt) is MIT; its [Blender Python helper](.agents/skills/game-vfx/scripts/COPYING.txt) is GPL-3.0-or-later. These scoped notices do not relicense the rest of the repository, generated media or external inputs. Preserve dependency notices and check input-material terms when distributing outputs.

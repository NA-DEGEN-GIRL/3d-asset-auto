# Installation guide for humans and coding agents

Install one shared runtime checkout, then point the agent skill or an optional MCP client at it. This is a repository-based installation, not a published standalone skill/plugin package. Read [AGENTS.md](AGENTS.md) before modifying the repository.

## 1. Choose the installation scope

| Profile | Install | Enables |
| --- | --- | --- |
| Default core | Python environment, Blender, and a `comfy-bridge` CLI connected to the operator's Comfy3D gateway | Model generation, rig drafts, part segmentation, human motion, Blender editing, local render review → GLB. No AI model is downloaded to this machine |
| Hair strands, on demand | Isolated AnyHair environment (Windows or Linux x64) | Strands and wind video from an existing hair mesh; [setup and limits](.agents/skills/3d-assets/references/hair.md) |
| Explicit Tripo-only | Python environment, Blender, Tripo API credentials and credits | Paid cloud generation → local Blender processing; no `comfy-bridge` needed |
| Godot adapter | Godot binary | Import checks when relevant to the destination project |
| Direct modelling in Three.js, on request | Blender, Node.js 22+ with `zlib.crc32` and `npm --prefix web ci` | [Author a new model in JavaScript](.agents/skills/3d-assets/references/direct-modelling.md#author-in-threejs) and compare the GLB in Blender without building the viewer |
| Props for a Three.js game | Node.js 22+, an installed Chrome, Edge or Chromium, and Three.js from the game or `npm --prefix web ci` | [Walls, fences and steps in JavaScript](.agents/skills/3d-assets/references/threejs-games.md), looked at in Three.js without a window or GPU |
| Interactive viewer | Node.js/npm and web bundle | A user-requested interactive preview or browser check |
| MCP addition | Python `mcp` extra and client configuration | The same runtime operations through stdio tools |

Default requirements: Windows/Linux x64, Git and uv. The commands below select Python 3.13 through uv; the package declares 3.11+, but 3.13 is the exercised setup. Inference GPUs and models belong to the gateway, not to this machine. Node.js/npm is optional for the core. The viewer and explicit Three.js modelling share the dependencies in `web/package-lock.json`. Godot is not a core dependency.

Keep disk space for the portable Blender, Python/npm dependencies and saved revisions. Installed tools and local assets are not in Git. A fresh clone starts with an empty library.

If a required prerequisite is missing, use the host's established package manager or official distribution. Inspect existing versions first. Do not replace a working system Python. If `comfy-bridge` or its gateway is unavailable, report the blocker; do not install inference models on this machine as a substitute. Select Tripo only when the user explicitly chooses it; credentials or a gateway failure do not authorize switching providers.

## 2. Default installation

Clone into the user's chosen location. For an existing checkout, inspect `git status` and `git remote -v`; preserve local changes and installed assets. Do not clone over or reset an existing directory.

Windows PowerShell example:

```powershell
git clone https://github.com/NA-DEGEN-GIRL/3d-asset-auto.git 'D:\#programming\3d-asset-auto'
Set-Location 'D:\#programming\3d-asset-auto'
```

Linux example (replace the location as needed):

```sh
git clone https://github.com/NA-DEGEN-GIRL/3d-asset-auto.git ./3d-asset-auto
cd ./3d-asset-auto
```

From the repository root, on either OS:

```sh
uv sync --locked --python 3.13
uv run --no-sync python scripts/bootstrap.py
uv run --no-sync python -m asset_auto.cli doctor
```

The installer defaults to `--only core`, which is Blender. [`comfy-bridge`](https://github.com/NA-DEGEN-GIRL/comfy-bridge) is a separate program with its own installation and private gateway settings. Put it on PATH, or name it in the `comfy_bridge` field or `ASSET_AUTO_COMFY_BRIDGE` ([configuration](#6-existing-tools-and-configuration)), then check the connection:

```sh
comfy-bridge doctor --json
```

Expected: `providers.local` is true. `doctor` finds paths; it does not contact the gateway or prove that inference works. `providers.trellis: false`, a missing Godot and a missing `web/dist` are normal. The exercised bridge version is 1.13.0.

Run a real reference-image generation using [QUICKSTART.en.md](QUICKSTART.en.md). Inspect numeric results and open the local PNG renders with the agent's image-inspection tool. Deliver the GLB/source and observations. This completes the normal asset workflow without an engine, browser or web server.

The pinned portable tool versions are defined in [scripts/bootstrap.py](scripts/bootstrap.py). Downloads go under `.runtime/`, and checksums/source metadata under `.runtime/installed/`. For release API rate limits, the installer accepts an existing `GITHUB_TOKEN` environment variable for HTTPS requests to `api.github.com` only. It does not require a token on an ordinary successful public download. Never put a token in a committed file or printed command.

## 3. Inputs and verification

Run one reference-image request as described in QUICKSTART and report the installation verified only after real inference succeeds. For a text-only request, the agent prepares a reference with the optional `hub-imagegen` skill from [AI Account Hub](https://github.com/NA-DEGEN-GIRL/ai-account-hub) or, without it, the session's built-in image tool. This runtime has no text-to-image service. If neither an image nor that capability is available, request a reference instead of constructing Blender primitives from the prompt.

Rigging, segmentation and human motion need no further installation: they are other tasks of the same gateway. See [rigging and segmentation](docs/CHARACTERS.en.md) and [human motion](docs/MOTION.en.md). Blender edits, object motion, the `idle`/`walk`/`run` presets and clip merging use no inference.

An installation from before this change may still hold `.runtime/local-rig`, `.runtime/local-parts` and `.runtime/kimodo`. Nothing uses them now. Remove them only when the operator asks, and check first that no other checkout points at them.

`provider: "trellis"`, which runs trellis.cpp on this machine's own NVIDIA GPU, is kept for older revisions. For a user who names it, install it with `--only trellis` and `--only models` (about 16.5 GB). `--only all` adds both and Godot.

## Optional Tripo cloud provider

For a user-selected Tripo-only installation, clone and enter the checkout as above, then run:

```sh
uv sync --locked --python 3.13
uv run --no-sync python scripts/bootstrap.py --only blender
```

Configure `TRIPO_API_KEY` in the process environment or put only the key in the ignored runtime file `.secrets/tripo_api_key`. `TRIPO_API_KEY_FILE` can point to another private key file. Do not paste the key into a chat, spec, command argument or tracked configuration. No Tripo SDK or separate cloud service is installed by this adapter.

Read [docs/TRIPO.en.md](docs/TRIPO.en.md) for supported PNG/JPEG inputs, single-image/multiview specs, `tripo-plan`, read-only balance verification and charged submission. `doctor` cannot prove the key is valid or the account has credit. A missing `comfy-bridge` does not block explicitly selected Tripo, but Blender is still needed for output processing and render review. An existing default installation can add credentials without reinstalling its tools.

An explicit request to generate with Tripo covers one standard generation per requested asset. The optional `tripo.max_credits` defaults to 100; standard generation is estimated at 40 credits. Do not pause for a separate credit confirmation within that scope. Honor a smaller user limit and keep unrequested paid retries, upgrades and variants outside the default scope.

The same Tripo-only installation supports explicitly selected Tripo rigging, preset animation and semantic segmentation of completed revisions, including TRELLIS/import assets. Read [docs/TRIPO.en.md](docs/TRIPO.en.md#rigging-animation-and-segmentation) for paid processing and [docs/CHARACTERS.en.md](docs/CHARACTERS.en.md) for shared review/import rules. This cloud option does not use `comfy-bridge`.

## Optional direct modelling in Three.js

For a new static model explicitly requested in Three.js, install Node.js 22+ with `zlib.crc32` and keep Blender available for review. From the runtime root, install the locked dependencies and initialise a fresh work folder.

```sh
npm --prefix web ci
uv run --no-sync python .agents/skills/3d-assets/scripts/direct/direct.py start .work/direct/gate-js --author three --height 2.6 --rounds 3 --criterion "The gate has two distinct hinges"
```

`start` prepares the run. Follow [Author in Three.js](.agents/skills/3d-assets/references/direct-modelling.md#author-in-threejs) to write `build.mjs` and `params.json`, then run and review each round. This workflow needs no browser or viewer build. Omit `--author three` to model in Blender.

## Optional project checks and viewer

Choose an engine check from the destination project's needs; for an unknown destination, keep the result portable. Godot and Three.js do not both need to run. Unperformed optional checks are untested, not a core failure.

For a relevant Godot check, reuse that project's installed Godot through local configuration, or install the adapter:

```sh
uv run --no-sync python scripts/bootstrap.py --only godot
uv run --no-sync python -m asset_auto.cli godot ASSET_ID REVISION
```

For an explicitly requested interactive viewer or browser rendering check, prefer an existing project app. To use this optional viewer, install Node.js/npm and then run:

```sh
npm --prefix web ci
npm --prefix web run build
```

Start with `./start-viewer.cmd` in PowerShell or `sh start-viewer.sh` on Linux, then open http://127.0.0.1:8765/. Windows runs a hidden background server with logs in `.work/viewer/`; Linux keeps a foreground terminal. No boot/login service is installed. Do not start or build a web app merely to let the agent inspect a model; local PNG review is the default.

## 4. Connect the agent skill

Use [.agents/skills/3d-assets/SKILL.md](.agents/skills/3d-assets/SKILL.md) in the checkout. Its Python wrapper finds the runtime's `.venv` by resolving its own real path. **Link the entire skill folder to this checkout; do not copy it to an unrelated folder.** An environment variable alone does not relocate the wrapper's Python environment.

For an agent with repository skill discovery, work in this checkout. For use from other game projects, create a personal skill link. The following Codex layout is the one used in this project; other agents can read the skill directly and invoke its absolute script path.

Windows PowerShell, from the repository root:

```powershell
$assetRepo = (Get-Location).Path
$assetCodexHome = if ($env:CODEX_HOME) { $env:CODEX_HOME } else { Join-Path $env:USERPROFILE '.codex' }
$assetSkills = Join-Path $assetCodexHome 'skills'
$assetSkillLink = Join-Path $assetSkills '3d-assets'
New-Item -ItemType Directory -Path $assetSkills -Force | Out-Null
if (Test-Path -LiteralPath $assetSkillLink) {
    Get-Item -LiteralPath $assetSkillLink | Select-Object FullName, LinkType, Target
} else {
    New-Item -ItemType Junction -Path $assetSkillLink -Target (Join-Path $assetRepo '.agents\skills\3d-assets')
}
```

If a link already exists, verify it targets this checkout. Preserve an existing different skill instead of silently replacing it.

Linux, from the repository root:

```sh
asset_repo="$(pwd -P)"
asset_skills="${CODEX_HOME:-$HOME/.codex}/skills"
mkdir -p "$asset_skills"
ln -sT "$asset_repo/.agents/skills/3d-assets" "$asset_skills/3d-assets"
```

`ln -sT` intentionally refuses to replace an existing destination or create a nested link inside it. Inspect that destination when it exists.

Verify the wrapper from a **different working directory**, using absolute paths. Windows example for this checkout (adapt on another machine):

```powershell
& 'D:\#programming\3d-asset-auto\.venv\Scripts\python.exe' 'D:\#programming\3d-asset-auto\.agents\skills\3d-assets\scripts\assetctl.py' doctor
```

On Linux, the interpreter is `<checkout>/.venv/bin/python`. The JSON `root` must identify the intended runtime. Skill discovery may require a new agent session; if it is not listed, supply the skill file's absolute path explicitly. Do not claim a personal skill is connected solely because the repository was cloned.

For `game-vfx`, use the same link procedure with `game-vfx` in both the source and destination folder names. Its bundled gallery resolves this checkout through the link; using an existing game's renderer does not require adopting that gallery or `comfy-bridge`. See the [VFX guide](docs/VFX.en.md) and [independent-session testing](docs/VFX_TESTING.en.md). Verify discovery in the testing session; an already loaded skill may need a fresh session or explicit reread after an update.

## 5. Optional MCP client connection

Install the extra before launching the client:

```sh
uv sync --locked --extra mcp
```

Generic stdio launch configuration (adapt the enclosing structure to the client):

```json
{
  "command": "uv",
  "args": [
    "--directory", "D:/#programming/3d-asset-auto",
    "run", "--no-sync", "python", "-m", "asset_auto.cli", "mcp"
  ],
  "env": {"ASSET_AUTO_ROOT": "D:/#programming/3d-asset-auto"}
}
```

Replace both paths with the actual checkout. Use an absolute `uv` executable path if the client does not inherit PATH. This is not a complete client-specific config file and is not automatically registered by installation.

Core tool names: `asset_capabilities`, `generate_asset`, `edit_asset`, `asset_job_status`, `list_assets`, `inspect_asset`, `validate_in_godot`. Generation, edits and Godot checks return a submitted job; query its status to obtain results. Read [mcp_server.py](src/asset_auto/mcp_server.py) for the full current tool list. The visual `review` operation remains a CLI command. MCP does not supply browser or image-inspection tools. A client using Tripo must inherit the key environment or use the same private key file; never place the secret in a shared MCP config.

Tripo additions are `tripo_plan`, `tripo_balance` and `resume_tripo_asset`; the last returns a job ID to query with `asset_job_status`.

Default local processing uses `process_plan`, `process_asset`, `prepare_local_segmentation` and `resume_asset_processing`; human motion uses `motion_plan`, `apply_motion` and `resume_motion`. Preparation, processing and recovery return jobs; plan is read-only. `tripo_process_plan`, `process_tripo_asset` and `resume_tripo_processing` retain the explicitly paid path. Read [PostprocessRequest](src/asset_auto/models.py) and the [character guide](docs/CHARACTERS.en.md) for exact inputs.

## 6. Existing tools and configuration

Optional `asset-system.local.json` in the runtime root:

```json
{
  "blender": "D:/tools/blender/blender.exe",
  "comfy_bridge": "D:/tools/comfy-bridge/comfy-bridge.exe",
  "godot": "D:/tools/godot/Godot_console.exe"
}
```

These are placeholders; omit keys for tools managed by the installer. Tool lookup order is environment override → local config → portable `.runtime` discovery → PATH. Environment names are `ASSET_AUTO_BLENDER`, `ASSET_AUTO_COMFY_BRIDGE` and `ASSET_AUTO_GODOT`. The older direct path also reads `trellis`/`models` and `ASSET_AUTO_TRELLIS`/`ASSET_AUTO_MODELS`. Relative tool/model paths resolve against the runtime root.

Runtime root selection for the CLI is `--root` (before the subcommand) → `ASSET_AUTO_ROOT` → current working directory. For example, `python -m asset_auto.cli --root /absolute/runtime doctor`. Input paths resolve against that runtime root, not the JSON file's directory. Use absolute paths for files in another project, including Tripo `image` and named `views`.

## 7. Installation acceptance and updates

Report the chosen profile, absolute checkout path, actual versions/paths, generated asset/revision, provider execution evidence, numeric/visual findings and skill/MCP connection status. Include a viewer URL or engine result only when requested/relevant and actually tested. Default installation acceptance requires a real generation through `comfy-bridge` and Blender output inspection, not Godot or Three.js. For explicit Tripo, distinguish local setup/read-only account checks from an authorized paid generation and inspect its Blender outputs after completion. A successful `doctor` or submitted job alone is insufficient.

For updates, inspect the worktree and use a fast-forward pull when clean and appropriate. Stop verified active worker/viewer processes before changing their Python environment; on Windows, reinstallation can fail while executables are in use. Run `uv sync --locked` (with `--extra mcp` if used). Rebuild/restart the viewer only if that optional component is in use. Re-run bootstrap only for tool/model components that need installation or a changed pin.

Preserve `.assets/` and local configuration. Do not use `git clean -fdx` or remove `.runtime/` as a general repair step. See [troubleshooting](docs/TROUBLESHOOTING.en.md) for process, download and job failures.

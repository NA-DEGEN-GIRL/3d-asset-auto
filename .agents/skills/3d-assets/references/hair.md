# Hair strands and wind (optional)

Use this only when the user asks for hair strands, a groom, hair cards or hair moving in the wind. It turns an existing polygon hair mesh into strands with [AnyHair](https://github.com/baitouwuya/any-hair) 1.4.0 (Apache-2.0). It does not generate hair from an image; make the hair mesh first. Do not install it for ordinary character or hair work.

Everything it needs lives in [`scripts/hair/`](../scripts/hair/): the installer, the hash-pinned [dependency lock](../scripts/hair/requirements.lock) and the wind tool. Run it from the runtime root on the Windows or Linux x64 host that has the files; the Windows bridge does not route this script.

```sh
uv run --no-sync python .agents/skills/3d-assets/scripts/hair/hair.py setup
```

Setup installs into `.runtime/anyhair/`, separate from the app environment, and prints the path of the `anyhair` command. Windows gets the published wheel. Upstream publishes none for Linux, so setup compiles the same release from its pinned commit, which needs `git` and `g++` or `clang++` and takes about two minutes. The wind tool also needs `ffmpeg` on PATH. The Blender add-on is not installed: it needs Blender 5.3 or later. AnyHair's native library is not code-signed.

## Pick the output

| Goal | Use |
| --- | --- |
| Video of hair in the wind | `hair.py wind`, below |
| Strands for Unreal, or a still render | `anyhair groom HAIR.glb -o DIR --format ue-abc,scalp-obj --preset STANDARD --json` |
| Hair in a real-time game | Keep the polygon hair. Try `anyhair cards` only when cards are requested |

Hair cards are Beta upstream. On eight stylised doll hairstyles both card styles looked worse than the source meshes: broken clumps, visible scalp and a lost braid. Realistic hair is untested.

For direct `anyhair` commands:

- Pass `--front-axis NEG_Y` when the glTF face looks towards +Z. Automatic detection failed on a bob and on side buns.
- Leave out `--head`. With a head mesh, most REALISTIC cards disappeared.
- `.abc` files are in Unreal axes and centimetres. Blender 4.5 imports them, but the strands need converting back to match the source mesh.

## Film hair in the wind

```sh
uv run --no-sync python .agents/skills/3d-assets/scripts/hair/hair.py wind HAIR.glb --body BODY.glb --out OUT --preview
```

`--preview` writes only `OUT/sheet.png`, with one frame every half second. Inspect it, adjust, then repeat the same command without `--preview` for `OUT/wind.mp4`. The full run reuses the preview's motion unless an input or motion option changed. A six-second shot took about six minutes for the preview and six more for the video on a 12-thread desktop with a GPU.

When the host's [resource policy](../../../../docs/RESOURCES.en.md) keeps Blender off the GPU, the render uses Cycles on the CPU instead of EEVEE, within the policy's cores and threads. The motion is the same, but hair looks darker with stronger shadows, so do not mix shots from both kinds of host. With 8 threads on a server, a six-second preview took about 2.5 minutes and the video about 15.

| Option | Meaning |
| --- | --- |
| `--at-bone head` | The hair mesh is stored relative to this bone. Omit it when hair and body already line up |
| `--offset X Y Z` | Extra placement in Blender Z-up metres |
| `--front-axis` | Facing direction in Blender axes; default `NEG_Y` |
| `--lower-arms LEFT RIGHT` | Upper-arm bones to lower on a T-posed body |
| `--hide PREFIX...` | Body objects to leave out, such as bare feet under shoes |
| `--wind-from`, `--strength`, `--seconds` | Default `front-right`, `1.0`, `8`. The shot goes from breeze to gust to calm |
| `--size`, `--views`, `--samples` | Default 720 pixels per view, front and back, 64 samples (16 denoised samples on the CPU) |

Example for easy-rpg character C, whose hair files are relative to the head bone:

```sh
... hair.py wind fairy-doll-c-ponytail.glb --body doll-body.glb --out OUT --at-bone head --hide Doll_Feet --lower-arms upperarm.l upperarm.r --preview
```

What to tell the user:

- The motion comes from a small simulation in this repository, not from AnyHair's physics. It is pre-rendered video, not something a game can play in real time.
- Strand colour comes from the hair texture. Strands are thickened on oversized heads, and skin under the hair is tinted so the crown does not flash.
- Many strands start near the crown, so a strong gust can lift the whole fringe and bare the forehead. A gentler wind from behind (`--wind-from back --strength 0.6`) keeps the fringe down but pushes it over the eyes.
- The body stands still; only the hair moves.

# Making human motion

[한국어](MOTION.md) | **English**

There is one goal: **the requested motion reads on this character with the intended poses, paths and rhythm, and plays without problems where it will be used.** Which tools to use, and in which order, is not prescribed. The working model chooses from the request and its own abilities, and may switch or combine approaches along the way.

Only three rules are fixed.

- **A method the user names is used.** “With GEM-X”, “with Kimodo”, “follow this video” or “make it by hand in Blender” is enough. If that method falls short of the goal, show the result and say what else could work instead of quietly switching. “Use GEM-X where it helps” is a preference, not an order: it is considered first for each motion, and another method is used where it does not fit.
- Local inference runs through [comfy-bridge](CHARACTERS.en.md#inference-runs-in-comfy-bridge).
- Paid Tripo is used only when the user names it.

## Available starting points

| Starting point | Input | What to know |
| --- | --- | --- |
| **GEM-X** | A video of one person | Takes the order and timing straight from the video, which pins down a motion more exactly than words. With a video at hand, or one that can be made, it usually beats Kimodo. Hidden limbs, fingers and hands holding tools are unreliable. |
| **Kimodo** | Text | Makes 1–10 seconds of motion without a video. Suits drafts of common motions. |
| **Transition** | Two job IDs from the rows above | Joins two motions. Write `transition` in the request. |
| **The agent's own work** | Its understanding of a video or images, existing clips | It can build the motion from scratch after watching a video, or change a result from above. Non-human bodies, exaggerated motion and tool use may be better served this way. |

GEM-X and Kimodo only produce a draft automatically. Looking, judging and correcting is the working model's part, and it may discard a draft when making the motion itself is better.

### When a new video is made

Ask for **a video of that character performing the motion**. Giving a render or the concept art of the character as the first image yields motion that fits its body and clothes, so less changes in the transfer. State in the video request:

- the motion this character performs, with its start and end pose
- a fixed camera, one continuous shot, and the whole body in frame from head to feet
- a plain background with only this character in the picture

Make the video with `hub-videogen`; [video generation](MOTION_REFERENCES.en.md#video-generation) covers the tool and its cost rules. To learn the order and times of events in a video, hand the [video analysis](MOTION_REFERENCES.en.md#video-analysis) to `hub-video-understanding`.

## Transfer to the rig

`motion` puts motion from any of these starting points on an already rigged character **as a new clip**. Existing clips stay. The target is a completed revision with one humanoid rig and weights on every vertex. Without a rig, start with [rigging](CHARACTERS.en.md#rigging).

```json
{
  "asset_id": "my-character",
  "revision": "EXACT_RIGGED_REVISION",
  "clip_name": "hammer_swing",
  "video": "/absolute/path/hammer.mp4",
  "bone_map": {
    "Hips": "pelvis", "Chest": "chest", "Head": "head",
    "LeftArm": "left_upper_arm", "LeftForeArm": "left_forearm", "LeftHand": "left_hand",
    "RightArm": "right_upper_arm", "RightForeArm": "right_forearm", "RightHand": "right_hand",
    "LeftLeg": "left_thigh", "LeftShin": "left_shin", "LeftFoot": "left_foot",
    "RightLeg": "right_thigh", "RightShin": "right_shin", "RightFoot": "right_foot"
  }
}
```

```sh
uv run --no-sync python -m asset_auto.cli motion-plan .work/motion.json
uv run --no-sync python -m asset_auto.cli motion .work/motion.json --async
uv run --no-sync python -m asset_auto.cli job JOB_ID
```

`motion-plan` checks the rig, bone map and clip name without submitting anything. The MCP names are `motion_plan`, `apply_motion` and `resume_motion`.

Give **exactly one** of `video`, `prompt`, `transition` or `job_id`. `job_id` is a finished `gemx`, `kimodo` or `transition` job and does not run inference again. Use it also to transfer the same motion with other settings.

These job IDs belong to comfy-bridge. A revision made from a motion has it as `request_id` in its `comfy-bridge.json`. It is not this runtime's own job number, which `job JOB_ID` queries.

```json
"transition": {"from_job": "BRIDGE_ID_1", "to_job": "BRIDGE_ID_2", "engine": "kimodo", "seconds": 0.8}
```

`engine` is `kimodo` or `motionbricks`. `end_frame` and `start_frame` say where to leave the first motion and enter the second, and `placement` is `align` or `world`. `seconds` and `prompt` apply to `kimodo` only. Values left out follow the bridge's defaults.

| Field | Meaning |
| --- | --- |
| `bone_map` | SOMA joint name → actual bone name of this rig. The 15 above are required; spine, neck, shoulder and toe bones can be added. Decide from the bone positions and hierarchy in `inspect`, never from numbers in names. Every mapped joint must follow the rig's parent order. |
| `camera` | Video only. `static` (default) for a fixed camera, `background` for a moving one |
| `duration_seconds`, `seed`, `diffusion_steps` | Text only. Unset means the bridge default |
| `forward_axis` | Direction the model faces, in Blender Z-up. Default `-y` |
| `start_heading_degrees` | Where the hips point in the first frame. Default `0` (straight ahead); `null` keeps the source angle |
| `keep_posture` | Default `true`: keeps the character's own back, neck, head and foot posture, so a hunched character is not straightened. `false` follows the source person's posture |
| `in_place` | `true` removes horizontal travel. It does not turn the motion into a loop |

Travel is scaled by leg length, and ankle and hip height are corrected for this character; the amounts are in `retarget-map.json`. A bone mapped as `Hips` that is connected to its parent cannot be moved and is refused; disconnect it in Blender. Fingers, tool contact, intersections, foot sliding and loops are not solved. Look at the result and correct it.

## Check and correct

- Compare with the expression you set out to keep. With a reference video, view the same moments side by side and look at the final GLB from several angles. See [comparing reference and final motion](MOTION_REFERENCES.en.md#compare-reference-and-final-motion) and [staged diagnosis](QUALITY.en.md#staged-rig-and-motion-diagnosis).
- The automatic previews are an overview from one angle and are not enough to approve a motion.
- How to correct it is open. This project offers [`blender-edit` and `merge-animations`](BLENDER.en.md), another transfer with other settings, or another starting point. A corrected clip becomes a new revision and the other clips are preserved.
- Finish [each clip on its own](QUALITY.en.md#complete-each-requested-clip) and deliver several motions in one GLB.

## Interruption and recovery

```sh
uv run --no-sync python -m asset_auto.cli resume-motion ASSET_ID CHILD_REVISION --async
```

After an interruption, resume the recorded child revision instead of submitting again. A sent job is queried by its saved ID, and received motion files and Blender results are reused after a hash check. The request is in `motion-request.json`, the received motion in `motion-inference.json`, and the mapping and corrections in `retarget-map.json`.

## What was checked

2026-12-27, comfy-bridge 1.13.0, one hunched goblin rigged by SkinTokens.

- **GEM-X:** A clip made from a video of a person hammering matched the video's order and timing. The first version straightened the back, bowed the head and sank the feet by up to 7.4 cm. With `keep_posture` and the ankle and hip height corrections the posture stayed and the feet kept within 1.5 cm of the floor. At the moment of the strike the fingers of the right hand still go 13–16 cm below the floor; fingers are not transferred and need a manual fix.
- **Kimodo:** A clip was made from a waving prompt. The feet stayed within 0.4 cm of the floor.
- **Transition:** `transition` in a request joined the two motions above into one clip. Only the run was checked, not how the join looks.
- **Not checked:** the full path of generating a video of the character itself and giving it to GEM-X, playback in a game engine, and other body shapes.

`scripts/smoke_motion.py` tests transfer and clip preservation in real Blender with synthetic data. It does not test inference quality.

Kimodo and GEM-X code and weights have their own licenses. Sources disagree about commercial use of the GEM-X weights, so check the official model card before commercial use.

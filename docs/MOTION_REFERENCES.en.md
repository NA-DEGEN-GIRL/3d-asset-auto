# Designing motion with images and generated video

[한국어](MOTION_REFERENCES.md) | **English**

For complex or creative animation, choose image and temporal references during initial design. Image tools such as ImageGen clarify key poses and appearance; existing motion, recorded footage or generated video can clarify transitions, rhythm and contact events. Do not reserve video for repeated failures. Reuse sufficient inspected material; new images and videos are not mandatory for every motion.

This guide connects reference work to LLM-directed Blender authoring. The runtime does not extract skeletons automatically from video or accept video as Kimodo input. Default TRELLIS.2 mesh generation and explicit Kimodo/Tripo selection remain unchanged.

## Turn references into actual edits

1. **Define the expression to retain per clip.** Alongside playback, travel and contact conditions, select observable targets from the motion's defining extreme poses/silhouettes, important part trajectories, torso/limb or connected-part lead and follow, and acceleration/deceleration. Preparation/action/recovery labels alone are insufficient. Preserve the amplitude and rhythm of broad gestures and the restraint of subtle idle motion; do not enlarge every clip.
2. **Prepare a consistent source image.** Reuse supplied material, inspected pose images or a render of the actual target model. When new poses lack sufficient references, create per-clip material with ImageGen or another available image tool during initial design. Show necessary limbs/equipment and room for movement; inspect source defects first.
3. **Use video for relevant temporal questions.** Generate one clip or connected interval with a fixed camera, readable background and continuous action at the intended speed. If dividing a clip into intervals, identify shared events and inspect boundaries. Do not blindly apply a video skill's cinematic camera/cut defaults to motion studies.
4. **Separate accepted and rejected observations.** Inspect progression and neighboring event frames with timestamps. Look for side swaps, disappearance/duplication, shape drift, occluded contacts, cropped equipment and excessive holds. Distinguish intended exaggeration from shape errors, impossible poses and unknown depth; record exclusions and reasons. Check actual periods and multiple-cycle boundaries for loops. Smooth video alone cannot approve physics, grips or looping.
5. **Implement the adopted expression in Blender.** Interpret it for target proportions, equipment and gameplay purpose, but test target poses and paths on the actual rig and use [staged diagnosis](QUALITY.en.md#staged-rig-and-motion-diagnosis) to locate differences. Choose timing-only edits when the request is limited to timing or the adopted poses/trajectories are already satisfied; do not relabel missing required expression as a completed timing study. Record the actual edit scope and keep skeleton, equipment, contact constraints, corrective morphs and usage-event times coordinated.

Depth and opposite sides unseen in a video remain unverified. Separately generated front/side videos are not necessarily the same 3D action. Review the final model's [matching critical states from multiple directions](QUALITY.en.md#staged-rig-and-motion-diagnosis), transitions and playback. Generated reference appearance is not delivery evidence.

## Compare reference and final motion

Select events that reveal the adopted expression and **compare the reference beside final-GLB renders**. Choose relevant moments such as preparation, maximum extension, impact/release and recovery, plus trajectories between them. Match viewing direction and subject size in the frame where possible; do not choose cameras or frames that hide differences. Leave comparisons obscured by camera motion, perspective or occlusion unresolved, and inspect depth/penetration from complementary target-model angles.

Record event correspondence between reference and target times. If duration or speed changes, state the intended time mapping and remaining differences; normalized progress alone is insufficient. Compare transitions, speed and rhythm using playback or render sequences that preserve original timing, keeping each interval's actual duration visible even when aligning events. Record achieved expression and observed gaps, then use [repair, regression review and stopping conditions](QUALITY.en.md#repair-and-stopping-conditions).

## Video generation

This is the **only place that selects a video tool**, shared by motion references in `3d-assets` and effect references in `game-vfx`. The already registered `llm-router` MCP runs the request; this runtime carries no video-generation code or MCP of its own. It is not a required dependency.

| Order | Tool | When |
| --- | --- | --- |
| Default | `llm_muse_video` (Muse Video 2) | Every request that names no tool |
| Fallback | `llm_grok_video` (Grok Imagine) | Once, when Muse is unavailable or is **confirmed** to have failed without a clip |
| Named | The tool the user named | Use only that tool; on failure report it instead of switching |

- Choose **one unique `idempotencyKey` per request** and record it with the task before calling. A fallback uses a new key.
- **A timeout, lost connection, `running` or `unknown` is not a failure.** Look up the same key with `llm_video_status`. Requesting again or falling back on an uncertain outcome can pay twice.
- Confirmed failures that allow the fallback are a missing tool, CLI, login or access, `failed_not_submitted`, or an explicit refusal by the provider. An unsatisfying clip is not a fallback case; decide whether to revise the prompt for another take within the authorized count.
- Both tools use subscription allowance or paid billing and send the input images to their vendor. Honor no-upload and cost limits. Do not reconfirm the same authorized scope each time.
- **Set opening, intermediate and closing frames (Muse):** list the frame images in `referenceImages` in order, with roles such as `Opening frame`, `State at about 5 seconds` and `Last frame`. Put the times and the motion between them in the prompt too: `Open directly on @Image1 … reaching the state in @Image2 around 5 seconds … ending on @Image3`. This follows [Meta's prompting guide](https://dev.meta.ai/docs/skills/muse-video-2-guide.md), which treats states and times as guidance, not exact constraints. Keep aspect ratio, camera and background consistent across the images, then check the frames at those moments and look for an unwanted cut into the ending.
- The Grok tool has dedicated `firstFramePath`, `lastFramePath` and `keyframes` inputs. That alone does not select Grok. If a Muse result misses a required frame, propose it to the user as an alternative. Their accuracy has not been compared here.
- Pass images as **absolute paths on the machine running the MCP server**, each with a role. In prompts Muse counts from `@Image1` and Grok from `<IMAGE_0>`; rewrite the tags when the tool changes. Check the current tool schema for durations and shapes.
- For motion studies ask for a fixed camera, a readable background and one continuous shot.

If the session has no `llm-router`, say so and continue with existing material, or check whether an installed CLI exposes a video tool and apply the same rules. Do not install or register an MCP server unasked.

## Preserve outputs and inspect frames

`ok: true` from `llm_video_status` only means the lookup worked. Use a clip only when `success: true` and `status: "completed"` accompany a `videoPath`. The router deletes files after its retention period, so **copy the clip into local work**, verify that it decodes, and keep its SHA256, source image/prompt, the tool used, `nonce` and `idempotencyKey`. Do not regenerate a completed video because a later metadata write failed.

When available, FFprobe/FFmpeg can read actual duration, frame rate and timestamps and extract review frames. These examples read an existing video; prepare the output directory first.

```sh
ffprobe -v error -select_streams v:0 -show_streams -show_format -show_frames -show_entries "frame=best_effort_timestamp_time:stream=width,height,avg_frame_rate,nb_frames:format=duration" -of json reference.mp4
ffmpeg -hide_banner -loglevel error -n -i reference.mp4 -an -fps_mode passthrough frames/%04d.png
```

Map PNG order to source timestamps. Inspect original neighboring frames around contacts, releases or fast changes that a sparse overview may miss. Panel counts or frame numbers do not define equal motion phases or playback speed. If playback was not observed, report ordered-frame inspection separately.

Record accepted/rejected intervals and reasons, source-to-target time mapping, actual edit scope and unknowns. After clip edits/additions, use [preservation comparison](BLENDER.en.md#editing-one-clip-and-comparing-preservation). When re-export changes other data, consider merging only compatible new clips into the original base model. Videos, frames, raw logs and character files stay local by default.

## Recorded scope

On 2026-12-21 `llm_muse_video` completed requests with a reference image on this repository's Windows host in about 80–120 seconds each. The one inspected clip was 960×720 at 24 FPS for 4 seconds. Two clips told to use the image as the starting view opened on nearly the same pose and framing; one whose prompt described a new backdrop changed the background and shadow. This does not verify content quality or the Grok fallback.

On 2026-09-15, Windows Grok Build 1.0.30 completed one headless `image_to_video` call using an actual character render for an archery reference. The request was six seconds; the result was 24 FPS, 145 frames and approximately 6.04 seconds. These observations are not output guarantees for every version.

Frame inspection supported using the aim/release/follow-through sequence, while cropped bow tips and fine shape drift ruled out treating it as an exact geometry/grip reference. A four-second clip adjusted the existing poses' aim/follow-through timing in Blender; the final GLB retained identical original data for all 24 earlier clips and the model.

Multiview, closeup and ordered-frame inspection of the exported result revealed a contact gap caused by a clamped morph range during export. Preserving the original used range, exporting again and rechecking under the same conditions resolved that defect. This frame review is distinct from directly observing continuous playback. It is one timing study, not a success-rate test across difficult actions, motion-capture accuracy evidence, proof of physical validity for all contacts or a quality comparison with other tools. It also does not establish reproduction of the reference's defining poses, trajectories or dynamism; those require the expression comparison above. Local edits did not require a new video for each correction.

# Designing motion with images and generated video

[한국어](MOTION_REFERENCES.md) | **English**

For complex or creative animation, choose image and temporal references during initial design. Images clarify key poses and appearance; existing motion, recorded footage or generated video can clarify transitions, rhythm and contact events. Do not reserve video for repeated failures. Reuse sufficient inspected material; new images and videos are not mandatory for every motion.

This guide covers collecting references and comparing them with the final motion. Extracting a 3D motion draft from a video (GEM-X) and the command that puts it on a rig are in [making human motion](MOTION.en.md). Building the motion yourself after watching the video, or starting from a draft, is a free choice.

## Skills that handle images and video

`3d-assets` and `game-vfx` hand image and video work to the **skills of [AI Account Hub](https://github.com/NA-DEGEN-GIRL/ai-account-hub)**.

| Work | Skill | What to specify from here |
| --- | --- | --- |
| Create or edit modelling, pose and effect reference images, and textures | `hub-imagegen` | Use, framing and background; for edits, what must stay unchanged |
| Generate motion and effect reference video | `hub-videogen` | The shot conditions under [video generation](#video-generation) |
| Analyze footage and understand motion | `hub-video-understanding` | The question and time window, see [video analysis](#video-analysis) |

Follow each skill for tool, account and model choice, input limits, job keys, status checks and recovery; do not copy its rules here. The skill also decides between a matching tool of the current session and the Hub MCP. Input images and video are sent to the provider, so pass on any no-upload and cost limits. This runtime carries no image or video generation code or MCP of its own, and these skills are not required dependencies.

If a skill is not installed but the Account Hub MCP is connected, read the same instructions from the `account-hub://skills/SKILL_NAME/SKILL.md` resource. If neither is present, the session's own built-in tool for that work may be used under that tool's instructions. If no route is available, say so and continue with supplied material. Do not work around it with another router or CLI, or install or register an MCP server unasked.

## Turn references into actual edits

1. **Define the expression to retain per clip.** Alongside playback, travel and contact conditions, select observable targets from the motion's defining extreme poses/silhouettes, important part trajectories, torso/limb or connected-part lead and follow, and acceleration/deceleration. Preparation/action/recovery labels alone are insufficient. Preserve the amplitude and rhythm of broad gestures and the restraint of subtle idle motion; do not enlarge every clip.
2. **Prepare a consistent source image.** Reuse supplied material, inspected pose images or a render of the actual target model. When new poses lack sufficient references, create per-clip material with `hub-imagegen` during initial design. Show necessary limbs/equipment and room for movement; inspect source defects first.
3. **Use video for relevant temporal questions.** Generate one clip or connected interval with a fixed camera, readable background and continuous action at the intended speed. If dividing a clip into intervals, identify shared events and inspect boundaries. Do not blindly apply a video skill's cinematic camera/cut defaults to motion studies.
4. **Separate accepted and rejected observations.** Inspect progression and neighboring event frames with timestamps. Look for side swaps, disappearance/duplication, shape drift, occluded contacts, cropped equipment and excessive holds. Distinguish intended exaggeration from shape errors, impossible poses and unknown depth; record exclusions and reasons. Check actual periods and multiple-cycle boundaries for loops. Smooth video alone cannot approve physics, grips or looping.
5. **Implement the adopted expression on the actual rig.** Interpret it for target proportions, equipment and gameplay purpose, but test target poses and paths on the actual rig and use [staged diagnosis](QUALITY.en.md#staged-rig-and-motion-diagnosis) to locate differences. Choose timing-only edits when the request is limited to timing or the adopted poses/trajectories are already satisfied; do not relabel missing required expression as a completed timing study. Record the actual edit scope and keep skeleton, equipment, contact constraints, corrective morphs and usage-event times coordinated.

Depth and opposite sides unseen in a video remain unverified. Separately generated front/side videos are not necessarily the same 3D action. Review the final model's [matching critical states from multiple directions](QUALITY.en.md#staged-rig-and-motion-diagnosis), transitions and playback. Generated reference appearance is not delivery evidence.

## Compare reference and final motion

Select events that reveal the adopted expression and **compare the reference beside final-GLB renders**. Choose relevant moments such as preparation, maximum extension, impact/release and recovery, plus trajectories between them. Match viewing direction and subject size in the frame where possible; do not choose cameras or frames that hide differences. Leave comparisons obscured by camera motion, perspective or occlusion unresolved, and inspect depth/penetration from complementary target-model angles.

Record event correspondence between reference and target times. If duration or speed changes, state the intended time mapping and remaining differences; normalized progress alone is insufficient. Compare transitions, speed and rhythm using playback or render sequences that preserve original timing, keeping each interval's actual duration visible even when aligning events. Record achieved expression and observed gaps, then use [repair, regression review and stopping conditions](QUALITY.en.md#repair-and-stopping-conditions).

## Video generation

Add the following to a `hub-videogen` request.

- **The target character:** give a render or the concept art of the character that will perform the motion as the first image, and say that this character performs it. The movement then fits its body and clothes, so less changes in the transfer. A video of a person works too.
- **Shots for motion studies:** ask in the prompt for a fixed camera, one subject in the picture, the whole body in frame from head to feet, a readable background and one continuous shot. Set the duration and aspect ratio to suit the motion and source image instead of relying on defaults. For motion shorter than the automatic route's minimum, request that minimum and state when the action starts and ends.
- **Frame images:** when using several, keep their aspect ratio, camera and background consistent. Requested states and times are not exact locks, so check the frames at those moments and look for an unwanted cut into the ending.
- **Cost and uploads:** requests use subscription allowance or paid billing and send the input images to the provider. Honor no-upload and cost limits, and do not reconfirm the same authorized scope. A new take because the clip is unsatisfying also stays within the authorized count.

If the user names a video tool the skill does not cover, use only that tool and report a failure instead of switching. Without the skill, too, never resubmit after a timeout or unclear result; check the original job.

## Video analysis

When you need to know **what happens when** in supplied or generated footage, use `hub-video-understanding`: the order of events, when a foot lands and lifts, the length of a cycle, an unwanted cut. Use it on your own result too, see [checking finished motion](#check-finished-motion-as-video).

- **Ask a narrow question.** Name the events of this clip, the time window and the comparison criteria instead of asking for a general summary.
- **Answers rest on sampled frames.** Times are approximate and brief events can be missed. For contact moments, pose comparison or penetration, look at the original frames yourself as described below. Through the Hub you receive a written answer with evidence times, not the frames.
- **Not its job:** [GEM-X](MOTION.en.md) extracts 3D motion from a video, and FFprobe reads plain duration or frame rate. An analysis answer does not replace the [multi-angle review](QUALITY.en.md#staged-rig-and-motion-diagnosis) of the final GLB.

### Check finished motion as video

Stills easily miss a peak that comes too early, a hitch or an odd speed. **When flow or timing matters, turn the final clip or effect into a video and check that.** Watch it yourself if the session can view playback; otherwise hand it to `hub-video-understanding`. Send only material that may be uploaded.

1. Fix the defects visible in stills first. Then record the final GLB or the effect in the game from start to end at **real speed, a constant frame rate and the normal game camera**. Join at least two cycles of a loop.
2. If there is a reference video, join both side by side into one clip that starts at a shared event, and ask for a comparison. If you give two files instead, state at which second the same event falls in each.
3. Write what you need as questions answered with a time, such as “at what second is the third hit brightest”, “is there a stretch where the foot slides on the floor” or “does the fire cut off suddenly before it fades”.
4. For fast motion, ask for the full frame rate in short windows of at most 10 frames. If an event shorter than 0.2 seconds still stays unclear, add a separate slowed copy of just that stretch and state the factor. Do not judge the feel at real speed from this copy.
5. Look at the original frames at the times in the answer, repair what you confirm, and check again under the same conditions.

For a result with sound, put the sound in the video and ask for the audio to be analyzed as well: it helps find where picture and sound drift apart, or stray speech and noise. The answer is another model's observation: it tells you where to look again and is not an approval. If the analysis fails, use matched frames and sound measurements instead, and report that the video check did not take place. Judge penetration and contact from stills at several angles, and the final feel from the user's playback.

## Preserve outputs and inspect frames

Use an image or clip only when it meets the skill's completion conditions. The Hub deletes files after its retention period, so **copy the file into local work**, verify that it decodes, and keep its SHA256, source image/prompt, the tool and route used, and the job key. Record the key before submitting, or the returned job ID when a built-in tool has no key. Do not regenerate a completed video because a later metadata write failed.

When available, FFprobe/FFmpeg can read actual duration, frame rate and timestamps and extract review frames. These examples read an existing video; prepare the output directory first.

```sh
ffprobe -v error -select_streams v:0 -show_streams -show_format -show_frames -show_entries "frame=best_effort_timestamp_time:stream=width,height,avg_frame_rate,nb_frames:format=duration" -of json reference.mp4
ffmpeg -hide_banner -loglevel error -n -i reference.mp4 -an -fps_mode passthrough frames/%04d.png
```

Map PNG order to source timestamps. Inspect original neighboring frames around contacts, releases or fast changes that a sparse overview may miss. Panel counts or frame numbers do not define equal motion phases or playback speed. If playback was not observed, report ordered-frame inspection separately.

Record accepted/rejected intervals and reasons, source-to-target time mapping, actual edit scope and unknowns. After clip edits/additions, use [preservation comparison](BLENDER.en.md#editing-one-clip-and-comparing-preservation). When re-export changes other data, consider merging only compatible new clips into the original base model. Videos, frames, raw logs and character files stay local by default.

## Recorded scope

On 2026-12-25, on this repository's Windows host, one `video_generate` request to Account Hub 0.13.0 used a character render as the opening image for a 4-second 1:1 hop. Automatic selection used Muse, which finished in about 90 seconds; the result was 720×720 at 24 FPS with 96 frames. The first frame closely matched the opening image, and the extracted frames showed crouch, takeoff, peak, landing and recovery in order without a cut. They also showed an unrequested floor shadow, a body twist and a long crouch hold. The switch to Grok and multiple frame images were not tested.

On 2026-12-21 `llm_muse_video`, from the `llm-router` used at the time, completed requests with a reference image on the same host in about 80–120 seconds each. The one inspected clip was 960×720 at 24 FPS for 4 seconds. Two clips told to use the image as the starting view opened on nearly the same pose and framing; one whose prompt described a new backdrop changed the background and shadow. This does not verify content quality or the Grok fallback.

On 2026-09-15, Windows Grok Build 1.0.30 completed one headless `image_to_video` call using an actual character render for an archery reference. The request was six seconds; the result was 24 FPS, 145 frames and approximately 6.04 seconds. These observations are not output guarantees for every version.

Frame inspection supported using the aim/release/follow-through sequence, while cropped bow tips and fine shape drift ruled out treating it as an exact geometry/grip reference. A four-second clip adjusted the existing poses' aim/follow-through timing in Blender; the final GLB retained identical original data for all 24 earlier clips and the model.

Multiview, closeup and ordered-frame inspection of the exported result revealed a contact gap caused by a clamped morph range during export. Preserving the original used range, exporting again and rechecking under the same conditions resolved that defect. This frame review is distinct from directly observing continuous playback. It is one timing study, not a success-rate test across difficult actions, motion-capture accuracy evidence, proof of physical validity for all contacts or a quality comparison with other tools. It also does not establish reproduction of the reference's defining poses, trajectories or dynamism; those require the expression comparison above. Local edits did not require a new video for each correction.

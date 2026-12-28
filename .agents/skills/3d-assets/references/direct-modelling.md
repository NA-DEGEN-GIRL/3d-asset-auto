# Direct modelling (only on request)

Build a new model from nothing with a Blender script, compare it with the reference through the same camera, fix the largest differences and repeat. Use this only when the user says to build it directly ("직접 만들어라", "model it by hand"), or rules out generation for a form that no [coded way](code-built.md) fits. A failed or poor generation, a missing gateway or a part that must move does not select it: generated models can be cut, rigged and edited afterwards. Neither does a form that a picture or numbers already hold: that part is [made by code](code-built.md), without rounds and without being asked for.

The same loop can also start from a finished model and repair its weak parts: [refine a generated model](#refine-a-generated-model).

## Does it suit the subject

| Subject | Advice |
| --- | --- |
| Gates, machines, furniture, weapons, buildings; anything with clear parts | Best fit. Parts are separate and closed, and `params.json` can change dimensions |
| Characters | Possible with a strong model at high effort |
| A good generated model with a few weak parts | Refine that model instead of building a new one |
| Furry animals | Recommend generation first. When the user still wants it built, also inspect the fur in a real-time renderer: layered cut-out cards sort and shade differently there than in the Cycles comparison |

## Choose the number of rounds

One round is one successful build with its comparison pictures. Failed builds do not count.

| The user says | `--rounds` | Judged by | Ends when |
| --- | --- | --- | --- |
| nothing | leave out (6) | a separate judge; you only when there is none | the model is good enough, all picture criteria are met, or 6 rounds are used |
| a number | that number | the same | the same, with that limit |
| no limit, or "until it is right" | `unlimited` with one `--criterion` per condition | a separate judge, every round | one round meets every criterion, or six rounds in a row bring no visible gain |

- The number is a limit, not a target. In every round after the shape rounds the judge also separates `faults`, which any viewer would see, from mere `differences`, and says `enough` when no fault is left. Then, or with every picture criterion met, `status` says `finish`: stop there and leave the remaining rounds unused. Otherwise repair the `faults` first. `--all-rounds` uses every round when the user wants exactly that many. If the user gave criteria for the eyes, those decide instead.
- `--hours H` also ends any run: no round starts later than that after `start`, pauses included. Use it when the user names a time or budget.
- Take criteria from the user. If they gave none for an unlimited run, write three to six from the request and tell them before starting.
- After three rounds without a visible gain, rebuild the weakest part in a different way instead of adjusting it again.
- When the tool refuses a further round, finish the best one and name the unmet criteria. Do not raise `rounds` or `hours` in `direct.json` yourself; do it when the user asks for more. Earlier rounds stay.
- In the test below a round took roughly 15–25 minutes, including waiting for other builds, and the equivalent of 1–2 US dollars of model tokens. Mention that when the user chooses many rounds or no limit.

### Criteria

Each criterion is one of two kinds; `start` prints which.

- **Measured:** `METRIC <= NUMBER` (also `>=`, `<`, `>`, `=`), decided by the tool from the exported GLB. Metrics: `triangles`, `open_edges`, `materials`, `images`, `image_px` (largest side), `width`, `depth`, `height`, `lowest_z` in metres, and `landmark_px` (worst landmark, as the judge read it). `triangles`, `open_edges` and `landmark_px` also take a part or landmark: `open_edges:body = 0`, `landmark_px:nose tip <= 10`. `--triangles 45000` is short for `triangles <= 45000`.
- **Judged from the pictures:** any other sentence. It must be decidable by looking: "the leaf swings 75 degrees without touching the pillar", "the muzzle is narrower than the cheeks from the front". Not "looks good".

Numbers alone never end a run early, because they say nothing about the likeness; the judge's `enough` or a criterion for the eyes must come with them.

### The separate judge

Whoever wrote the script tends to pass their own work: in one test the builder called all 48 of its rounds a gain. Each round folder therefore holds `review.md`: the pictures, the criteria, the landmarks and the answer format, without the script or its history.

- Give its path to an agent that has not seen this conversation and can open pictures, or to the user. A fresh one for every round is best. Tell it to answer only with the JSON.
- Save the answer and record it with `judge DIR rNN --review answer.json`. The judge also reads where each landmark really is, and `status` turns that into offsets.
- Choose a judge with good eyes. On one gridded picture Gemini 4 Neon read ten points within a few pixels; DeepSeek V4.1 Flash was up to 47 off.
- Do not add your own opinion to the request, and do not ask again until the answer suits you; contest a wrong verdict in the next round's pictures.
- Use judges the session already offers, and do not send the pictures to an outside service the user has not agreed to. If there is none, judge a limited run yourself with `--note`, compare especially with the best earlier round, and say so in the report. An unlimited run needs one: agree on a number of rounds instead.

## Run it

The tool is in [`scripts/direct/`](../scripts/direct/). It uses the installed Blender under the host's [resource policy](../../../../docs/RESOURCES.en.md), renders on the CPU, needs no extra installation, and runs on the host that has the files. Run it from the runtime root and keep the work folder under `.work/`.

```sh
TOOL=.agents/skills/3d-assets/scripts/direct/direct.py
uv run --no-sync python $TOOL start .work/direct/gate --height 2.6 --reference /abs/gate.png --triangles 45000 \
  --criterion "The skull in the ring reads as a skull"
uv run --no-sync python $TOOL grid .work/direct/gate
uv run --no-sync python $TOOL camera .work/direct/gate points.json
uv run --no-sync python $TOOL round .work/direct/gate
uv run --no-sync python $TOOL judge .work/direct/gate r01 --review answer.json
uv run --no-sync python $TOOL status .work/direct/gate
uv run --no-sync python $TOOL finish .work/direct/gate r05
```

1. **Prepare.** Use the supplied reference or make one with `hub-imagegen`. Study enlarged cut-outs until you can describe the depth, not only the outline. `grid` draws the reference, and every crop you have set, under a grid numbered in its pixels; read coordinates there instead of estimating them. `start` also works without a reference; then there is nothing to match, so write criteria.
2. **Match the camera.** Write `points.json` with at least six recognisable points spread over height, width and depth: `[{"name": "left cap", "at": [-1.4, 0, 2.6], "pixel": [112, 14]}]`, `at` in metres as you plan to build it, `pixel` from the top left. The command prints how far off each point is. One bad point means a wrong pixel or position; many mean wrong proportions.
3. **Set the views** in `direct.json`:
   - `crops`: `{"face": [x0, y0, x1, y1]}` in reference pixels, for the parts that decide the likeness.
   - `landmarks`: `{"nose tip": [238, 306], "left mouth corner": [201, 335]}`, five to ten points that carry the likeness, such as eye corners, nose tip, mouth corners, chin, joints or cap tips. Set the crops first, run `grid` again and read the points from the close-ups.
   - `moving`: `{"object": "gate_leaf", "axis": "Z", "degrees": -75}` when a part turns.
   - Optional `views.json` beside it holds up to six extra pictures: `{"azimuth": 45, "elevation": 20, "target": [0, 0, 1.2], "width": 0.5}` or `{"crop": [x0, y0, x1, y1]}`.
4. **Write `build.py`**, called as `build.py -- params.json OUT`. It clears the scene, builds everything and writes `OUT/asset.glb` and `OUT/source.blend`. Metres, Z up, front towards -Y, lowest point at Z = 0. Read sizes from `params.json` and refuse impossible values. Printed lines starting with `LOG` come back.
5. **Form first.** The first two rounds (one in a run of three or four, none in a shorter one; `shape_rounds` in `direct.json`) are shape rounds: build every part, but no textures and no fur, and look at grey renders. They cannot end a run. Go on to surfaces earlier by lowering `shape_rounds` when the form is already right.
6. **Run a round, have it judged, and look yourself.** `round` prints what each picture shows. `details.png` puts the reference, the best earlier round, this round and its untextured form side by side, and `around.png` does the same for the sides, so check that an edit helped and that the front did not improve at the cost of the profile. In round 1 also check in `landmarks_1.png` that the green crosses sit where you meant. Hand `review.md` to the judge and record the answer; the next round is refused until then. The note names the largest differences, and `landmarks` tells how far each point is off and in which direction.
7. **Change one to three things**, the largest differences first: proportions, main forms, details, materials. Move a misplaced landmark by its offset. Note which parameter you changed and what should happen, and take the edit back when it did not. When a round is no gain, continue from the best one: its `build.py` and `params.json` are in its folder.
8. **Finish** the best round, which need not be the last. `finish` renders it at full quality into `final/` and prints an import spec.
9. **Register** it with `generate` and that spec so it becomes a reviewed revision. Keep the printed `triangle_budget`; the default could reduce the model. A static import drops parent links, so when several objects move together, animate them first and import with `asset_kind: "animated"`, or deliver `final/asset.glb` and `final/source.blend` as they are. Report it as scripted modelling, not as generation.

## Refine a generated model

Use it when the user wants a finished model improved in detail, for example after a generation: "다듬어 줘", "fix the face and the hands". Form and pose stay; weak parts are repaired or replaced. When the proportions or the pose are wrong, generate again with a better image instead. It takes several rounds, so for one simple change use an ordinary `edit` or `blender-edit`.

```sh
uv run --no-sync python $TOOL start .work/direct/goblin --height 1.45 --reference /abs/goblin.jpg --triangles 100000 \
  --base .assets/goblin/EXACT_REVISION/asset.glb
```

1. Set camera, crops and landmarks as above, with the model's own height. The first `round` renders the unchanged model as `r00` and does not use up a round. Have it judged too: the note is your list of repairs. Take the most visible ones first.
2. `build.py` is called as `build.py -- params.json OUT BASE` and always starts from that untouched base, never from an earlier round. `direct_kit.py` lies beside it; its first lines show the calls. There are no shape rounds.
3. **Broken or merged parts:** `kit.cut` removes what lies within reach of a point and closes the hole. Model the part again as its own object and place it with `kit.surface`, which finds the skin. Eyes, teeth, rings, buckles, coins and claws gain most, because generated ones are often melted into the body.
4. **Blurred or wrong surface:** `kit.unwrap` gives a region such as the head its own layout, `kit.texels` tells for every texel where it lies in space, and `kit.paint` writes the changed colour, roughness and fine relief. Keep the generated colour where it is good. Paint irises, lids and other small shapes with true outlines and soft edges; hard patches look worse than the blurred original.
5. **Faceted outline:** `kit.densify` only where the outline shows corners, such as nose, ears and fingers; it multiplies the triangles there by four. Unwrap first.
6. Compare every round with `r00`, and take back whatever got worse even if other parts improved. When no round is a gain, `r00` stays the result; report that.
7. For a library model `finish` prints a spec for `blender-edit` instead, so the result becomes a new revision of the same asset. Rigs and animations are lost, so refine before rigging.

## What works in Blender without a window

- Works: BMesh, bevelled curves, metaballs, the Skin modifier, Voxel Remesh to join solids into one skin, Subdivision, Displace, Shrinkwrap, Decimate, Smart UV Project, CPU baking and your own numpy brushes that move vertices with a falloff.
- Interactive sculpt brushes are refused, and the sculpt mesh filter crashed.
- Only image textures and plain values reach the GLB. Compute or bake procedural shaders into images, and do not bake scene lighting into colour. Do not project the reference picture onto the model.
- Hair particles and hair curves are not exported; make mesh cards or tufts. Passing texture alpha through a Math node set to Round exports a hard cut-out, which sorts more safely than smooth blending.
- `open_edges` counts holes after welding. Cards and inset eyes are open on purpose; stone and metal should be closed.

## Organic forms

For bodies, heads and limbs. Tried in Blender 4.5 without a window; the numbers come from one bent arm, one ball and one goblin body.

- **Loft, do not stack balls.** Sweep tilted oval sections along the trunk and each limb, with width and depth set separately, and place one wherever the outline changes: shoulder, elbow, fullest forearm, wrist. One section can then be corrected without moving the pose. Build the head from sections at brow, cheek and jaw, then add lids, lips, cheekbones and ear ridges as volumes of their own.
- **Join with Voxel Remesh**, voxel size well below the thinnest part and the narrowest gap that must survive; otherwise ear rims vanish and fingers fuse. Thickness stayed within 1 mm, but the seams stay visible, so smooth the joints. A numpy distance field with a smooth minimum blends more softly and thickened limbs by up to a fifth. Unwrap afterwards; the Remesh modifier drops the UVs.
- **Keep eyes, teeth, claws, gear and hair cards as separate objects**, outside the remesh.
- **Metaballs** only for a rough mass: they fell into separate pieces when sparse and grew up to 25% too thick when dense.
- **Displace** only for broad relief. Wrinkles on one ball needed 20,000 triangles; put fine wrinkles and pores into a normal map.
- **Geometry Nodes** only for many scales or spikes on a surface. Realise the instances and export with `export_apply=True`; without that option the spikes were missing from the GLB without a warning.
- **Retopology** only when the model will bend. `quadriflow_remesh` runs, but drops UVs, moved the surface by up to 22 mm in places and does not place edge loops at joints; check a bent pose.

## What was observed

2026-12-25, one gate, one fox and one goblin, six rounds each, compared with one TRELLIS.2 generation of each (the gate's was an older one from September). Two Claude judges scored rendered pictures without knowing the maker; mean out of 50. One run each and few judges, so treat it as a hint.

| | Claude Opus 5.6, high | GPT-6.3 Astra, high | Gemini 4 Neon, xhigh | TRELLIS.2 |
| --- | --- | --- | --- | --- |
| Gate | 38.5 | 37.5 | 31.5 | 15 |
| Fox | 34 | 36.5 | 16.5 | 28.5 |
| Goblin | 34.5 | 41 | 26.5 | 29 |

The builds took about 1.5–2.5 hours each while sharing one computer; the generations took 5–7 minutes of inference. The model that writes the script matters as much as the method. So does seeing the form: Voxel Remesh was used in the best and in the weakest goblin and fox, and two other models that reviewed these pictures independently also named judging and correcting shape, not technique, as the bottleneck. The shape rounds, landmarks and earlier-round comparison above were added for that reason.

2026-12-26, that addition tested with a weak local model (DeepSeek V4.1 Flash with pictures): the same goblin, six rounds, four runs with the guide before it and four after it. The outline fitted better in all four (overlap with the reference 71% against 64% on average), but two name-blind judges saw no better model (22 against 23 of 50, single runs from 15 to 27.5). Two reasons were visible: the scripts reported their own landmarks as the skin nearest to the planned point, so a small offset did not prove that the mouth or nose was there, and the builder called every one of its 48 rounds a gain. Since then a separate judge reads the landmarks from the picture and gives the verdict.

2026-12-27, the whole change (separate judge, landmarks from the picture, toolkit, refining a base) with Gemini 4 Neon, xhigh, the weakest hosted model above, on the same goblin: six rounds each, four name-blind judgements by two other models, mean of 50.

| Way | Runs | Mean |
| --- | --- | --- |
| Guide before the change | 24.5, 23.8, 18.0 | 22.1 |
| This guide | 28.5, 26.8, 23.0 | 26.1 |
| TRELLIS.2, unchanged | 39.0 | 39.0 |
| TRELLIS.2 refined with this guide | 44.0, 40.2 | 42.1 |

The ranges of the first two overlap, so three runs each show a tendency, not a proof. The new runs were ahead by 0.8 to 1 of 10 points at head, limbs, gear and surface, and by 0.6 in proportions. The separate judge refused 4 of 30 rounds and cost 50-60 minutes for six rounds, waiting for a free judge included, about as much as the building itself. All these runs used every round on purpose; the early finish was not part of the comparison. Compare scores only within one table: each panel uses its own scale.

The same day, the question that ends a run early was chosen on 18 stored models from these tests, each judged by Astra, Opus and Sonnet. A grade from 1 to 10 depended on who gave it: Opus never went above 6 in 38 cases, while Astra gave the gate an 8 from round 2. "Worth another round?" was always yes for Opus; "would a customer send it back?" passed almost everything. Separating faults from differences worked best: the finished gate and goblin passed with all three, generated models with holes or a melted surface with none, and the rest depended on how strict the judge was. The gate would have ended by round 3 of 6 (rounds 1, 3 and 6 were asked). Asked again through the tool, with landmarks and larger side views, Astra ended the run at the same goblin and Opus did not, naming a seam at the elbows. So a strict judge means more rounds, up to the limit. No model has been built from start to early finish with this question yet.

2026-12-27, sculpting test: the same goblin and fox built with Blender's own sculpt brushes in an open window, 1,200 to 19,500 strokes, exported at the same 60,000 triangles. Four name-blind judges, mean of 50, one run each.

| | Astra, script | Astra, sculpted | Opus, script | Opus, sculpted | TRELLIS.2 |
| --- | --- | --- | --- | --- | --- |
| Goblin | 41.5 | 36.0 | 33.2 | 28.0 | 30.8 |
| Fox | 41.4 | 24.8 | 37.0 | 23.1 | 29.1 |

All four judges put each model's script above its own sculpture. The sculptures had more muscles, tendons and folds, but nose and expression drifted away from the reference, and sculpted fur looked like clay beside fur made of strands. They took 40-141 minutes and the equivalent of 8-18 US dollars; the scripts had taken 57-141 minutes and 6-9 dollars. So sculpting is not a way of its own here; keep to scripted forms, and to strands or cards for fur.

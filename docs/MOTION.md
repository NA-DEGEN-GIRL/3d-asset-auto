# 사람 동작 만들기

**한국어** | [English](MOTION.en.md)

목표는 하나입니다. **요청한 동작이 이 캐릭터에서 의도한 자세·궤적·리듬으로 보이고, 쓸 곳에서 문제없이 재생되는 것.** 어떤 도구를 어떤 순서로 쓸지는 정해 두지 않습니다. 작업하는 모델이 요청과 자기 능력을 보고 고르고, 필요하면 중간에 바꾸거나 섞습니다.

지킬 것은 세 가지뿐입니다.

- **사용자가 방법을 정했으면 그대로 합니다.** “GEM-X로”, “Kimodo로”, “이 영상대로”, “Blender에서 직접 만들어 줘”처럼 말하면 됩니다. 그 방법으로 목표에 못 미치면 다른 방법으로 몰래 바꾸지 않고, 결과를 보여 주며 대안을 말합니다. “필요하면 GEM-X를 적극 활용해”는 지정이 아니라 선호입니다. 동작마다 먼저 고려하되, 맞지 않으면 다른 방법을 씁니다.
- 로컬 추론은 [comfy-bridge](CHARACTERS.md#추론은-comfy-bridge가-합니다)로 합니다.
- 유료 Tripo는 사용자가 지정했을 때만 씁니다.

## 쓸 수 있는 출발점

| 출발점 | 넣는 것 | 알아 둘 점 |
| --- | --- | --- |
| **GEM-X** | 한 사람이 나오는 영상 | 영상의 순서와 타이밍을 그대로 가져와서 문장보다 원하는 동작을 정확히 정할 수 있습니다. 쓸 영상이 있거나 만들 수 있으면 보통 Kimodo보다 낫습니다. 가려진 팔다리, 손가락, 도구를 쥔 손은 믿기 어렵습니다. |
| **Kimodo** | 문장 | 영상 없이 1–10초 동작을 만듭니다. 흔한 동작의 초안에 알맞습니다. |
| **전환** | 위 두 가지로 만든 작업 ID 두 개 | 두 동작 사이를 이어 줍니다. 요청에 `transition`을 적습니다. |
| **직접 제작** | 영상·이미지에 대한 이해, 기존 클립 | 영상을 보고 처음부터 만들 수도 있고, 위의 결과를 고칠 수도 있습니다. 사람이 아닌 몸, 과장된 동작, 도구를 쓰는 동작은 이쪽이 나을 수 있습니다. |

GEM-X와 Kimodo는 자동으로 초안을 만들 뿐입니다. 보고 판단하고 고치는 일은 작업하는 모델의 몫이며, 초안보다 직접 만드는 편이 낫다면 초안을 버려도 됩니다.

### 영상을 새로 만든다면

**그 캐릭터 자신이 동작하는 영상**을 요청합니다. 캐릭터의 렌더나 원화를 시작 이미지로 넣으면 체형과 옷에 맞는 동작이 나와 옮길 때 차이가 줄어듭니다. 영상 요청에 다음을 적습니다.

- 이 캐릭터가 할 동작과 시작·끝 자세
- 고정 카메라, 한 번에 이어지는 촬영, 머리부터 발끝까지 계속 보이는 구도
- 단순한 배경, 화면에 이 캐릭터 한 명

영상은 `hub-videogen`으로 만들고 도구와 비용 규칙은 [영상 생성](MOTION_REFERENCES.md#영상-생성)을 따릅니다. 영상 속 사건의 순서와 시각을 알아야 하면 `hub-video-understanding`에 [영상 분석](MOTION_REFERENCES.md#영상-분석)을 맡깁니다.

## 리그에 옮기기

`motion`은 위의 출발점에서 나온 동작을 이미 리깅된 캐릭터에 **새 클립으로** 넣습니다. 기존 클립은 그대로 남습니다. 대상은 모든 정점에 가중치가 있는 인간형 리그 하나를 가진 완료된 revision입니다. 리그가 없으면 [리깅](CHARACTERS.md#리깅)부터 합니다.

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

`motion-plan`은 제출 없이 리그, 뼈 대응, 클립 이름을 확인합니다. MCP 이름은 `motion_plan`, `apply_motion`, `resume_motion`입니다.

출발점은 `video`, `prompt`, `transition`, `job_id` 중 **하나만** 적습니다. `job_id`는 이미 끝난 `gemx`·`kimodo`·`transition` 작업의 ID이며 추론을 다시 하지 않습니다. 같은 동작을 다른 설정으로 옮길 때도 씁니다.

여기서 작업 ID는 comfy-bridge의 것입니다. 그 동작으로 만든 revision의 `comfy-bridge.json`에 `request_id`로 적혀 있습니다. `job JOB_ID`로 조회하는 이 런타임의 작업 번호와 다릅니다.

```json
"transition": {"from_job": "BRIDGE_ID_1", "to_job": "BRIDGE_ID_2", "engine": "kimodo", "seconds": 0.8}
```

`engine`은 `kimodo` 또는 `motionbricks`입니다. `end_frame`과 `start_frame`은 앞 동작을 끊을 곳과 뒤 동작을 시작할 곳, `placement`는 `align` 또는 `world`입니다. `seconds`와 `prompt`는 `kimodo`에서만 씁니다. 적지 않은 값은 bridge 기본값을 따릅니다.

| 항목 | 뜻 |
| --- | --- |
| `bone_map` | SOMA 관절 이름 → 이 리그의 실제 뼈 이름. 위 15개는 필수이고 척추·목·어깨·발끝을 더할 수 있습니다. `inspect`의 뼈 위치와 계층을 보고 정하며 번호로 짐작하지 않습니다. 적은 관절은 모두 위아래 순서가 리그의 부모 관계와 맞아야 합니다. |
| `camera` | 영상 전용. 고정이면 `static`(기본), 카메라가 움직이면 `background` |
| `duration_seconds`, `seed`, `diffusion_steps` | 문장 전용. 생략하면 bridge 기본값 |
| `forward_axis` | 모델이 보는 방향, Blender Z-up 기준. 기본 `-y` |
| `start_heading_degrees` | 첫 프레임에 골반이 향할 각도. 기본 `0`(정면), `null`이면 원본 각도 유지 |
| `keep_posture` | 기본 `true`: 등·목·머리·발의 원래 자세를 지킵니다. 굽은 등을 가진 캐릭터가 펴지지 않습니다. `false`면 원본 사람의 자세를 따릅니다. |
| `in_place` | `true`면 수평 이동을 없앱니다. 반복 동작으로 바꿔 주지는 않습니다. |

이동량은 다리 길이 비율로 맞추고, 발목 높이와 골반 높이를 이 캐릭터에 맞게 보정합니다. 보정량은 `retarget-map.json`에 남습니다. `Hips`로 정한 뼈가 부모 뼈에 붙어 있으면(connected) 위치를 옮길 수 없어 거절하므로 Blender에서 연결을 풉니다. 손가락, 도구 접촉, 관통, 발 미끄러짐, 반복 연결은 맞춰 주지 않습니다. 결과를 보고 고칩니다.

## 확인하고 고치기

- 정한 표현 목표와 비교합니다. 참고 영상이 있으면 같은 순간을 나란히 보고, 최종 GLB를 여러 각도에서 봅니다. [참고와 최종 동작 비교](MOTION_REFERENCES.md#참고와-최종-동작-비교), [단계별 진단](QUALITY.md#리그와-동작의-단계별-진단)
- 자동으로 나오는 미리보기는 한 각도의 개요라서 승인 근거로는 부족합니다.
- 고치는 방법은 자유입니다. 이 프로젝트에서 쓸 수 있는 것은 [`blender-edit`와 `merge-animations`](BLENDER.md), 다른 설정으로 다시 옮기기, 다른 출발점입니다. 클립을 고치면 새 revision이 되고 다른 클립은 보존합니다.
- 여러 동작은 [클립마다 따로 완성](QUALITY.md#여러-클립의-개별-완성)해 한 GLB에 모읍니다.

## 중단과 재개

```sh
uv run --no-sync python -m asset_auto.cli resume-motion ASSET_ID CHILD_REVISION --async
```

중단되면 새로 제출하지 말고 기록된 자식 revision을 재개합니다. 이미 보낸 작업은 저장된 ID로 조회하고, 받은 동작 파일과 Blender 결과는 해시를 확인해 다시 씁니다. 요청은 `motion-request.json`, 받은 동작은 `motion-inference.json`, 뼈 대응과 보정량은 `retarget-map.json`에 남습니다.

## 확인한 범위

2026-12-27, comfy-bridge 1.13.0, SkinTokens로 리깅한 등이 굽은 고블린 한 명으로 확인했습니다.

- **GEM-X:** 망치질하는 사람의 영상에서 만든 클립의 순서와 타이밍이 영상과 맞았습니다. 처음에는 등이 펴지고 고개가 숙여졌고 발이 최대 7.4cm 묻혔습니다. `keep_posture`와 발목·골반 높이 보정을 넣은 뒤에는 자세가 유지되고 발이 바닥에서 1.5cm 안에 머물렀습니다. 다만 내려치는 순간 오른손 손가락이 바닥 아래로 13–16cm 들어갑니다. 손가락은 옮기지 않으므로 직접 고쳐야 합니다.
- **Kimodo:** 손 흔들기 문장으로 클립을 만들었습니다. 발은 바닥에서 0.4cm 안에 있었습니다.
- **전환:** 요청에 `transition`을 적어 위 두 동작을 하나로 이었습니다. 실행만 확인했고 이어지는 모습의 품질은 보지 않았습니다.
- **확인하지 않은 것:** 캐릭터 자신의 영상을 만들어 GEM-X에 넣는 전체 과정, 게임 엔진에서의 재생, 다른 체형.

`scripts/smoke_motion.py`는 합성 데이터로 옮기기와 클립 보존을 실제 Blender에서 검사합니다. 추론 품질은 검사하지 않습니다.

Kimodo와 GEM-X의 코드와 가중치에는 각각의 라이선스가 있습니다. GEM-X 가중치는 상업적 사용에 대한 설명이 출처마다 다르므로, 상업용으로 쓰기 전에 공식 모델 카드를 확인합니다.

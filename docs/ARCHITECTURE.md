# 구성과 데이터 흐름

**한국어** | [English](ARCHITECTURE.en.md)

이 시스템은 일을 세 갈래로 나눕니다.

| 맡는 쪽 | 하는 일 |
| --- | --- |
| **LLM + 3d-assets 스킬** | 무엇을 만들지와 합격 기준 정하기, 방법 고르기, 결과를 보고 판단하기, 고치기 |
| **comfy-bridge** | 입력만 넣으면 판단 없이 끝나는 로컬 AI 추론: 모델 생성, 리깅 초안, 부품 분리, 동작 초안 |
| **이 런타임** | 요청 검증, bridge 제출과 이어받기, Blender 실행, revision 저장, 검사와 렌더 |

보고 고쳐야 하는 일을 bridge에 넣지 않고, 자동으로 끝나는 추론을 스킬에 넣지 않습니다. 그래서 모델을 바꾸거나 올릴 때는 bridge만, 판단 방법을 고칠 때는 스킬만 손보면 됩니다.

```mermaid
flowchart TD
    A[요청] --> A2[LLM: 목표와 합격 기준]
    A2 --> B{부위마다<br/>무엇이 형태를 정하나}
    A2 -- 한 장소를 채울 소품 여러 개 --> SET[배경 소품 세트<br/>목록, 크기, 공용 재질을 먼저 정함]
    SET -- 조각마다 --> B

    B -- 보는 눈, 애매할 때도: 기본 --> IMG[참조 이미지<br/>받은 그림 / hub-imagegen]
    IMG --> G1
    B -- 얇은 것에 그린 그림 --> C1[원화: 휘어진 면에 입힘]
    B -- 형태가 드러난 그림 --> C2[입체: 외곽선, 픽셀, 높이]
    B -- 크기, 격자, 반복 --> C3[규칙: 수치로 계산]
    C1 --> C[blender-build<br/>LLM이 쓴 Blender 스크립트]
    C2 --> C
    C3 --> C
    C3 -- 낡은 돌, 나무 --> OLD[worn, weathered<br/>깨진 모서리, 그늘, 때, 이끼]
    OLD --> C
    C3 -- Three.js 게임 --> TJ[JavaScript 모듈<br/>three-kit.js]
    TJ --> TS[stage: Chrome에서 생성 모델과 한 장면에 놓고<br/>게임 카메라로 확인, GLB를 다시 읽어 비교]
    TS -- 합격 --> K
    TS -. 게임 중에 크기가 정해질 때 .-> TR[게임에 코드 그대로]
    B -. "Tripo로 만들어 줘" .-> T1
    B -. "직접 만들어 줘" .-> D[Blender · build.py]
    B -. "Three.js로 모델링해 줘" .-> JS[Node.js + Three.js · build.mjs]
    D --> DX[선택한 도구로 GLB 내보내기]
    JS --> DX
    DX --> DQ[Blender에서 GLB 수치 검사와 비교 렌더]
    DQ --> DJ{회차 심사와 종료 조건 확인}
    DJ -- 계속 --> DE[같은 도구의 스크립트와 설정 수정]
    DE --> DX
    DJ -- 종료 --> DF[선택한 GLB와 제작 원본 보존]
    DF --> K
    DF -. 라이브러리에 등록할 때 .-> I
    B -- 기존 파일 --> I[가져오기]
    B -- 이미 만든 모델 --> L

    subgraph CB[comfy-bridge: 판단 없이 끝나는 로컬 추론]
        G1[모델 생성<br/>TRELLIS.2 / Pixal3D]
        R1[리깅 초안<br/>SkinTokens]
        S1[부품 분리<br/>GeoSAM2 / 형태]
        V1[동작 초안<br/>GEM-X / Kimodo / 전환]
    end

    subgraph TP[Tripo API: 유료, 사용자가 말했을 때만]
        T1[모델 생성]
        T2[리깅 / 프리셋 동작]
        T3[부품 분리 / 텍스처]
    end

    G1 -- 서버가 꺼져 있음 --> OFF[추론 없이 되는 일만 끝내고<br/>알린 뒤 멈춤]
    G1 --> F[Blender: 부위 합치기, 정리, 내보내기, 검사, 렌더]
    T1 --> F
    C --> F
    I --> F
    F --> REV[새 revision: GLB, 편집 원본, 렌더, 기록]
    REV --> L{LLM이 결과를 보고 판단}

    L -- 고칠 곳이 있음, 요청한 범위까지 --> E[LLM의 편집<br/>형태, 재질, 리그, 동작, 클립 병합]
    L -- 코드로 만든 부위가 어색함 --> C
    L -- 생성한 모델을 복셀, 각진 스타일로 --> C
    L -- LLM이 고른 코드가 세 번쯤 고쳐도 어색함 --> IMG
    L -- 리그가 필요 --> R1
    L -. "Tripo로 리깅해 줘" .-> T2
    L -- 의미대로 나눔 --> P[LLM이 렌더를 보고<br/>부품 이름과 점 지정]
    P --> S1
    L -- 형태로 나눔 --> S1
    L -. "Tripo로 나눠 줘" .-> T3
    L -- 사람 동작이 필요 --> MO[동작 목표<br/>사용자가 정한 방법, 없으면 LLM이 선택]
    MO -- 영상, 문장, 두 동작 잇기 --> V1
    MO -- 직접 제작, 기본 걷기와 달리기 --> E
    L -. 머리카락 요청 .-> H[AnyHair, 이 PC에서 실행]
    H --> HO[바람 영상 / 언리얼용 파일]

    R1 --> F
    S1 --> F
    V1 --> RT[Blender: 리그에 새 클립으로 옮기기]
    RT --> F
    T2 --> F
    T3 --> F
    E --> F

    L -- 소품 세트 --> SC[모든 조각을 한 장면에서 확인]
    SC --> L
    L -- 합격 --> K[GLB 전달]
    K -. 용량을 줄일 때 .-> PK[pack-textures<br/>텍스처만 압축한 복사본]
    K -. 필요할 때 .-> X[대상 엔진 검사 / 웹 미리보기]
```

서버가 꺼져 있으면 설정된 주소 말고 다른 주소를 찾지 않습니다. 코드가 더 나을 것 같은 부위는 생성한 것과 둘 다 만들어 비교한 뒤 고릅니다.

실선은 기본 경로이고 점선은 사용자가 요청했거나 필요할 때만 가는 경로입니다. Tripo는 생성, 리깅, 프리셋 동작, 부품 분리, 텍스처를 각각 따로 고를 수 있습니다. 생성만 Tripo로 하고 리깅은 로컬로 하거나 그 반대도 됩니다. 모두 유료이고 사용자가 말했을 때만 씁니다. 동작 방법도 사용자가 정하면 그대로 따릅니다. 원래 생성 출처와 이후 처리 출처는 따로 기록합니다.

## 직접 모델링

[직접 모델링](../.agents/skills/3d-assets/references/direct-modelling.md)은 스킬의 `direct.py`에서 실행합니다. 새 모델은 기본으로 Blender를 사용하며, 사용자가 Three.js로 제작하라고 지정하면 `start --author three`를 씁니다. 기존 모델을 다듬는 `--base`는 Blender 전용입니다. 웹 미리보기는 별도 요청으로 실행합니다.

회차마다 내보낸 GLB를 Blender에서 다시 읽고 같은 카메라로 비교합니다. 기본 한도는 6회입니다. Three.js로 만든 경우 `finish`가 `final/`에 `asset.glb`와 함께 `build.mjs`, `params.json`, `three_export.mjs`, `author.json`을 보존합니다. `source.blend`는 GLB를 가져온 사본입니다. 라이브러리에 정적 모델로 가져오면 부모·자식 관계가 사라지므로 경첩처럼 계층이 필요한 모델은 원본 GLB를 전달합니다.

## 구현 위치

| 경로 | 역할 |
| --- | --- |
| [.agents/skills/3d-assets](../.agents/skills/3d-assets/SKILL.md) | 요청 해석·provider 선택·검토 절차와 실행 래퍼 |
| [direct.py](../.agents/skills/3d-assets/scripts/direct/direct.py) · [three_export.mjs](../.agents/skills/3d-assets/scripts/direct/three_export.mjs) · [check.py](../.agents/skills/3d-assets/scripts/direct/check.py) | 직접 모델링 회차 관리, Three.js 내보내기, 두 방식의 공통 GLB 검사와 렌더 |
| [stage.py](../.agents/skills/3d-assets/scripts/three/stage.py) · [stage.mjs](../.agents/skills/3d-assets/scripts/three/stage.mjs) · [three-kit.js](../.agents/skills/3d-assets/scripts/three/three-kit.js) | Three.js 게임용 소품: 설치된 Chrome·Edge로 그림·수치·GLB 저장, 낡은 돌을 만드는 함수 |
| [models.py](../src/asset_auto/models.py) | 입력 스키마·필드 제한·추가 필드 거절 |
| [cli.py](../src/asset_auto/cli.py), [mcp_server.py](../src/asset_auto/mcp_server.py) | CLI·선택적 stdio MCP 진입점 |
| [jobs.py](../src/asset_auto/jobs.py) | 작업 제출, 별도 프로세스, 상태·로그 기록 |
| [pipeline.py](../src/asset_auto/pipeline.py) | 도구 호출, 입력 복사, 완료 기록 |
| [comfy_bridge.py](../src/asset_auto/comfy_bridge.py) | `comfy-bridge` 제출·조회·해시 확인. 생성·리깅·분리·동작이 함께 사용 |
| [blender_worker.py](../src/asset_auto/blender_worker.py) | headless 모델링·수정·정규화·단순화·렌더·출력 |
| [blender_character_worker.py](../src/asset_auto/blender_character_worker.py) | 뼈·가중치·동작 보존, 공통 부모 변환, 애니메이션 샘플 렌더 |
| [authoring.py](../src/asset_auto/authoring.py) | 새로 만들기·편집·병합 요청과 입력 사본의 해시, 완료 부모 검증과 복구 |
| [blender_authoring_worker.py](../src/asset_auto/blender_authoring_worker.py), [blender_authoring_tools.py](../src/asset_auto/blender_authoring_tools.py) | 신뢰한 로컬 스크립트 실행·authoring context·실행 완료 체크포인트 |
| [blender_build_tools.py](../src/asset_auto/blender_build_tools.py) | 그림과 규칙으로 형태를 만드는 도구: 휘어진 면, 외곽선 입체, 큐브, 각진 면, 재질 |
| [animation_merge.py](../src/asset_auto/animation_merge.py) | 기준 GLB를 보존하며 호환되는 이름 있는 클립 전송 |
| [animation_compare.py](../src/asset_auto/animation_compare.py) | 읽기 전용으로 클립·모델 보존을 정확히 비교 |
| [assessment.py](../src/asset_auto/assessment.py), [motion_quality.py](../src/asset_auto/motion_quality.py), [blender_assessment_worker.py](../src/asset_auto/blender_assessment_worker.py) | 선택적 사용 조건 검사, 최종 GLB 샘플 분석·핵심 시점 렌더 |
| [usage.py](../src/asset_auto/usage.py) | GLB 해시로 묶인 명세와 편집·병합 시 이름에 맞춘 의도 상속 |
| [tripo.py](../src/asset_auto/tripo.py), [tripo_process.py](../src/asset_auto/tripo_process.py) | 유료 생성 / 리깅·동작·분리·텍스처, 단계별 원격 기록과 복구 |
| [local_process.py](../src/asset_auto/local_process.py) | 리깅·분리 요청과 원본·뷰 해시 바인딩 |
| [blender_rig_parts_worker.py](../src/asset_auto/blender_rig_parts_worker.py) | 여러 물체로 된 모델을 합쳐 리깅에 보내고 골격·가중치를 원래 물체로 되돌림 |
| [motion.py](../src/asset_auto/motion.py), [blender_motion_retarget.py](../src/asset_auto/blender_motion_retarget.py) | 영상·문장·전환·이전 작업의 동작을 받아 기존 리그에 새 클립으로 적용 |
| [blender_motion_worker.py](../src/asset_auto/blender_motion_worker.py) | 실제 뼈 매핑·절차적 IK·조밀한 바닥 검사 |
| [store.py](../src/asset_auto/store.py) | revision 생성·완료 목록·원자적 JSON 기록 |
| [godot_validate.gd](../src/asset_auto/godot_validate.gd) | GLB import 이후 장면·메시·충돌체 검사 |
| [web.py](../src/asset_auto/web.py), [web/src](../web/src/main.js) | localhost API·파일 제공 및 Three.js 렌더 |
| [bootstrap.py](../scripts/bootstrap.py) | 고정 버전 도구 다운로드 |

## 생성과 수정

기본 provider인 `local`은 설치된 `comfy-bridge` CLI로 운영자의 게이트웨이에 작업을 제출하고(`engine`: `trellis` 기본 또는 `pixal3d`, 입력은 `image` 한 장이나 정면 포함 2–4방향 `views`), 검증된 결과를 `generated.glb`로 받아 Blender가 후처리합니다. 요청 ID를 제출 전에 `comfy-bridge.json`에 기록하며, 중단된 리비전은 `resume-generate`가 같은 ID를 조회만 합니다. trellis.cpp를 이 PC에서 직접 실행하는 `provider: "trellis"`는 예전 revision을 위해 남겨 둔 경로이며, 사용자가 지정할 때만 새 작업에 씁니다. 선택 기준과 `detail` 수준은 [생성 방식 선택](../.agents/skills/3d-assets/references/generation.md)에 있습니다. 이미지가 없으면 생성 요청을 거절합니다. 사용자가 명시적으로 선택한 `tripo`는 단일 이미지나 정면 포함 2–4방향 이미지를 업로드하고 원격 생성 결과를 같은 Blender 처리에 넘깁니다. 키 보유나 GPU 실패로 provider가 자동 전환되지는 않습니다. 스킬은 눈으로 판단하는 형태를 Blender 도형으로 재구성하거나 import로 우회하는 대체를 금지하며, 코드도 `image`와 `procedural`·`import`를 섞은 요청을 거절합니다.

Tripo의 비용 계획은 로컬 읽기 전용이며 선택 필드 `max_credits`는 기본값 100으로 예상치만 제한합니다. 표준 생성 예상 비용은 40이며, 명시적으로 요청한 표준 생성은 추가 크레딧 확인 없이 진행합니다. 유료 제출·상태 조회·결과 다운로드를 구분하고, 원격 task ID를 revision에 저장해 알려진 작업을 다시 과금하지 않고 이어받습니다. 제출 성공 여부가 불확실하면 자동 재전송하지 않고, 미리 기록한 번호로 Tripo 사용 기록에서 작업을 찾습니다. 키·입력·비용·복구 계약은 [Tripo 가이드](TRIPO.md)에 있습니다.

`blender-build`는 그림이나 수치가 형태를 정하는 부위를 새 에셋으로 만듭니다. LLM이 쓴 스크립트를 빈 장면에서 실행하고, 곡선·글자·수정자를 메시로 바꿔 내보냅니다. 스크립트·입력 파일·매개변수와 고른 방식, 그 이유를 revision에 함께 보관하므로 다른 수치로 다시 만들 수 있습니다. 언제 고르는지는 [스킬의 첫 단계](../.agents/skills/3d-assets/SKILL.md#first-choose-how-each-part-is-made), 쓰는 법은 [코드로 만드는 부위](../.agents/skills/3d-assets/references/code-built.md)에 있습니다. 한 장소의 소품 여러 개는 [배경 소품 세트](../.agents/skills/3d-assets/references/prop-sets.md)로 함께 계획합니다.

`pack-textures`는 완료된 revision의 `packed/` 폴더에 전달용 GLB를 만듭니다. 그림만 JPEG로 바꾸거나 줄이며, 모양·리그·동작 데이터와 재질 설정은 그대로입니다. 원본 파일과 manifest는 바꾸지 않습니다.

`procedural`은 이미 있는 기본 도형 recipe를 실행하는 이전 경로입니다. `import`는 제공된 기존 GLB/Blend를 가져옵니다. 기본 정적 경로는 정규화를 위해 계층을 평탄화하며 리그·동작을 거절합니다. `asset_kind: "character"`는 리그를 요구하고, `asset_kind: "animated"`는 리그 없이도 실제 object/morph 클립을 보존합니다. 둘 다 별도 worker로 계층·동작을 유지합니다. 정적 모델 수정은 추론이나 유료 API를 다시 실행하지 않으며, 리그·동작이 있는 부모는 `blender-edit`로 변경합니다.

정적 생성·가져오기에서는 바닥 원점과 선택한 높이를 최종 단순화 이후 맞춥니다. 수정에서는 부모 revision의 `source.blend`를 읽어 새 revision을 만듭니다. 부분 변경의 배치를 유지하도록 전체 높이·원점 정규화를 다시 적용하지 않습니다. 캐릭터는 자동 감면·계층 평탄화를 하지 않습니다. 필요한 높이·바닥 정렬은 전체 메시와 armature의 공통 Empty 부모 변환으로 처리하며, 개별 메시·뼈의 상대 바인드와 동작 변환을 유지합니다.

색·거칠기 수정은 선택된 부품의 재질을 분리해 다른 부품으로 변경이 번지는 것을 막습니다. `part: "*"`의 scale도 각 오브젝트 원점 기준이므로 조립체 전체 스케일과는 다릅니다. 감면은 텍스처 재베이크가 아니며, 용접·smooth shading만으로 구멍이나 형상 결함이 해결된다고 가정하지 않습니다.

`process`는 완료된 부모의 현재 GLB 해시를 확인하고 새 revision에 `rig`·`animate`·`segment` 결과를 저장합니다. 리깅과 분리의 추론은 comfy-bridge가 하고, 작업 ID를 제출 전에 기록해 중단되면 같은 ID를 조회합니다. SkinTokens는 메시 하나만 받으므로 여러 물체로 된 모델은 합친 사본을 보내고 결과를 원래 물체들에 옮깁니다. `animate` 프리셋은 추론 없이 관찰된 뼈를 IK로 움직여 요청한 프리셋을 만들고 정확한 클립 병합으로 부모의 다른 동작을 유지합니다. 같은 캐릭터 worker가 최종 `asset.glb`를 재가져와 조밀한 시간 샘플로 바닥 침범을 검사하고, 중간·최종 검사 결과를 파일 SHA256과 함께 구분해 기록합니다. 원격 리그 ID는 필요하지 않습니다.

`blender-edit`는 완료 부모의 GLB/Blend·스크립트 사본을 `authoring-request.json`에 해시로 묶습니다. 주입한 `context`와 전체 `bpy` API를 사용하는 로컬 코드이며 샌드박스가 아닙니다. 기본값으로 기존 action을 보존하고 `authored.blend`와 실행 체크포인트를 저장한 뒤 렌더·출력합니다. 렌더 재개가 완료된 스크립트를 다시 실행하지 않도록 분리했습니다. 의도적인 object/morph 기본값 수정은 `capture_rest()`로 기록합니다.

`merge-animations`는 완료된 기준 모델과 revision/외부 GLB 사본을 검증하고 호환되는 클립만 전달합니다. 기준 기하·스킨·정지 상태를 유지하며 기본 중복 정책은 거절입니다. 다른 리그는 사용자 스크립트의 명시적인 constraint·bake 리타게팅이 필요합니다. authoring 결과는 원래 생성 출처와 구분한 `local_processing`으로 기록합니다. 사용법은 [Blender 편집](BLENDER.md)에 있습니다.

`compare-animations`와 MCP `compare_asset_animations`는 같은 읽기 전용 비교 함수를 호출합니다. 두 GLB의 해시, 선언한 변경 클립, 실제 시간·보간·변환 데이터와 core glTF 모델 문맥의 차이를 즉시 반환합니다. Blender·작업 큐·새 revision·review 기록을 만들지 않습니다. 정확한 보존을 확인할 수 없는 데이터 변화·확장은 별도로 표시하며, 변형 메시의 재생 비교와 시각 품질은 LLM의 추가 검토 대상입니다. [검사 계약](BLENDER.md#개별-클립-수정과-보존-비교)을 참고하세요.

`motion`은 한 사람의 영상, 문장, 두 동작 사이의 전환, 끝난 동작 작업 ID 중 하나에서 온 동작을 기존 리그에 새 클립으로 옮깁니다. 받은 파일과 옮긴 결과를 따로 저장하고 해시로 묶으며, 새 클립만 원본 GLB에 병합해 다른 클립의 데이터를 그대로 둡니다. 자동 결과는 초안이고 보정과 승인은 LLM이 합니다. [사람 동작 만들기](MOTION.md)

이름 있는 부품 분리는 먼저 `prepare-segment`로 12개 1024px 뷰를 만들고 원본·뷰 파일의 해시를 묶습니다. LLM이 해당 이미지를 보고 부품 이름과 포함·제외할 픽셀을 정하면 GeoSAM2가 학습된 마스크를 메시 면으로 전파합니다. 점을 주지 않으면 형태만 보고 자동으로 나누며 이름에는 의미가 없습니다. 최종 사용자에게 annotation을 넘기지 않으며, 분류하지 못한 면도 `unclassified`로 보존합니다. 이 경로는 원본 삼각형·UV·재질·노멀·위치를 유지하고 예산 초과 시에도 감면하지 않습니다. 개별 부품 렌더를 검사하기 전까지 이름은 제안된 의미입니다. 단순 연결 성분 분리를 의미 분리의 근거로 대신하지 않습니다.

로컬 처리 출처는 `local_processing`에 기록하며 원래 생성 provider는 그대로 둡니다. 명시적 Tripo는 별도의 `remote_processing`을 사용하고, 입력 방향 변환·리그 ID·유료 단계 체크포인트를 보존합니다. 상세 필드와 provider별 제한은 [캐릭터 후처리](CHARACTERS.md)와 [Tripo 옵션](TRIPO.md#리깅애니메이션부품-분리)에 있습니다.

## 작업 상태와 품질 상태

선택적 `assess`는 최종 GLB의 사용 목적·표현 방식·동작 정책을 `usage.json`으로 기록하고, `assessment.json` 및 실행별 `assessments/q.../`에 조건부 숫자 검사·핵심 시점·누락된 검토 범위를 남깁니다. 정적 명세는 Blender를 실행하지 않습니다. 편집·병합 시 사용 조건은 선택된 클립과 이름을 따라가지만 검사·승인은 상속하지 않습니다. 한 항목의 수치 통과를 기능·시각·프로젝트 통과로 승격하지 않습니다. [품질 가이드](QUALITY.md)를 참고합니다.

| 상태/기록 | 의미 |
| --- | --- |
| 제출 응답 `submitted` | 작업 ID와 프로세스가 만들어짐 |
| 작업 `queued` / `running` | 실행 대기 또는 진행 중. 게이트웨이나 Blender 자리를 기다릴 수도 있음 |
| 작업 `succeeded` | 파이프라인 실행 완료. 시각 품질 승인과 별개 |
| 작업 `failed` / `interrupted` | 실행 실패 / 실행 프로세스 소실 감지 |
| manifest `numeric_checks_passed` / `needs_repair` | 수치 검사 결과 |
| `review.json` | 실제 렌더 관찰 후 기록한 시각 판단 |
| `tripo.json` | Tripo 원격 task와 출처·진행 상태, 미완료 revision에도 남음 |
| `processing.json` / 단계 체크포인트 | 후처리의 부모 요청·입력 해시와 무료 검사·유료 작업 ID |
| `local-process.json` / 로컬 backend 기록 | 요청·source/context 바인딩, 검증된 모델 출력, 로컬 추론·동작 검사 |
| `animation-previews.json` / `part-previews.json` | 실제 동작 샘플 프레임 / 개별 부품 PNG 경로 |
| `godot.json` | Godot 검사 시점의 결과 |
| `three.json` | 브라우저가 보고한 GLTFLoader·WebGL draw 결과 |

manifest의 `visual_review`, `engine_validation` 초기값은 완료 시점의 스냅샷입니다. 이후 검증의 최신 상태는 별도 sidecar에서 읽습니다. 목록/API는 review와 godot sidecar를 합쳐 보여주고, 웹은 선택한 모델의 현재 로드 결과를 직접 표시합니다.

엔진 검사를 실행하지 않아 `pending`이 남거나 sidecar가 없어도 생성 실패를 뜻하지 않습니다. 기본 LLM 검토는 수치와 로컬 PNG로 수행합니다. 새로운 모델은 5방향을 확인하고, 좁은 수정은 관련 뷰부터 확인합니다. 애니메이션은 샘플 프레임, 의미 분리는 개별 부품 PNG를 추가로 검사합니다. 런타임은 현재 매번 5방향 렌더를 생성하며, Godot·웹 프로세스는 별도 요청 명령에서만 실행합니다. 웹 뷰어에는 애니메이션 재생 제어가 없습니다.

작업 상태 파일은 재시작 후에도 남습니다. 이는 실행 중 계산을 자동으로 이어서 재개한다는 뜻이 아닙니다. 프로세스가 사라진 running 작업은 상태 조회에서 `interrupted`로 바뀝니다. 재시도 전 로그를 확인합니다. Tripo 원격 계산은 로컬 worker 종료 후에도 계속될 수 있으므로 알려진 task는 `resume-tripo`로 조회·다운로드·후처리를 이어갑니다. 완료된 revision에는 resume으로 덮어쓰지 않습니다.

후처리는 `resume-process`로 미완료 자식 revision의 저장된 provider·요청부터 이어갑니다. bridge 작업은 기록된 ID로 조회하고 다시 제출하지 않으며, 받은 파일은 해시를 확인해 재사용합니다. Tripo에서는 무료·유료 task를 구분하고 알려진 작업을 중복 제출하지 않습니다. 원격 제출 성공 여부를 알 수 없는 단계는 자동 재시도하지 않습니다.

## 디스크 구조

```text
.runtime/                  도구, 모델, 다운로드 캐시, installed 출처 기록
.assets/
  jobs/<job_id>/           job.json, worker.log
  <asset_id>/<revision>/
    manifest.json         완료 마커, parent, spec, hashes, toolchain
    source.blend          편집 원본
    asset.glb             게임·웹용 GLB
    inspection.json       수치·부품·경고
    tripo.json            Tripo 사용 시 원격 task·출처·상태
    processing.json       후처리 요청과 부모 GLB 해시
    local-process.json    로컬 처리 방법과 출력 해시·검사 기록
    comfy-bridge.json     bridge 작업 ID와 상태, bridge/<id>/에 받은 파일
    motion-request.json / motion-inference.json / retarget-map.json
                          동작 요청 / 받은 동작 / 뼈 대응과 보정량
    animation-previews.json / part-previews.json
                          동작 샘플 / 개별 부품 PNG 목록
    front.png ...         5방향 렌더
    review.json           시각 검토 시 생성
    godot.json            Godot 검증 시 생성
    three.json            웹에서 로드·렌더 후 생성
    godot/                검증용 실제 Godot 프로젝트
.work/                    smoke 산출물, 임시 spec, 뷰어 로그
  segment-contexts/       해시로 원본과 묶인 12뷰
.secrets/                 선택적 Tripo 키 파일, Git 제외
web/dist/                 로컬 빌드 결과
```

완료된 원본·GLB·manifest는 수정으로 덮어쓰지 않습니다. 검토 sidecar와 검증용 프로젝트는 같은 revision에서 다시 기록할 수 있습니다. 미완료 폴더는 삭제 대신 진단을 위해 남깁니다.

## 실행 범위

기본 bootstrap은 Blender만 설치합니다. 로컬 추론은 `comfy-bridge`가 연결한 게이트웨이에서 실행되고 GPU 순서와 모델 버전도 게이트웨이가 관리하므로, 이 PC에는 추론용 GPU나 모델이 필요하지 않습니다. 입력 이미지·모델·영상은 운영자의 게이트웨이로 전송됩니다. Blender 렌더는 CPU Cycles를 사용합니다. 선택한 뷰어를 실행할 때는 127.0.0.1에 바인딩하며 지정된 파일만 제공합니다. 모델 생성은 CLI/MCP 경로에서 실행됩니다.

이 PC에서 직접 추론하는 것은 두 가지뿐입니다. 요청할 때만 쓰는 [머리카락 도구](../.agents/skills/3d-assets/references/hair.md)와, 예전 revision을 위해 남겨 둔 `provider: "trellis"`입니다. 후자는 런타임 루트별 file lock으로 GPU 작업을 직렬화합니다.

명시적 Tripo 전용 설치는 Python·Blender·키만 필요합니다. 원격 이미지 업로드와 유료 생성이 추가되지만 로컬 저장·렌더 검토·수정 규칙은 같습니다.

범용 자동 리타게팅 해법, 자동 리토폴로지·텍스처 재베이크는 구현되어 있지 않습니다. 실제 추론·작업 성공과 변형·부품 품질은 방법에 관계없이 따로 검사합니다.

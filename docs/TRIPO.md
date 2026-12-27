# 선택적 Tripo3D API

**한국어** | [English](TRIPO.en.md)

기본 생성기는 comfy-bridge로 실행하는 TRELLIS.2입니다. **사용자가 Tripo/Tripo3D 사용을 명시한 작업에만** `provider: "tripo"`를 선택합니다. 키가 있거나 GPU가 부족하거나 멀티뷰 이미지가 있다는 이유로 자동 전환하지 않습니다. Tripo는 입력 이미지를 외부 서비스로 업로드하고 유료 크레딧을 사용합니다.

이미지 생성 어댑터는 단일 이미지 또는 정면 포함 2–4방향 이미지로 정적 메시를 생성한 뒤, Blender 후처리·5방향 렌더·GLB 출력으로 연결합니다. **Tripo 생성 선택이 Tripo 편집 선택을 뜻하지는 않습니다.** 이후에는 [로컬 Blender 편집·클립 병합](BLENDER.md)이나 [리깅 초안·부품 분리](CHARACTERS.md)를 사용하고, 아래 유료 후처리는 별도로 명시한 경우에만 선택합니다. Godot나 웹 뷰어는 자동 실행하지 않습니다. 텍스트 직접 생성과 고급 생성 품질 옵션은 아직 제공하지 않습니다.

“Tripo로 만들어 줘”라는 요청이면 **요청한 에셋마다 표준 생성 1회**를 별도 크레딧 확인 없이 진행합니다. `tripo` 설정과 `max_credits`는 생략할 수 있으며 기본 예상 비용 한도는 작업당 100크레딧입니다. 표준 생성의 예상 비용은 40크레딧이며, 한도 100이 재시도 예산을 뜻하지는 않습니다. 단일 이미지와 멀티뷰 테스트를 둘 다 요청했다면 각각 1회가 요청 범위입니다. 사용자가 지정한 더 작은 예산은 우선하며, 요청하지 않은 추가 변형·품질 업그레이드·유료 재생성까지 포함하지는 않습니다.

## 설치와 키

이미 기본 시스템을 설치했다면 도구를 다시 받을 필요가 없습니다. Tripo 전용 설치는 [INSTALL의 Tripo 절차](../INSTALL.md#optional-tripo-cloud-provider)를 따릅니다. Python과 Blender가 필요하며, comfy-bridge는 필요하지 않습니다.

아래 중 하나로 키를 설정합니다:

- 프로세스 환경 변수 `TRIPO_API_KEY`.
- 런타임 루트의 `.secrets/tripo_api_key` 파일에 **키만** 저장. `.secrets/`는 Git에서 제외됩니다.
- 다른 비공개 파일을 쓰려면 환경 변수 `TRIPO_API_KEY_FILE`에 그 절대 경로 지정.

키는 로컬 편집기나 비밀 관리 도구로 입력하고, 채팅·요청 JSON·명령 인자·로그·공유 MCP 설정에 붙여 넣지 않습니다. CLI/MCP 실행 환경이 해당 환경 변수 또는 파일을 읽을 수 있어야 합니다. `.env` 파일이 자동 로드된다고 가정하지 않습니다.

```sh
uv run --no-sync python -m asset_auto.cli doctor
uv run --no-sync python -m asset_auto.cli tripo-balance
```

`doctor`는 로컬 준비 상태를 확인합니다. `tripo-balance`는 API의 계정 잔액을 읽으며 생성 작업을 만들지 않습니다. 키가 아직 없으면 로컬 설정·명세 검증까지만 진행하고 실제 API 테스트는 미완료로 보고합니다.

## 지원 입력과 비용

| 항목 | 현재 어댑터 |
| --- | --- |
| 모델 | `v3.5-20261108`(H3.5, 기본값) 또는 `v3.1-20260211`(H3.1) |
| 단일 이미지 | `image`에 로컬 PNG/JPG/JPEG 파일 경로 |
| 멀티뷰 | `views`에 `front` 필수, `left`·`back`·`right` 중 1개 이상 추가 |
| 업로드 파일 | 이미지별 최대 20 MB, WebP 미지원 |
| 출력 설정 | 표준 geometry, texture 및 PBR 사용, 원본 이미지 기준 texture alignment |
| 시드 | 요청의 `seed`를 모델·텍스처 시드에 사용 |
| 비용 계획 | 단일 이미지·멀티뷰 모두 생성 1회에 v3.5 예상 40크레딧, v3.1 예상 30크레딧 |
| 비용 가드 | 선택 정수 `tripo.max_credits` (1–100000), 생략 시 100; 로컬 예상치와 비교 |

예상 비용은 **2026-12-27에 확인한 가격**이며 모델·서비스 가격이 바뀔 수 있습니다. H3.5는 Tripo가 권하는 현재 모델이라 기본값으로 둡니다. 사용자가 정한 한도가 40보다 작고 30 이상이면 `"model": "v3.1-20260211"`로 맞출 수 있으며, 그렇게 했다면 결과에 밝힙니다. `max_credits`는 한도를 넘는 예상 비용의 로컬 제출을 막는 값입니다. **Tripo 서버가 집행하는 지출 상한이나 실제 청구액 보장은 아닙니다.** 계정 전체 사용량이나 다른 작업의 지출도 제한하지 않습니다. [공식 가격](https://developers.tripo3d.ai/en/pricing).

멀티뷰는 같은 물체를 같은 디자인·색·비율로 보여주는 개별 이미지여야 합니다. 정면·좌측·후면·우측 이름에 맞춰 지정하며 콜라주 한 장을 여러 뷰로 취급하지 않습니다. 누락한 뷰를 다른 뷰의 복제로 채우지 않습니다. 현재 입력 형식은 [공식 파일 업로드](https://developers.tripo3d.ai/en/docs/files), [단일 이미지 생성](https://developers.tripo3d.ai/en/docs/generation-image-to-model/standard), [멀티뷰 생성](https://developers.tripo3d.ai/en/docs/generation-multiview-to-model/standard)을 기준으로 제한했습니다.

## 요청 예시

사용자 요청 예:

> `$3d-assets` Tripo3D로 이 정면·후면 이미지의 상자를 만들어 주고 모델 렌더를 직접 검사해 줘.

단일 이미지 요청을 `.work/tripo.json`에 저장합니다. `image`는 실제 존재하는 파일의 절대 경로로 바꿉니다:

```json
{
  "asset_id": "chest-tripo",
  "provider": "tripo",
  "image": "/absolute/path/chest.png",
  "prompt": "75cm 나무 보물상자",
  "triangle_budget": 12000,
  "target_height": 0.75,
  "seed": 42
}
```

멀티뷰에서는 `image`를 없애고 `views`를 사용합니다. 앞·뒤 두 장만 있어도 됩니다:

```json
{
  "asset_id": "chest-tripo-multiview",
  "provider": "tripo",
  "views": {
    "front": "/absolute/path/chest-front.png",
    "back": "/absolute/path/chest-back.png"
  },
  "triangle_budget": 12000,
  "target_height": 0.75,
  "seed": 42
}
```

두 예시는 Tripo 기본 설정인 `model: "v3.5-20261108"`, `max_credits: 100`을 자동으로 사용합니다. 사용자가 다른 한도를 지정했다면 `tripo: {"max_credits": 20}`처럼 해당 값을 넣습니다. 고른 모델의 예상 비용보다 작으면 제출이 거절되며 임의로 올리지 않습니다.

`image`와 `views`는 함께 사용할 수 없습니다. `prompt`는 출처·의도 기록이며 이미지 생성이나 Tripo의 text-to-model 호출이 아닙니다. TRELLIS용 `resolution`·`atlas`는 Tripo 품질 설정으로 사용하지 않습니다. 로컬 `triangle_budget`은 Blender 후처리에 적용하므로 감면 후 실루엣과 텍스처를 다시 확인합니다.

## 계획 → 제출 → 검토

저장소 루트에서 실행합니다:

```sh
uv run --no-sync python -m asset_auto.cli tripo-plan .work/tripo.json
uv run --no-sync python -m asset_auto.cli tripo-balance
uv run --no-sync python -m asset_auto.cli generate .work/tripo.json --async
uv run --no-sync python -m asset_auto.cli job JOB_ID
```

`tripo-plan`은 **로컬 읽기 전용**으로 입력·모델·예상 비용을 확인하며 업로드나 API 호출을 하지 않습니다. LLM은 계획·잔액을 내부적으로 확인한 다음 `generate`로 이미지를 업로드하고 유료 작업을 제출합니다. 명시적인 Tripo 요청의 기본 범위에서는 `max_credits` 입력이나 크레딧 승인을 다시 물으며 멈추지 않습니다.

`JOB_ID`를 실제 반환값으로 바꾸어 완료까지 조회합니다. 느리다는 이유로 같은 생성 요청을 다시 제출하지 않습니다. 완료 후 [빠른 가이드의 렌더 검토](../QUICKSTART.md#4-llm이-모델-확인)를 따라 수치와 5방향 PNG를 검사하고 `review`로 관찰 내용을 기록합니다. Tripo를 썼다는 사실만으로 더 좋은 품질이나 빠른 처리를 보장하지 않습니다.

## 중단과 복구

revision의 `tripo.json`에는 원격 작업 ID와 진행·출처 기록이 저장됩니다. 로컬 worker가 사라져도 원격 생성은 계속될 수 있습니다. 완료 manifest가 없는 revision은 라이브러리에 나타나지 않으므로 `job JOB_ID`를 조회합니다. 원격 제출 전에 저장한 `recovery.asset_id`와 `recovery.revision`이 실패·중단 후에도 남으며, MCP의 `asset_job_status`에서도 읽을 수 있습니다. 동기 `generate` 오류에도 같은 ID가 포함됩니다. `recovery`는 revision의 위치이며 유료 작업이 이미 제출되었다는 증거는 아닙니다. 실제 resume에는 기록된 원격 task ID가 필요합니다.

**알려진 task ID가 있는 미완료 revision**은 다음으로 이어갑니다:

```sh
uv run --no-sync python -m asset_auto.cli resume-tripo ASSET_ID REVISION --async
uv run --no-sync python -m asset_auto.cli job JOB_ID
```

이 명령은 기존 원격 작업을 조회하고 결과 다운로드·Blender 처리를 이어갑니다. 새 유료 task를 만들지 않습니다. 완료 revision은 덮어쓰지 않으며 정적 수정은 `edit`, 리그·동작·더 넓은 수정은 [blender-edit](BLENDER.md)로 새 revision에 저장합니다. 이 로컬 편집에는 Tripo 재호출이 필요하지 않습니다.

**결과는 7일 안에 받습니다.** Tripo는 작업이 끝나고 7일이 지나면 파일을 지웁니다. 그 뒤에 재개하면 내려받을 수 없다고 알려 주며, 이미 받은 파일은 계속 쓸 수 있습니다.

**제출했는데 응답을 받지 못한 경우**에는 서버가 작업을 만들었는지 알 수 없으므로 다시 제출하지 않습니다. 유료 요청을 보내기 전에 고유 번호를 기록해 두고 함께 보내기 때문에, 재개하면 Tripo의 사용 기록에서 그 번호를 찾아 이어받습니다. 기록에는 **성공한 작업만** 나오므로 아직 진행 중이거나 실패한 작업은 찾지 못합니다. 이때는 30분쯤 뒤에 다시 재개하거나 Tripo 대시보드에서 직접 확인합니다. 확인하기 전에 `generate`를 반복하면 중복 결제가 생길 수 있습니다.

**Tripo가 요청을 거절한 경우**(잔액 부족, 잘못된 입력, 요청 제한 등)에는 작업이 만들어지지 않고 비용도 들지 않습니다. 오류에 이유가 나옵니다. 후처리는 원인을 고친 뒤 `resume-process`로 이어가고, 생성은 새로 요청합니다. 원격 작업 자체가 실패했거나 취소되었다면 재개로 되살릴 수 없으며 새 생성은 별도 지출 판단입니다. [공식 작업 조회](https://developers.tripo3d.ai/en/docs/task-query), [사용 기록](https://developers.tripo3d.ai/en/docs/account-usage-history)

## 리깅·애니메이션·부품 분리

“Tripo로 리깅해 줘”, “이 모델 부품은 Tripo로 나눠 줘”, “Tripo로 걷기 넣어 줘”처럼 말하면 됩니다. 모델을 어디서 만들었는지는 상관없습니다. 로컬에서 만든 모델도 Tripo로 리깅하거나 나눌 수 있고, 그 반대도 됩니다. 일반 `process`는 로컬이므로 LLM은 이때 요청에 `provider: "tripo"`를 명시합니다:

```json
{
  "asset_id": "my-character",
  "revision": "EXACT_STATIC_REVISION",
  "operation": "rig",
  "provider": "tripo"
}
```

```sh
uv run --no-sync python -m asset_auto.cli process-plan .work/tripo-rig.json
uv run --no-sync python -m asset_auto.cli process .work/tripo-rig.json --async
```

위 JSON을 `.work/tripo-rig.json`에 저장하고 실행합니다. 기존 `tripo-process-plan`·`tripo-process`는 명시적 Tripo 전용 별칭으로 유지하며, `provider: "local"` 요청을 유료로 바꾸지는 않습니다. 후처리의 `max_credits`는 최상위 선택 필드이고 기본값 100입니다. 요청한 단계는 재승인 없이 진행하되 작은 사용자 예산을 우선합니다.

| operation | 현재 지원 | 예상 비용 |
| --- | --- | --- |
| `rig` | 무료 가능 검사 → 리깅. `rig_type` 기본 `biped`, `rig_model` 기본 `v3.0-20260909` | 25크레딧 |
| `animate` | Tripo로 리깅한 부모에 프리셋 한 클립. 고를 수 있는 동작은 [아래](#리그-종류와-동작) | 10크레딧 |
| `segment` | `v2.0-20260430` 베타. `segmentation_granularity` simple/balanced/detailed, 부품을 말로 정하는 `segmentation_prompt`, 색으로 나누는 `segmentation_mode: "color"` | 40크레딧 |
| `smartsegment` | GLB 업로드, `smartsegment_granularity` coarse/medium/fine, 선택 `smartsegment_hint` 텍스트. 벤더 부품 목록(`smartsegment_prompt`) 기록 | 55크레딧 |
| `texture` | `/models/texture`. 가공 전 Tripo 생성 revision이면 그 생성 task를 그대로 입력하고(부품 유지), 아니면 GLB를 업로드합니다. `texture_reference`나 부모의 기준 이미지, 또는 `texture_text` 중 하나가 필요합니다. `texture_model` 기본 `v3.5-20260815`, `texture_quality` standard/detailed(기본), `texture_pbr`, `texture_delight` | 10 / detailed 20크레딧 |

### 리그 종류와 동작

| `rig_type` | v3.0 리그의 `animation` |
| --- | --- |
| `biped`(기본) | `idle` `walk` `run` `dive` `climb` `jump` `slash` `shoot` `hurt` `fall` `turn` |
| `quadruped`, `hexapod`, `octopod` | `walk` |
| `serpentine`, `aquatic` | `march` |
| `avian`, `others` | 없음. 리깅만 됩니다. |

- **`rig_model`:** 이전 `v1.0-20240301`은 이족만 되지만 이족 동작이 90개가 넘습니다. 위 목록에 없는 이족 동작이 필요하면 이 버전으로 리깅하고 [공식 목록](https://developers.tripo3d.ai/en/docs/animations-retarget)의 이름을 씁니다. `preset:biped:` 뒤의 이름만 적습니다.
- **`rig_spec`:** 이족 리그의 뼈 이름 규칙입니다. `tripo`(기본), `mixamo`, `actorcore`, `unity`, `unreal`, `vrm`. 쓸 엔진이나 가진 동작에 맞춥니다.
- **입력 제한:** 10만 삼각형, 150MB까지입니다. 넘으면 업로드 전에 거절합니다. 그 GLB를 `triangle_budget`을 정해 새로 가져오거나(`provider: "import"`) Blender에서 줄인 뒤 리깅합니다.
- **결과는 보통 리그입니다.** Tripo로 리깅했어도 `blender-edit`와 `merge-animations`를 쓸 수 있고, 인간형이면 로컬 [`motion`](MOTION.md)과 프리셋도 됩니다. 반대로 Tripo `animate`는 Tripo로 만든 리그에만 됩니다.

### 부품 분리 방법 고르기

- **부품을 말로 정할 때:** `segmentation_prompt`에 `"head, torso, backpack"`처럼 적습니다.
- **참고 이미지가 있을 때:** `segmentation_reference`를 줍니다. 이미지를 주면 Tripo가 `segmentation_granularity`, `split_by_connectivity`, 문장을 무시하므로 문장과 함께 넣을 수 없습니다.
- **색으로 나눌 때:** `"segmentation_mode": "color"`와 문장을 함께 씁니다.

`segment`는 `split_by_connectivity`(기본 true)와 참고 이미지 `segmentation_reference`(로컬 PNG/JPEG 경로, 업로드 후 `ref_image`)를 받습니다. 새 선택 필드가 기본값이면 요청 지문에서 빠지므로, 이전에 기록된 유료 작업도 그대로 이어집니다. 참고 이미지는 사본을 revision에 저장하고 해시로 묶습니다. 원본을 옮기거나 고쳐도 재개는 사본으로 하고, 사본이 바뀌면 거부합니다.

이름 붙일 수 있는 부품이 필요하면 `segmentation_reference`를 줍니다. 참고 이미지 없이 나눌 때는 `split_by_connectivity`를 `false`로 둡니다. 2026년 10–11월 `detailed`에 연결 분할을 켜 둔 캐릭터 세 개는 168–256조각으로 쪼개졌고, 그중 하나를 참고 이미지와 함께 다시 나누자 8–9개가 됐습니다. 같은 캐릭터에서 경계가 가장 정확했던 것은 `smartsegment`(17부품)였습니다. 표본이 적으므로 결과 부품을 하나씩 확인합니다.

**부품 단위 생성**: 생성 요청에 `"tripo": {"generate_parts": true}`를 주면 Tripo가 편집 가능한 부품으로 나눠 생성합니다. 벤더 조건상 `texture`·`pbr`을 끄고 `quad`·`smart_low_poly`는 보내지 않으므로, 결과는 **텍스처 없는 부품 메시**입니다(v3.5 예상 60크레딧 = 무텍스처 30 + 부품 30, v3.1은 20 + 20 = 40). 이어서 `texture` 처리를 요청하면 같은 생성 task와 원래 참고 이미지로 텍스처를 입힙니다. 이 옵션이 꺼져 있으면 사양 기록에 남기지 않습니다(기존 manifest 형식 유지). 옷·갑옷처럼 겹치는 물건을 새로 만들 때는 완성 모델을 분리하기보다 이 방식이 낫습니다. 순서는 [옷을 갈아입는 캐릭터](CHARACTERS.md#옷을-갈아입는-캐릭터)를 따릅니다.

**텍스처:** `S-v1.0-20261209`는 `texture_quality: "standard"`에서만 됩니다. `texture_delight`(기본 true)는 기준 이미지에 찍힌 조명과 그림자를 빼 줍니다. 생성한 지 7일이 지나 Tripo의 파일이 지워졌다면 로컬 GLB를 올려 텍스처를 입히며, 이때 부품 구분은 유지되지 않을 수 있습니다.

Tripo의 부품 보완(`/mesh/complete`)은 연결하지 않았습니다. 새로 채운 면의 색이 비거나 잘못 찍혔고, 시험한 결과가 최종본에 남지 않았습니다. 가려진 면은 [같은 안내](CHARACTERS.md#옷을-갈아입는-캐릭터)의 방법을 씁니다.

리깅·분리는 정확한 완료 정적 부모를 사용합니다. 분리는 현재 GLB를 그대로 보내며, 리깅은 현재 형상·재질을 유지한 채 입력 정면을 Tripo +X로 회전한 사본을 업로드합니다. `rig_forward_axis`는 실제 입력 GLB의 정면(+x/-x/+z/-z, 기본 +z)이며, 렌더에서 확인합니다. 원본·준비 사본 해시를 기록하고 출력에서는 메시·스킨 공통 부모 변환으로 방향을 복원합니다. 같은 좀비 모델의 +Z 정면 거절이 Y축 +90°만으로 통과한 실측을 반영한 처리입니다.

Tripo 애니메이션은 부모의 `rig_task_id`와 방향 기록을 이어받습니다. 외부 import 리그를 그대로 사용할 수 있는 로컬 동작과 달리, 이 원격 ID가 없으면 먼저 Tripo로 리깅해야 합니다. 애니메이션 요청에 필요한 리깅+동작 각 1회 예상 합계는 35크레딧입니다. 리깅·동작·분리를 모두 요청하면 각 1회 합계 75이며, 한도가 남았다는 이유로 추가 유료 변형·재시도를 실행하지 않습니다.

이 유료 어댑터는 요청한 한 클립을 반환합니다. 기존 동작과 함께 전달하려면 호환성을 확인하고 로컬 `merge-animations`로 합칩니다. 로컬 프리셋과 사용자 스크립트는 이 원격 task ID 없이도 사용할 수 있습니다.

Tripo 분리는 로컬 GeoSAM2용 context·점 프롬프트를 받지 않습니다. 결과의 자동 이름을 믿지 말고 개별 렌더로 확인해 `edit`/`rename`합니다. 분리 경계·동작 샘플·파일 보존 규칙은 [공통 후처리 가이드](CHARACTERS.md)를 따릅니다. [공식 리깅 검사](https://developers.tripo3d.ai/en/docs/animations-rig-check), [리깅](https://developers.tripo3d.ai/en/docs/animations-rig), [동작 적용](https://developers.tripo3d.ai/en/docs/animations-retarget), [메시 분리](https://developers.tripo3d.ai/en/docs/mesh-segment), [스마트 분리](https://developers.tripo3d.ai/en/docs/mesh-smartsegment), [텍스처](https://developers.tripo3d.ai/en/docs/models-texture). 가격은 2026-12-27에 [공식 가격표](https://developers.tripo3d.ai/en/pricing)에서 확인했습니다.

중단된 자식은 `resume-process ASSET_ID REVISION --async` 또는 `resume-tripo-process`로 저장된 단계부터 이어갑니다. 무료 검사만 끝났다면 원래 요청의 유료 단계가 처음 제출될 수 있지만 이미 알려진 유료 task를 중복 생성하지 않습니다. 제출 결과가 불명확한 단계는 [위와 같이](#중단과-복구) 기록한 번호로 찾습니다. MCP 전용 도구는 `tripo_process_plan`, `process_tripo_asset`, `resume_tripo_processing`입니다.

## 확인된 범위

**2026-12-27에 바꾼 부분은 실제 서버로 실행하지 않았습니다.** H3.5 생성, v3.0 리그와 새 동작, 분리 문장과 색 분리, v3.5·S-v1.0 텍스처, 사용 기록으로 작업 찾기는 공식 문서와 모의 API로만 확인했습니다. 아래 실제 결과는 모두 이전 버전(v3.1 생성, v1.0 리그)으로 얻은 것입니다.

연결하지 않은 기능은 P2 계열 생성, 리토폴로지, Smart UV, 부품 보완입니다.

로컬 모의 API 테스트와 Blender 4.5.13·Godot 4.7.2를 사용하는 유지보수 smoke 검사는 통과했습니다. 이 smoke 검사는 공통 처리 파이프라인을 검사하며 유료 Tripo API 성공을 뜻하지 않습니다. Godot도 실제 에셋마다 필수인 검사가 아닙니다.

단일 이미지로 `cute-mint-zombie-tripo`를 생성해 업로드 → 원격 완료 → GLB 다운로드 → Blender 처리를 확인했으며 실제 사용량은 30크레딧이었습니다. 다음 후처리는 Tripo에서 별도로 확인한 결과이며 로컬 모델의 검증은 아닙니다:

- 분리 40크레딧: 13영역·18,984삼각형, 전체 5방향과 13개별 렌더 검토 후 새 revision에 이름 지정. 합쳐진 팔/옷·부츠/종아리 영역과 열린 절단면이 남아 독립적인 밀폐 부품 13개가 완성된 상태는 아닙니다.
- 리깅 25크레딧: 41뼈·1스킨·무가중치 정점 0개, 원래 정면·재질·높이 1m와 정지 모습 검토 통과.
- 걷기 10크레딧: 1.875초 클립 출력과 샘플 자세를 확인했지만, 원격 원본에도 발이 바닥보다 약 0.32–0.35m 아래로 내려가 지면 보행 품질 검토는 실패했습니다. API 성공과 시각 품질 승인을 구분합니다.

후처리 사용량은 합계 75크레딧이며 무료 검사들은 0이었습니다. 관찰 기록은 각 revision의 `review.json`에 남고, inspection의 최초 `semantic_review: pending`과 구분합니다. `idle`·`run` 실서버 결과는 미검증입니다.

멀티뷰 실제 생성과 TRELLIS 대비 품질·속도 비교는 아직 미검증입니다. 로컬 테스트·원격 작업 성공·시각 품질을 구분해 보고하며, 사용자가 실제 테스트를 요청한 방식마다 1회로 확인합니다.

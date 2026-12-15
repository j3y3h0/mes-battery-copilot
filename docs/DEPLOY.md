# 배포(DEPLOY)

> 가상 공장·개인 프로젝트. 실제 사내 배포 절차가 아니라, 사내 구축을 가정한 설계·점검 목록이다.

## 1. 프로필

| compose 프로필 | 뜨는 것 | LLM 프로필(`COPILOT_LLM_PROFILE`) | 언제 |
|---|---|---|---|
| `dev` | db, app | `fake`(규칙 데모 모델). `.env` 에서 `cloud` 로 바꿀 수 있다 | 개발·데모·CI |
| `onprem` | db, app-onprem, vllm(GPU), embed(TEI) | `onprem` | 사내 GPU 서버(폐쇄망) |
| `demo` | db, app-demo | `ollama`(호스트의 Ollama) | 노트북 시연 |

```sh
docker compose --profile dev up --build
```

```sh
docker compose --profile onprem up -d
```

```sh
docker compose --profile demo up --build
```

- 앱 컨테이너는 시작할 때 `alembic upgrade head` → `copilot.cli ingest`(멱등) → API 순으로 뜬다(`scripts/entrypoint.sh`). 임베딩 서버가 늦게 뜨는 환경이면 `COPILOT_INGEST_ON_START=false` 로 두고 따로 적재한다.
- 앱은 비루트 사용자(uid 10001)로 돈다. API 는 `127.0.0.1:8000` 에만 연다(앞단 리버스 프록시·TLS 는 사내 표준을 따른다).
- 운영(`COPILOT_ENV=prod`)에서는 서명 검증 키와 실제 PostgreSQL URL 이 없으면 시작하지 않고, 개발용 토큰 라우트가 없다.

## 2. 클라우드 → 사내 모델 전환 체크리스트

전환은 설정 교체이지 코드 변경이 아니다(ADR-002). 그래도 품질이 같다는 보장은 없으므로 **평가로 확인하고 바꾼다**.

1. 같은 골든셋으로 현재(클라우드) 점수를 기록한다: `eval --profile cloud --out eval/results/cloud-…`.
2. `./models` 에 LLM·임베딩 가중치를 넣고 `onprem` 프로필을 띄운다(아래 3절).
3. 임베딩 모델이 바뀌면 적재가 자동으로 다시 된다(내용 해시 + `embed_model` 기준, S-4). 차원이 다르면 `COPILOT_EMBED_DIM` 과 마이그레이션을 함께 바꾸고 `chunks` 를 비운 뒤 적재한다.
4. `eval --profile onprem --out eval/results/onprem-…` 로 다시 잰다.
5. 비교: **권한 누출 0**, 근거 검사 통과율, 대체 답 비율, 도구 선택 정확도, p95 지연. 대체 답 비율이 크게 오르면 도구 호출 형식 문제일 가능성이 높다 → `VLLM_TOOL_PARSER` 와 `tool_call_fallback`(ADR-004)을 먼저 본다.
6. 통과하면 `.env` 의 `COPILOT_LLM_PROFILE` 을 바꾸고, 리포트 두 개를 남긴다.

## 3. 폐쇄망 반입

인터넷이 없는 서버를 가정한다.

| 반입물 | 만드는 법(인터넷 되는 곳에서) | 서버에서 |
|---|---|---|
| 앱 이미지 | `docker compose --profile onprem build` → `docker save mes-battery-copilot:local -o app.tar` | `docker load -i app.tar` |
| 외부 이미지 | `pgvector/pgvector:pg16`, `vllm/vllm-openai:<태그>`, `ghcr.io/huggingface/text-embeddings-inference:<태그>` 를 `docker pull` 후 `docker save` | `docker load`. compose 의 `VLLM_IMAGE`·`TEI_IMAGE` 로 **고정 태그** 지정 |
| 모델 가중치 | 사내 승인된 모델을 내려받아 `models/<이름>/` 로 복사(라이선스·출처 검토 기록 첨부) | `./models` 에 두면 `/models` 로 읽기 전용 마운트, `HF_HUB_OFFLINE=1` |
| 파이썬 패키지 | 이미지 안에 이미 있음(`uv.lock` 고정) | 별도 반입 불필요 |

- 앱 이미지는 실행 중 인터넷을 쓰지 않는다. 형태소 분석 모델(Kiwi)도 패키지 안에 있다.
- 모델 선정 기록(정확도·지연·라이선스·출처)은 평가 리포트와 함께 남긴다. 사내 정책상 특정 출처 모델이 막히면 비교군 모델로 같은 절차를 반복한다.

## 4. 장애 시

| 증상 | 확인 | 조치 |
|---|---|---|
| `/readyz` 의 `llm=false` | vLLM 컨테이너 로그, GPU 메모리 | 모델 길이(`VLLM_MAX_MODEL_LEN`)·메모리 비율(`VLLM_GPU_MEM`) 낮추기 |
| `/v1/chat` 503 `llm_unavailable` | 모델 서버 응답 | 모델 서버 복구 전까지 조회 화면(MES)으로 안내. 코파일럿이 없어도 MES 업무는 그대로다 |
| 대체 답만 나옴 | 감사 로그 `guard_result.fallback_reason` | `guard_failed` 면 모델·프롬프트 문제, `max_steps` 면 도구 반복 호출 → 평가 리포트로 재현 |
| 검색 결과 없음 | `copilot.cli search ... --role ...` | 적재 여부(`ingest`), 역할 권한(`acl_roles`) 확인 |

## MES 로그인 연동

현재 화성 MES의 설정 예시다. MES의 `Mes__Auth__SigningKey`와 동일한 무작위 비밀값을 `COPILOT_JWT_SECRET`에 비밀 관리 시스템으로 주입한다. 최소 32자이며 개발 기본키는 사용할 수 없다. 데모 스크립트가 매번 만드는 임시 키를 쓸 때는 두 서비스에 동일한 키를 전달해야 한다.

```dotenv
COPILOT_JWT_ALGORITHMS=["HS256"]
COPILOT_JWT_ISSUER=mes-formation
COPILOT_JWT_AUDIENCE=mes-formation
COPILOT_JWT_ROLE_CLAIM=http://schemas.microsoft.com/ws/2008/06/identity/claims/role
COPILOT_JWT_ROLE_MAP={"Operator":"operator","Supervisor":"supervisor","Quality":"quality","Admin":"admin"}
```

기본 역할 클레임은 `roles`다. 위 매핑은 MES의 `Maintenance` 단독 계정을 차단한다. 해당 역할의 문서 접근 정책을 정한 뒤 필요한 경우에만 매핑을 추가한다. 외부 인증 설정 시 개발용 토큰 경로가 닫히므로 MES 로그인 응답의 `accessToken`을 Bearer 토큰으로 보내 `POST /v1/chat`을 호출한다.

RS256을 쓰는 발급자는 `COPILOT_JWT_ALGORITHMS=["RS256"]`과 `COPILOT_JWT_PUBLIC_KEY_PATH`에 읽기 전용 PEM 공개키 파일 경로를 설정한다. 발급자, 수신자, 역할 이름도 실제 발급자에 맞춘다. 키 교체 절차는 [ADR-012](DECISIONS.md)를 따른다.

# 8D 보고서 구조화 실험

가상 화성 공장의 보고서에서 설비 ID, 불량명, 홀드 셀 수, 확정 원인과 영구 대책을 추출한다.
데이터 생성과 채점은 Python 3.12 표준 라이브러리만 사용한다. 아래 명령은 `training/`에서 실행한다.

## 데이터 생성

```bash
uv run --locked python data/make_dataset.py
wc -l data/generated/*.jsonl
```

시드 42로 사례를 중복 없이 뽑아 학습 200건, 검증 50건, 시험 50건을 만든다.
각 행의 `messages`에는 지시문(system), 가상 보고서(user), 정답 JSON 문자열(assistant)이 차례로 들어 있다.
세 분할이 문장 틀과 원인 후보를 공유하므로 점수는 이 합성 데이터 안에서의 추출 성능을 나타낸다.

## GPU 실험 순서 (N-7b)

1. 별도 GPU 환경에 CUDA와 호환되는 PyTorch, Transformers, Datasets, PEFT, TRL을 준비하고 버전을 기록한다.
   [실험 설정](configs/lora.yaml)의 빈 모델 경로를 채운다. 모델의 채팅 템플릿과 대상 모듈 이름을 확인한다.
2. YAML은 실험 파라미터 목록이다. 학습 실행기는 N-7b에서 준비한다.
   JSONL을 Datasets로 읽고 `r`, `lora_alpha`, `lora_dropout`, `task_type`, `target_modules`를
   PEFT의 `LoraConfig`에 전달한다. 나머지 학습 파라미터는 TRL의 `SFTConfig`에 적용한다.
   `SFTTrainer`에서 train으로 학습하고 validation으로 체크포인트를 선택한다.
   선택한 어댑터를 `outputs/8d-lora`에 저장한다.
3. vLLM 환경에서 아래 명령으로 기반 모델과 어댑터를 함께 제공한다.
   `BASE_MODEL`에는 학습에 사용한 동일한 경로를 지정한다. 공유 환경에서는 접근을 제한한다.

```bash
vllm serve "$BASE_MODEL" --host 127.0.0.1 --served-model-name base \
  --enable-lora --max-lora-rank 16 --lora-modules "extract-8d=$PWD/outputs/8d-lora"
```

4. 세 방식 모두 같은 시험 순서와 온도 0을 사용한다. 각 시험 행의 마지막 assistant 정답은 **입력에서 제외**한다.
   프롬프트만 사용하면 `base`에 system과 user를 보낸다. RAG는 학습 보고서만 대상으로 BM25 상위 3건의
   user·assistant 쌍을 system 뒤에 추가한다. LoRA는 예시 없이 `extract-8d`에 보낸다.
5. 각 응답을 순서대로 UTF-8 JSONL 한 줄에 `{"response":"모델 원문"}` 형태로 저장한다.
   원문에 포함된 줄바꿈과 따옴표는 JSON 인코더로 이스케이프한다. 응답 실패는 빈 문자열로 남긴다.

```bash
for method in prompt rag lora; do
  uv run --locked python eval/score.py data/generated/test.jsonl "predictions/$method.jsonl"
done
```

## 결과 기록

각 값은 0~1 비율이다. JSON 객체로 읽힌 응답만 파싱 성공으로 센다. 필드별로 자료형과 값이 모두 일치해야 한다.
분모는 전체 시험 건수이며 파싱 실패와 누락 필드는 오답이다. 행 수가 다르면 채점을 중단한다.

| 방식 | JSON 객체 | 설비 ID | 불량명 | 홀드 셀 수 | 확정 원인 | 영구 대책 |
|---|---|---|---|---|---|---|
| 프롬프트만 | — | — | — | — | — | — |
| RAG 예시 3건 | — | — | — | — | — | — |
| LoRA | — | — | — | — | — | — |

아직 실측 전이다. 실행 후 모델 버전, GPU, 패키지 버전, 커밋, 어댑터 보관 경로를 표 아래에 기록한다.
가중치와 예측 원문은 커밋에서 제외한다.

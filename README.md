# mes-battery-copilot

가상 공장을 대상으로 한 개인 프로젝트입니다. [배터리 화성 MES](https://github.com/j3y3h0/mes-battery-formation)의 조회 데이터와 사내 절차서를 근거로 현장 질문에 답하는 운영 코파일럿을 개발합니다. 조치 초안은 사람이 검토하고 승인합니다.

## 개발 시작

Python 3.12와 uv를 사용합니다.

```sh
uv sync
uv run pytest
uv run ruff check .
```

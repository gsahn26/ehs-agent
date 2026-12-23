# EHS 도우미 (물류 창고)

**직접 입력해 보기 (배포):** https://ehs-warehouse-gsahn26.streamlit.app (Gemini `gemini-3.5-flash-lite` 사용. 아래 점수는 이 모델로 잰 것이 아니다. 개인정보와 실제 사고 정보는 넣지 않는다)

**분류 결과 보기 (배포):** https://ehs-agent-five.vercel.app (저장된 시험 결과와 정답률. 이 페이지에서는 새 문장을 입력할 수 없다)

현장 직원의 안전 신고와 질문을 받는 라우팅 에이전트. 실습용이며 안전수칙은 가상 문서다.

## 실행

설치할 파이썬 패키지는 없다. [Ollama](https://ollama.com)와 모델이 필요하다.

```bash
ollama pull qwen3.5:9b-mlx
```

```bash
ollama serve
```

```bash
python3 app.py
```

채팅 화면은 http://127.0.0.1:8000, 분류 목록은 http://127.0.0.1:8000/logs, 담당자 화면은 http://127.0.0.1:8000/admin 이다. 보고서는 [REPORT.md](REPORT.md).

## 평가

```bash
python3 evaluate.py
```

`holdout` 평가는 고치기를 마친 뒤 한 번만 실행한다: `python3 evaluate.py holdout`

답변 채점: `python3 grade_answers.py collect`, `check`, `grade` 순서로 실행한다.

결과 보기 전용 페이지: `python3 build_site.py`로 `docs/index.html`을 만든다. 저장된 200건 시험 결과와 정답률만 보여 주며, 새 문장은 분류하지 않는다.

## 온라인 시연 (Streamlit)

`streamlit_app.py`를 Streamlit Community Cloud에 배포한다. Secrets에 `LLM_URL`, `LLM_API_KEY`, `LLM_MODEL`(OpenAI 호환 API)을 넣는다. 보고서의 점수는 Ollama `qwen3.5:9b-mlx`로 잰 것이며, 다른 모델을 쓰는 온라인 시연의 점수는 따로 재지 않았다.

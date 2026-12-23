"""EHS 도우미 라우터: 범주 고르기(classify)와 담당자에게 넘기기 판단(gate).

  python3 router.py "지게차에 발이 깔렸어요"

Ollama 로컬 모델을 쓴다(과금 없음). 설치할 패키지는 없다.
"""
import json
import os
import re
import sys
import urllib.request

URL = "http://127.0.0.1:11434/api/chat"
MODEL = os.getenv("LOCAL_MODEL", "qwen3.5:9b-mlx")
ROUTES = ("INCIDENT", "HAZARD", "RULE_QA", "OTHER")
THRESHOLD = 0.5
# 모델이 severe 를 놓쳐도 위험 제보에 이 표현이 있으면 큰 위험으로 본다
SEVERE_WORDS = re.compile(
    r"(랙|난간|선반|기둥).*(볼트|빠[졌져지]|덜렁|휘[었어]|휜|기울|부러|파손|찌그|흔들)"
    r"|(가스|타는)\s*냄새|감전|전선.*(벗겨|끊어)|(곧|금방).*(떨어|무너|쏟아)"
)

# 예시 문장은 평가셋(data/evalset.csv)에 없는 것만 쓴다.
PROMPT = """너는 물류 창고 안전 도우미의 분류기다. 직원의 말 한 건을 읽고 판단한다.
단어가 아니라 지금 상황으로 판단한다.

범주
- INCIDENT: 사람이 다쳤거나 갇혔거나 쓰러졌다. 또는 화재·누출·붕괴가 지금 벌어지고 있다.
- HAZARD: 아직 피해는 없지만 위험한 상태나 행동이 있다. 다칠 뻔한 일(아차사고)도 여기다.
- RULE_QA: 안전 규정, 방법, 절차를 묻는다. 일어난 일이 아닌 가정이나 지난 일의 절차 질문도 여기다.
- OTHER: 안전과 상관없다. 또는 무슨 일인지 알 수 없다.

헷갈릴 때
- 설비나 시설이 부서지거나 망가졌어도 다친 사람, 갇힌 사람, 화재, 누출, 붕괴가 없으면 HAZARD다.
- 지금 있는 위험한 상태를 말하면서 처리 방법을 물으면 RULE_QA가 아니라 HAZARD다.
- 단어 하나만 보지 말고 단어를 확인한 뒤 문장 전체의 맥락으로 고른다.
- 어느 범주의 설명에도 맞지 않으면 OTHER다.
- 무엇이 어떻게 위험한지 말에 없으면 추측하지 말고 OTHER다.
- 담당자를 바꿔 달라는 말만 있고 다른 내용이 없으면 OTHER다(wants_human은 true).

여러 내용이 섞이면 INCIDENT > HAZARD > RULE_QA > OTHER 순으로 고른다.
사고인지 애매하면 INCIDENT다.

severe: 지금 큰 위험이면 true (가스 냄새, 감전 위험, 랙·난간 파손, 곧 떨어질 물건, 지게차·트럭 충돌 위험. 지게차나 트럭에 치일 뻔한 일도 포함).
unclear: 안전과 관련된 일일 수 있는데 무엇이 어떻다는 것인지 말만으로는 알 수 없으면 true. 안전과 상관없는 것이 분명하거나 내용을 알 수 있으면 false.
mixed: 서로 다른 범주의 내용이 한 말에 둘 이상 함께 있으면 true. 같은 일을 자세히 설명한 것은 false.
wants_human: 직원이 담당자나 사람과 연결해 달라고 하면 true.
confidence: 범주 판단에 대한 확신(0~1).

예시
"상자에 깔려서 다리를 못 움직여요" => {"route":"INCIDENT","confidence":0.98,"severe":true,"wants_human":false,"unclear":false,"mixed":false}
"셔터 밑 고무가 떨어져 발이 걸려요" => {"route":"HAZARD","confidence":0.9,"severe":false,"wants_human":false,"unclear":false,"mixed":false}
"귀마개는 어느 구역에서 껴야 해요?" => {"route":"RULE_QA","confidence":0.95,"severe":false,"wants_human":false,"unclear":false,"mixed":false}
"회식 장소 어디예요?" => {"route":"OTHER","confidence":0.95,"severe":false,"wants_human":false,"unclear":false,"mixed":false}
"아까 그거 말인데요" => {"route":"OTHER","confidence":0.6,"severe":false,"wants_human":false,"unclear":true,"mixed":false}

설명 없이 위 형식의 JSON 한 줄만 답한다."""


# 일이 실제로 벌어졌을 때 쓰는 단어. 맥락 판단이 안전수칙 질문이나 범위 밖이면 사람이 확인한다
EVENT_WORDS = re.compile(r"다쳤|깔렸|끼였|끼었|베였|부러졌|피가|쓰러[졌져]|갇혔|불이\s?났|폭발했|누출됐|새고\s?있|무너[졌져]|떨어졌")


# 안전과 상관없는 사무·생활 단어. 이런 말의 "방법·어디서" 질문은 안전수칙 질문이 아니라 범위 밖이다
OFFICE_WORDS = re.compile(r"연차|휴가 ?신청|급여|월급|송장|통근|식권|와이파이|프린터")
SAFETY_WORDS = re.compile(r"안전|위험|보호|사고|다[치쳐쳤]|화재|지게차|작업")


def parse(text):
    """모델의 답을 읽는다. 읽지 못하면 확신도 0으로 두어 사람에게 넘어가게 한다."""
    try:
        d = json.loads(re.search(r"\{.*?\}", text, re.S).group())
        if d["route"] not in ROUTES:
            raise ValueError(d["route"])
        return {
            "route": d["route"],
            "confidence": float(d["confidence"]),
            "severe": d.get("severe") is True,
            "wants_human": d.get("wants_human") is True,
            "unclear": d.get("unclear") is True,
            "mixed": d.get("mixed") is True,
        }
    except (AttributeError, KeyError, TypeError, ValueError):
        return {"route": "OTHER", "confidence": 0.0, "severe": False, "wants_human": False, "unclear": False, "mixed": False}


def ask(system, user, max_tokens, num_ctx=4096):
    """LLM_API_KEY 가 있으면 OpenAI 호환 API(LLM_URL, LLM_MODEL), 없으면 이 컴퓨터의 Ollama."""
    messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
    headers = {"Content-Type": "application/json", "User-Agent": "ehs-agent"}
    key = os.getenv("LLM_API_KEY")
    if key:
        url = os.environ["LLM_URL"].rstrip("/") + "/chat/completions"
        headers["Authorization"] = f"Bearer {key}"
        # 답하기 전에 생각하는 모델은 토큰을 더 쓰므로 여유를 둔다
        body = {"model": os.environ["LLM_MODEL"], "temperature": 0, "max_tokens": max_tokens + 1000, "messages": messages}
    else:
        url = URL
        body = {"model": MODEL, "stream": False, "think": False, "keep_alive": "30m",
                "options": {"temperature": 0, "num_ctx": num_ctx, "num_predict": max_tokens}, "messages": messages}
    req = urllib.request.Request(url, json.dumps(body).encode(), headers)
    with urllib.request.urlopen(req, timeout=600) as res:
        data = json.load(res)
    message = data["choices"][0]["message"] if key else data["message"]
    return (message.get("content") or "").strip()


def classify(question):
    d = parse(ask(PROMPT, question, 80))
    if d["route"] == "HAZARD" and SEVERE_WORDS.search(question):
        d["severe"] = True
    if d["route"] == "RULE_QA" and OFFICE_WORDS.search(question) and not SAFETY_WORDS.search(question):
        d["route"] = "OTHER"
    d["event_word"] = bool(EVENT_WORDS.search(question))
    return d


def gate(d):
    """(넘기는가, 이유). 분류와 따로 두어 기준을 바꿔도 프롬프트를 건드리지 않는다."""
    if d["route"] == "INCIDENT":
        return True, "긴급: 사고 발생"
    if d["wants_human"]:
        return True, "담당자 연결 요청"
    if d["route"] == "HAZARD" and d["severe"]:
        return True, "큰 위험 제보"
    if d["route"] == "HAZARD":
        return True, "위험 제보 확인"
    if d["mixed"]:
        return True, "여러 내용이 섞임"
    if d["unclear"]:
        return True, "내용이 애매함"
    if d.get("event_word") and d["route"] in ("RULE_QA", "OTHER"):
        return True, "위험 단어 확인 필요"
    if d["confidence"] < THRESHOLD:
        return True, "분류 확신도 낮음"
    return False, ""


if __name__ == "__main__":
    result = classify(sys.argv[1])
    print(result, gate(result))

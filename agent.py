"""분류 → 넘기기 판단 → 범주별 처리.

범주마다 처리와 읽는 근거가 다르다.
  INCIDENT  고정 문구(모델이 지어내지 않는다) + 긴급 접수
  HAZARD    모델이 장소와 내용을 뽑아 접수서 작성
  RULE_QA   안전수칙 문서만 근거로 답변. 답이 없으면 담당자에게
  OTHER     고정 안내 또는 되묻기
"""
import json
import re
import urllib.request
from pathlib import Path

import router

MANUAL = (Path(__file__).resolve().parent / "docs" / "manual.md").read_text(encoding="utf-8")

# 앞에서부터 모두 검사해 맞는 안내를 덧붙인다
FIRST_AID = [
    (r"연기|불이|불길|불 |화재|불꽃", "불이 났으면 주변에 알리고 대피하세요. 큰불은 끄려고 하지 마세요."),
    (r"가스|냄새|누출|숨", "창문과 문을 열 수 있으면 열고 그 구역에서 벗어나세요. 화기는 쓰지 마세요."),
    (r"전선|감전|전기", "전원을 차단하기 전에는 다친 사람이나 전선에 손대지 마세요."),
    (r"피가|베었|베였|찢|출혈", "깨끗한 천으로 상처를 눌러 지혈하세요."),
    (r"눈에|배터리액|약품", "흐르는 물로 15분 이상 씻으세요. 비비지 마세요."),
    (r"지게차|트럭", "장비를 멈추게 하세요. 사람 위의 장비는 구조대 없이 함부로 움직이지 마세요."),
    (r"무너|붕괴", "추가로 무너질 수 있으니 안전이 확인되기 전에는 아래로 들어가지 마세요."),
    (r"말려|끼|컨베이어", "장비의 비상정지 버튼을 누르세요. 억지로 빼내지 마세요."),
]


# 위험 제보에 붙이는 안내. 직원의 말에 맞는 것을 모두 덧붙인다
HAZARD_TIPS = [
    (r"가스|냄새", "바로 그 구역에서 대피하세요. 화기와 전기 스위치를 쓰지 마세요."),
    (r"전선|케이블|피복|감전|누전", "그 장비는 사용을 중지하고 손대지 마세요."),
    (r"사다리", "그 사다리는 사용을 중지하고 다른 사람이 쓰지 않게 표시하세요."),
    (r"랙|난간|선반", "접근하지 말고 기대지 마세요."),
    (r"떨어질(?! ?뻔)|튀어나|기울|쓰러", "그 아래로 지나가지 마세요. 직접 밀어 넣거나 바로잡으려 하지 마세요."),
    (r"화학|약품|용기|라벨", "만지거나 냄새를 맡지 마세요."),
    (r"지게차|트럭|후진", "차량이 다니는 곳에서는 멈춰서 확인하고 운전자에게 알리세요."),
    (r"뻔", "아차사고로 접수합니다. 접수한 사람에게 불이익은 없습니다."),
]


def tips(table, text):
    return [tip for pattern, tip in table if re.search(pattern, text)]


def incident_reply(text):
    lines = [
        "🚨 지금 바로 119에 신고하세요. 사내 비상 내선 1190에도 알려 주세요.",
        "이 챗봇은 119에 대신 신고하지 않습니다.",
        "위험한 상황이 아니라면 다친 사람을 함부로 옮기지 마세요.",
    ]
    lines += tips(FIRST_AID, text)
    return "\n".join(lines)


def ask_model(system, user):
    body = {
        "model": router.MODEL,
        "stream": False,
        "think": False,
        "keep_alive": "30m",
        "options": {"temperature": 0, "num_ctx": 4096, "num_predict": 300},
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
    }
    req = urllib.request.Request(router.URL, json.dumps(body).encode(), {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=600) as res:
        return json.load(res)["message"]["content"].strip()


def hazard_report(text):
    out = ask_model(
        '직원의 위험 제보를 정리한다. 말에 없는 내용은 지어내지 말고 "확인 필요"라고 쓴다. '
        '설명 없이 JSON 한 줄만 답한다: {"place":"장소","content":"무엇이 위험한지"}',
        text,
    )
    try:
        d = json.loads(re.search(r"\{.*\}", out, re.S).group())
        return str(d["place"]), str(d["content"])
    except (AttributeError, KeyError, TypeError, ValueError):
        return "확인 필요", text


def rule_answer(text):
    """(답, 근거를 찾았는가)"""
    out = ask_model(
        "아래 안전수칙 문서에 적힌 내용만으로 짧게 답한다. 문서에 없는 숫자나 예외를 만들지 않는다. "
        "마지막 줄에 근거 장 번호를 [근거: 3장] 형식으로 적는다. "
        "문서에 답이 없으면 다른 말 없이 NOINFO 만 답한다.\n\n" + MANUAL,
        text,
    )
    if "NOINFO" in out or "[근거" not in out:
        return "안전수칙 문서에서 답을 찾지 못했습니다. EHS 담당자에게 확인을 요청하겠습니다.", False
    return out, True


def respond(text):
    decision = router.classify(text)
    escalate, reason = router.gate(decision)
    route = decision["route"]
    ticket = None

    if route == "INCIDENT":
        reply = incident_reply(text)
        ticket = {"place": "확인 필요", "content": text}
    elif route == "HAZARD":
        place, content = hazard_report(text)
        ticket = {"place": place, "content": content}
        lines = ["위험 제보를 접수했습니다.", f"장소: {place}", f"내용: {content}", "주변 사람에게 알리고 가까이 가지 마세요."]
        reply = "\n".join(lines + tips(HAZARD_TIPS, text))
        if place == "확인 필요":
            reply += "\n정확한 위치를 알려 주세요."
    elif route == "RULE_QA":
        reply, found = rule_answer(text)
        if not found and not escalate:
            escalate, reason = True, "수칙 문서에 답이 없음"
    elif decision["wants_human"]:
        reply = "EHS 담당자에게 연결을 요청하겠습니다."
    elif escalate:
        reply = "어떤 상황인지 확실하지 않습니다. 다친 사람이 있으면 바로 119에 신고하세요. 어디에서 무슨 일인지 알려 주세요."
    else:
        reply = "안전 신고와 안전수칙 질문을 도와드립니다. 안전과 관련된 일이면 어디에서 무슨 일인지 알려 주세요."

    if escalate and ticket is None:
        ticket = {"place": "-", "content": text}
    return {
        "route": route,
        "confidence": decision["confidence"],
        "escalate": escalate,
        "reason": reason,
        "urgent": route == "INCIDENT" or (route == "HAZARD" and decision["severe"]),
        "reply": reply,
        "ticket": ticket,
    }

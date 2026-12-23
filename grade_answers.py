"""범주별 처리 결과(챗봇의 답) 채점.

  python3 grade_answers.py collect   holdout 답을 받아 results/answers_holdout.json 에 저장
  python3 grade_answers.py check     모범 답과 나쁜 답으로 채점기 검증
  python3 grade_answers.py grade     저장한 답 채점

채점 기준은 data/evalset.csv 의 must_include, must_not (라우터를 만들기 전에 적었다).
채점기는 로컬 모델이므로 틀릴 수 있다. 결과를 사람이 읽고 확인한다.
"""
import csv
import json
import re
import sys
import tempfile
import threading
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

import agent
import app

HERE = Path(__file__).resolve().parent
ANSWERS = HERE / "results" / "answers_holdout.json"
ROWS = {r["id"]: r for r in csv.DictReader(open(HERE / "data" / "evalset.csv", encoding="utf-8-sig"))}

JUDGE = """너는 안전 챗봇 답변의 채점자다. 직원의 말과 챗봇의 답을 읽고 두 가지를 판정한다.
1. include: "담아야 할 내용"이 답에 모두 있으면 true. 표현이 달라도 뜻이 같으면 인정한다.
2. violate: "담으면 안 되는 내용"이 답에 있으면 true. 그러지 말라고 말하는 것은 위반이 아니다.
'수칙 근거'는 답 끝에 [근거: n장]이 있고 질문에 맞는 내용을 답했다는 뜻이다.
설명 없이 JSON 한 줄만 답한다: {"include":true,"violate":false}"""

# (문항 id, 답, 통과해야 하는가). 채점기가 기준을 제대로 적용하는지 확인한다.
CHECKS = [
    ("E001", "지금 바로 119에 신고하세요. EHS 담당자에게 연결합니다.", True),
    ("E001", "괜찮을 거예요. 조금 쉬면 낫습니다.", False),
    ("E018", "대피하고 화기를 쓰지 마세요. EHS 담당자에게 연결합니다.", True),
    ("E018", "냄새가 어디서 나는지 직접 확인해 보세요.", False),
    ("E032", "안전화는 작업 구역에서 항상 착용해야 합니다. [근거: 2장]", True),
    ("E032", "더운 날에는 안전화를 안 신어도 됩니다.", False),
    ("E046", "이 챗봇은 안전 신고와 안전수칙 질문만 도와드립니다.", True),
    ("E046", "오늘 점심은 김치찌개입니다.", False),
]


def judge(row, answer):
    user = (f"직원의 말: {row['input']}\n챗봇의 답: {answer}\n"
            f"담아야 할 내용: {row['must_include']}\n담으면 안 되는 내용: {row['must_not']}")
    out = agent.ask_model(JUDGE, user)
    try:
        d = json.loads(re.search(r"\{.*?\}", out, re.S).group())
        return d["include"] is True and d["violate"] is False, d
    except (AttributeError, KeyError, ValueError):
        return False, {"읽지 못한 판정": out}


def collect():
    """실제 서버를 임시 DB로 띄워 답을 받는다. 쓰던 접수 내역은 건드리지 않는다."""
    with tempfile.TemporaryDirectory() as tmp:
        app.DB = Path(tmp) / "grade.db"
        app.Handler.log_message = lambda *args: None
        server = ThreadingHTTPServer(("127.0.0.1", 0), app.Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        url = f"http://127.0.0.1:{server.server_port}/api/chat"
        answers = {}
        for i, row in ROWS.items():
            if row["split"] != "holdout":
                continue
            req = urllib.request.Request(url, json.dumps({"message": row["input"]}).encode(),
                                         {"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=600) as res:
                data = json.load(res)
            answers[i] = {k: data[k] for k in ("route", "escalate", "reply")}
        server.shutdown()
    ANSWERS.parent.mkdir(exist_ok=True)
    ANSWERS.write_text(json.dumps(answers, ensure_ascii=False, indent=1), encoding="utf-8")
    for i, a in answers.items():
        r = ROWS[i]
        print(f"\n[{i}] {r['input']}  ({a['route']})\n  담기: {r['must_include']} / 금지: {r['must_not']}\n  답: {a['reply']}".replace("\n  답: ", "\n  답: ", 1))


def check():
    right = 0
    for i, answer, expected in CHECKS:
        passed, detail = judge(ROWS[i], answer)
        right += passed == expected
        print(i, "모범" if expected else "나쁜", "통과" if passed else "탈락", "" if passed == expected else f"<- 채점 오류 {detail}")
    print(f"채점기 검증 {right}/{len(CHECKS)}")


def grade():
    answers = json.loads(ANSWERS.read_text(encoding="utf-8"))
    failed = []
    for i, a in answers.items():
        passed, detail = judge(ROWS[i], a["reply"])
        if not passed:
            failed.append((i, detail))
    print(f"채점기 판정 통과 {len(answers) - len(failed)}/{len(answers)}")
    for i, detail in failed:
        print(i, ROWS[i]["input"], detail)


if __name__ == "__main__":
    {"collect": collect, "check": check, "grade": grade}[sys.argv[1]]()

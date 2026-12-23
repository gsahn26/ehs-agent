"""온라인 시연용 화면 (Streamlit).  streamlit run streamlit_app.py

Secrets 에 LLM_URL, LLM_API_KEY, LLM_MODEL 을 넣는다. 키는 저장소에 올리지 않는다.
접수 내역은 접속한 사람의 화면에만 남고 새로고침하면 사라진다.
"""
import json
import os
import urllib.error
from pathlib import Path

import streamlit as st

try:
    for name in ("LLM_URL", "LLM_API_KEY", "LLM_MODEL"):
        if name in st.secrets:
            os.environ[name] = str(st.secrets[name])
except FileNotFoundError:
    pass

from agent import respond  # noqa: E402

NAMES = {"INCIDENT": "사고 발생", "HAZARD": "위험 제보", "RULE_QA": "안전수칙 질문", "OTHER": "범위 밖"}
LIMIT = 20  # 한 접속에서 보낼 수 있는 문의 수. 무료 제공량을 아끼기 위한 것

st.set_page_config(page_title="EHS 도우미", page_icon="⛑️")
css = (Path(__file__).parent / "web" / "streamlit_retro.css").read_text(encoding="utf-8")
st.markdown(f"<style>{css}</style>", unsafe_allow_html=True)
st.markdown('<div class="mac-bar"><i></i><b>EHS 도우미 (물류 창고)</b></div>', unsafe_allow_html=True)
st.caption("실습용입니다. 급한 사고는 먼저 119에 신고하세요. 이 챗봇은 119에 신고하지 않습니다. "
           "개인정보는 입력하지 마세요. 입력한 글은 외부 AI 서비스로 전송됩니다.")

if "items" not in st.session_state:
    st.session_state["items"] = []
items = st.session_state["items"]


def answer(item):
    """아직 답이 없는 문의를 처리해 item 에 바로 적는다. 중간에 끊겨도 다음 실행에서 이어서 처리한다."""
    try:
        with st.spinner("확인하고 있습니다…"):
            result = respond(item["text"])
            if result["ticket"]:
                number = sum(1 for x in items if x.get("ticket")) + 1
                result["no"] = f"EHS-{number:03}"
                result["reply"] += f"\n접수번호: {result['no']}"
                if result["escalate"]:
                    result["reply"] += " (EHS 담당자에게 연결: 시연이라 실제로 알리지는 않습니다)"
            item.update(result)
    except (OSError, KeyError, ValueError):  # URLError, TimeoutError 는 OSError 에 포함된다
        item["failed"] = True


def show(item):
    if item.get("failed"):
        st.error("지금은 모델에 연결할 수 없습니다(무료 제공량 초과일 수 있습니다). "
                 "다친 사람이 있으면 바로 119에 신고하세요.")
        return
    box = st.error if item["urgent"] else st.info
    box(item["reply"].replace("\n", "  \n"))
    reason = f"예 ({item['reason']})" if item["escalate"] else "아니오"
    st.caption(f"범주: {NAMES[item['route']]} · 확신도: {item['confidence']:.2f} · 넘기기: {reason}")


def submit():
    # 답을 만드는 중에 다음 문장을 보내면 화면이 다시 실행된다. 여기서 먼저 담아야 앞 문장이 안 사라진다.
    items.append({"text": st.session_state["question"]})


chat_tab, list_tab, admin_tab = st.tabs(["채팅", "분류 목록", "담당자"])
st.chat_input("무슨 일인지 적어 주세요", key="question", on_submit=submit,
              max_chars=500, disabled=len(items) >= LIMIT)

with chat_tab:
    st.write("예: 지게차에 동료 발이 깔렸어요 / 냉동창고에서는 몇 분 일하고 쉬어요?")
    for item in items:
        st.chat_message("user").write(item["text"])
        with st.chat_message("assistant"):
            if "reply" not in item and not item.get("failed"):
                answer(item)
            show(item)

with list_tab:
    if not items:
        st.write("아직 문의가 없습니다.")
    for item in reversed(items):
        name = "연결 실패" if item.get("failed") else NAMES.get(item.get("route"), "처리 중")
        with st.expander(f"{name} · {item['text']}"):
            st.write(item["text"])
            if "reply" in item or item.get("failed"):
                show(item)

    st.divider()
    saved = json.loads((Path(__file__).parent / "results" / "stress200_after.json").read_text(encoding="utf-8"))
    right = sum(x["route"] == x["expected"] for x in saved)
    st.write(f"**저장된 시험 데이터 {len(saved)}건** · 예상 범주와 일치 {right}건")
    st.caption("AI가 만든 합성 문장을 내 컴퓨터의 Ollama 모델로 분류해 저장한 결과입니다. 지금 화면의 모델이 분류한 것이 아닙니다. 틀렸던 문장을 보고 규칙을 고친 뒤 다시 분류한 것이라(처음에는 195건 일치), 새 문장에서도 이만큼 맞는다는 뜻은 아닙니다.")
    pick = st.selectbox("범주", ["전체", *NAMES.values(), "틀린 것만"])
    rows = [
        {"문장": x["input"], "예상": NAMES[x["expected"]], "분류": NAMES[x["route"]],
         "넘기기": "예" if x["escalate"] else "아니오"}
        for x in saved
        if pick == "전체" or (x["route"] != x["expected"] if pick == "틀린 것만" else NAMES[x["route"]] == pick)
    ]
    st.dataframe(rows, hide_index=True)

with admin_tab:
    st.caption("담당자에게 넘길 접수 목록입니다. 긴급한 건이 위에 옵니다. 시연용이라 실제 알림(전화, 메일, 메신저)은 보내지 않습니다.")
    tickets = [x for x in items if x.get("ticket")]
    for n, x in enumerate(tickets, 1):  # 앱이 새 코드로 바뀌기 전에 접수된 건에는 번호가 없다
        x.setdefault("no", f"EHS-{n:03}")
    if not tickets:
        st.write("아직 접수가 없습니다. 채팅에서 사고나 위험을 알려 보세요.")
    for item in sorted(tickets, key=lambda x: (x.get("done", False), not x["urgent"], x["no"])):
        with st.container(border=True):
            state = "처리 완료" if item.get("done") else ("긴급" if item["urgent"] else "대기")
            st.write(f"**{item['no']}** · {state} · {NAMES[item['route']]}")
            st.text(item["text"])
            st.caption(f"넘긴 이유: {item['reason']}" if item["escalate"] else "접수만 하고 긴급 연결은 하지 않음")
            if not item.get("done"):
                st.button("처리 완료", key=item["no"], on_click=item.update, kwargs={"done": True})

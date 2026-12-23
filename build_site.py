"""보기 전용 결과 페이지(docs/index.html)를 만든다.  python3 build_site.py

시험 결과 파일(results/stress200.json)만 넣는다. 접수 DB의 문의는 넣지 않는다.
"""
import json
import shutil
from pathlib import Path

HERE = Path(__file__).resolve().parent
rows = json.loads((HERE / "results" / "stress200.json").read_text(encoding="utf-8"))
data = json.dumps(rows, ensure_ascii=False).replace("<", "\\u003c")

PAGE = """<!doctype html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>EHS 도우미 분류 결과</title>
<link rel="stylesheet" href="retro.css">
<style>table{width:100%;border-collapse:collapse;margin:8px 0}th,td{border:1px solid #000;padding:4px 8px;text-align:left}h2{font-size:15px;margin:20px 0 4px}.scroll{overflow-x:auto}</style>
</head>
<body>
<div class="window">
<div class="titlebar"><span class="close"></span><b>EHS 도우미 분류 결과</b></div>
<div class="content">
<p>물류 창고 안전 신고와 질문을 네 범주로 나누는 라우팅 에이전트의 <b>저장된 시험 결과</b>입니다. 이 페이지에서는 새 문장을 분류할 수 없습니다.
<a href="https://github.com/gsahn26/ehs-agent">코드와 보고서</a></p>

<h2>정답률</h2>
<div class="scroll"><table>
<tr><th>측정</th><th>결과</th></tr>
<tr><td>holdout 30건 분류 (고친 뒤 한 번만 측정)</td><td><b>100% (30/30), macro F1 1.000</b></td></tr>
<tr><td>조정용 30건 분류, 고치기 전 → 후</td><td>86.7% → 96.7% (29/30)</td></tr>
<tr><td>추가 시험 200건 분류</td><td>97.5% (195/200)</td></tr>
<tr><td>holdout 30건 챗봇 답변 채점</td><td>86.7% (26/30)</td></tr>
</table></div>
<p>주의: 모두 AI가 만든 <b>합성 문장</b>이며, 규칙과 문장을 같은 AI가 만들었습니다. 실제 현장의 정확도는 이보다 낮을 수 있습니다.
200건은 문장 100개에 앞말만 바꿔 만든 것입니다. holdout에서는 넘기지 않아도 될 4건을 담당자에게 넘겼습니다.</p>

<h2>추가 시험 200건</h2>
<nav id="filters"></nav>
<div id="list"></div>
</div>
</div>
<script>
const NAMES = {INCIDENT: "사고 발생", HAZARD: "위험 제보", RULE_QA: "안전수칙 질문", OTHER: "범위 밖"};
const rows = __DATA__;
let filter = "";

function el(tag, text, cls) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (cls) node.className = cls;
  return node;
}
function match(r, key) {
  return !key || (key === "WRONG" ? r.route !== r.expected : r.route === key);
}
function draw() {
  filters.replaceChildren(...["", ...Object.keys(NAMES), "WRONG"].map((key) => {
    const name = key === "WRONG" ? "틀린 것" : key ? NAMES[key] : "전체";
    const b = el("button", `${name} ${rows.filter((r) => match(r, key)).length}`, key === filter ? "on" : "");
    b.onclick = () => { filter = key; draw(); };
    return b;
  }));
  list.replaceChildren(...rows.filter((r) => match(r, filter)).map((r) => {
    const box = el("details");
    const head = el("summary");
    head.append(el("span", NAMES[r.route], "tag"), el("span", r.input, "one"), el("span", r.route === r.expected ? "일치" : "틀림", "time"));
    const body = el("div", undefined, "body");
    body.append(el("h4", "전체 문의 내용"), el("div", r.input), el("h4", "분류 정보"),
      el("div", `분류: ${NAMES[r.route]} · 예상: ${NAMES[r.expected]} · 담당자에게 넘김: ${r.escalate ? "예" : "아니오"}`));
    box.append(head, body);
    return box;
  }));
}
draw();
</script>
</body>
</html>
"""

(HERE / "docs" / "index.html").write_text(PAGE.replace("__DATA__", data), encoding="utf-8")
shutil.copy(HERE / "web" / "retro.css", HERE / "docs" / "retro.css")
print(f"docs/index.html 작성: {len(rows)}건")

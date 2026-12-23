"""EHS 도우미 백엔드.

  python3 app.py      http://127.0.0.1:8000 (채팅), /admin (담당자 화면)

이 컴퓨터에서만 접속할 수 있다. 로그인 기능이 없으므로 외부에 공개하지 않는다.
"""
import json
import sqlite3
import urllib.error
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from agent import respond

HERE = Path(__file__).resolve().parent
DB = HERE / "data" / "tickets.db"
PAGES = {"/": "index.html", "/admin": "admin.html", "/logs": "logs.html"}


def db():
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    con.execute(
        "CREATE TABLE IF NOT EXISTS tickets (id INTEGER PRIMARY KEY, created TEXT, text TEXT, route TEXT,"
        " place TEXT, content TEXT, urgent INTEGER, escalated INTEGER, reason TEXT, done INTEGER DEFAULT 0)"
    )
    con.execute(
        "CREATE TABLE IF NOT EXISTS logs (id INTEGER PRIMARY KEY, created TEXT, text TEXT, route TEXT,"
        " confidence REAL, urgent INTEGER, escalated INTEGER, reason TEXT, reply TEXT)"
    )
    return con


def log(text, result):
    """접수하지 않는 문의까지 모두 남겨 분류가 맞는지 확인할 수 있게 한다."""
    con = db()
    with con:
        con.execute(
            "INSERT INTO logs (created, text, route, confidence, urgent, escalated, reason, reply)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (datetime.now().strftime("%m-%d %H:%M"), text, result["route"], result["confidence"],
             result["urgent"], result["escalate"], result["reason"], result["reply"]),
        )
    con.close()


def save(text, result):
    """(접수번호, 이미 접수한 건인가). 처리 전인 같은 신고는 새로 만들지 않는다."""
    con = db()
    with con:
        old = con.execute("SELECT id FROM tickets WHERE text = ? AND done = 0", (text,)).fetchone()
        if old:
            return f"EHS-{old['id']:03}", True
        cur = con.execute(
            "INSERT INTO tickets (created, text, route, place, content, urgent, escalated, reason)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (datetime.now().strftime("%m-%d %H:%M"), text, result["route"], result["ticket"]["place"],
             result["ticket"]["content"], result["urgent"], result["escalate"], result["reason"]),
        )
    con.close()
    return f"EHS-{cur.lastrowid:03}", False


class Handler(BaseHTTPRequestHandler):
    def send(self, status, body, kind="application/json"):
        data = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", f"{kind}; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path in PAGES:
            return self.send(200, (HERE / "web" / PAGES[self.path]).read_bytes(), "text/html")
        if self.path == "/retro.css":
            return self.send(200, (HERE / "web" / "retro.css").read_bytes(), "text/css")
        if self.path == "/api/logs":
            con = db()
            rows = con.execute("SELECT * FROM logs ORDER BY id DESC LIMIT 500").fetchall()
            con.close()
            return self.send(200, [dict(r) for r in rows])
        if self.path == "/api/tickets":
            con = db()
            rows = con.execute("SELECT * FROM tickets ORDER BY done, urgent DESC, escalated DESC, id DESC").fetchall()
            con.close()
            return self.send(200, [dict(r) for r in rows])
        self.send(404, {"error": "없는 주소입니다"})

    def do_POST(self):
        # JSON 요청만 받는다. 다른 웹사이트의 폼 전송을 막는다.
        if not self.headers.get("Content-Type", "").startswith("application/json"):
            return self.send(415, {"error": "JSON 요청만 받습니다"})
        try:
            length = int(self.headers.get("Content-Length", 0))
            if not 0 < length <= 4000:
                raise ValueError
            body = json.loads(self.rfile.read(length))
            if self.path == "/api/chat":
                text = body["message"].strip()
                if not text:
                    raise ValueError
            elif self.path == "/api/done":
                ticket_id = int(body["id"])
            else:
                return self.send(404, {"error": "없는 주소입니다"})
        except (ValueError, KeyError, TypeError, AttributeError):
            return self.send(400, {"error": "요청을 읽을 수 없습니다"})

        if self.path == "/api/done":
            con = db()
            with con:
                con.execute("UPDATE tickets SET done = 1 WHERE id = ?", (ticket_id,))
            con.close()
            return self.send(200, {"ok": True})

        try:
            result = respond(text)
        except (urllib.error.URLError, TimeoutError):
            return self.send(503, {"error": "모델에 연결할 수 없습니다. 다친 사람이 있으면 바로 119에 신고하세요."})
        if result["ticket"]:
            number, again = save(text, result)
            label = "이미 접수한 건입니다" if again else "접수번호"
            result["reply"] += f"\n{label}: {number}"
            if result["escalate"]:
                result["reply"] += " (EHS 담당자에게 연결)"
        log(text, result)
        self.send(200, result)


if __name__ == "__main__":
    print("http://127.0.0.1:8000", flush=True)
    ThreadingHTTPServer(("127.0.0.1", 8000), Handler).serve_forever()

"""Leaderboard server for the daily run. Standard library only.

GET  /board?day=YYYY-MM-DD      -> top 50 [{name, score}]
POST /score {day, name, score, centres, device} -> one row per device per day (first one counts)

Usage: python3 server.py [port]      (listens on 127.0.0.1 only; put a tunnel in front to publish)
       python3 server.py --check     (self-test, no network)
"""
import json, re, sqlite3, sys, time
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

ORIGIN = "https://hanpan-games.github.io"   # the only page allowed to call this from a browser
DAY = re.compile(r"\d{4}-\d{2}-\d{2}")
# shortcut: scores are trusted as sent; replay the taps on the server when someone starts cheating
MAX_SCORE = 2000
PER_MINUTE = 20                                # posts per IP per minute
hits = {}


def korea_today():
    return (datetime.now(timezone.utc) + timedelta(hours=9)).strftime("%Y-%m-%d")


def open_db(path):
    db = sqlite3.connect(path, check_same_thread=False)
    db.execute("create table if not exists score(day text, device text, name text, score int, centres int, at real, primary key(day, device))")
    return db


def clean(body, today):
    """Return a row tuple, or None when the post is not acceptable."""
    try:
        day, name, device = body["day"], str(body["name"]).strip(), str(body["device"])
        score, centres = int(body["score"]), int(body["centres"])
    except (KeyError, TypeError, ValueError):
        return None
    name = "".join(c for c in name if c.isprintable())[:10]
    # centre hits are worth 2 points each, so they can never exceed half the score
    if day != today or not name or not (8 <= len(device) <= 64) or not (0 <= score <= MAX_SCORE) or not (0 <= centres * 2 <= score):
        return None
    return day, device, name, score, centres, time.time()


def allowed(ip, now):
    recent = [t for t in hits.get(ip, []) if now - t < 60]
    hits[ip] = recent + [now]
    return len(recent) < PER_MINUTE


class Handler(BaseHTTPRequestHandler):
    db = None

    def send(self, code, obj):
        data = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Access-Control-Allow-Origin", ORIGIN)
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_OPTIONS(self):
        self.send(200, {})

    def do_GET(self):
        url = urlparse(self.path)
        day = parse_qs(url.query).get("day", [""])[0]
        if url.path != "/board" or not DAY.fullmatch(day):
            return self.send(404, {"error": "not found"})
        rows = self.db.execute("select name, score from score where day=? order by score desc, at limit 50", (day,)).fetchall()
        self.send(200, [{"name": n, "score": s} for n, s in rows])

    def do_POST(self):
        size = int(self.headers.get("Content-Length") or 0)
        if urlparse(self.path).path != "/score" or not 0 < size < 1000:
            return self.send(404, {"error": "not found"})
        if not allowed(self.client_address[0], time.time()):
            return self.send(429, {"error": "too many"})
        try:
            row = clean(json.loads(self.rfile.read(size)), korea_today())
        except ValueError:
            row = None
        if not row:
            return self.send(400, {"error": "bad score"})
        with self.db:
            self.db.execute("insert or ignore into score values(?,?,?,?,?,?)", row)
        self.send(200, {"ok": True})

    def log_message(self, *a):
        pass


if __name__ == "__main__":
    if "--check" in sys.argv:
        ok = {"day": "2026-12-14", "name": " 명준\n ", "score": 20, "centres": 5, "device": "x" * 36}
        assert clean(ok, "2026-12-14")[2] == "명준"
        assert clean({**ok, "day": "2026-12-13"}, "2026-12-14") is None          # only today's run
        assert clean({**ok, "centres": 11}, "2026-12-14") is None                # more centre hits than the score allows
        assert clean({**ok, "score": 99999}, "2026-12-14") is None
        assert clean({**ok, "name": "  "}, "2026-12-14") is None
        assert clean({"day": "2026-12-14"}, "2026-12-14") is None
        assert [allowed("a", 0) for _ in range(PER_MINUTE + 1)][-1] is False
        print("server self-test ok")
        sys.exit()
    Handler.db = open_db(Path(__file__).parent / "scores.db")
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 63255
    ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()

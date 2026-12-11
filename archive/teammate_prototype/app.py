"""Run Housing Policy Navigator on this computer."""
from __future__ import annotations

import argparse
import json
import os
import sqlite3
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import agent
import warehouse

ROOT = Path(__file__).resolve().parent
ASSETS = {
    "/": (ROOT / "web/index.html", "text/html; charset=utf-8"),
    "/style.css": (ROOT / "web/style.css", "text/css; charset=utf-8"),
    "/navigator.js": (ROOT / "web/navigator.js", "text/javascript; charset=utf-8"),
}
MAX_REQUEST_BYTES = 8_192


def make_handler(database: Path):
    class NavigatorHandler(BaseHTTPRequestHandler):
        def log_message(self, format, *args):
            pass

        def local_request(self):
            host = f"127.0.0.1:{self.server.server_port}"
            localhost = f"localhost:{self.server.server_port}"
            supplied_host = self.headers.get("Host")
            origin = self.headers.get("Origin")
            return supplied_host in {host, localhost} and origin in {
                None, f"http://{supplied_host}"
            }

        def send_content(self, body, media_type, status=200):
            self.send_response(status)
            self.send_header("Content-Type", media_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header(
                "Content-Security-Policy",
                "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; "
                "form-action 'self'; object-src 'none'",
            )
            self.end_headers()
            self.wfile.write(body)

        def send_json(self, payload, status=200):
            self.send_content(
                json.dumps(payload, ensure_ascii=False).encode("utf-8"),
                "application/json; charset=utf-8",
                status,
            )

        def do_GET(self):
            if not self.local_request():
                self.send_json({"error": "Open the address printed by the app."}, 403)
                return
            address = urlsplit(self.path)
            path = address.path
            if path in ASSETS:
                file, media_type = ASSETS[path]
                self.send_content(file.read_bytes(), media_type)
            elif path == "/api/reports":
                event_set = parse_qs(address.query).get("events", ["synthetic"])[0]
                if event_set not in ("synthetic", "demo"):
                    self.send_json({"error": "Choose a report data set."}, 400)
                    return
                try:
                    self.send_json(warehouse.reports(database, event_set=event_set))
                except (sqlite3.Error, ValueError):
                    self.send_json({"error": "The warehouse is unavailable. Rebuild it and try again."}, 503)
            elif path == "/api/evaluation":
                file = ROOT / "evaluation/results.json"
                if file.is_file():
                    self.send_content(file.read_bytes(), "application/json; charset=utf-8")
                else:
                    self.send_json({"error": "Run evaluate.py to generate results."}, 404)
            elif path == "/api/settings":
                self.send_json({"model_available": bool(os.getenv("OPENAI_API_KEY", "").strip())})
            else:
                self.send_json({"error": "Page unavailable."}, 404)

        def do_POST(self):
            if not self.local_request():
                self.send_json({"error": "Open the address printed by the app."}, 403)
                return
            if urlsplit(self.path).path != "/api/answer":
                self.send_json({"error": "Page unavailable."}, 404)
                return
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if not 0 < length <= MAX_REQUEST_BYTES:
                    raise ValueError
                if self.headers.get_content_type() != "application/json":
                    raise ValueError
                payload = json.loads(self.rfile.read(length))
                if not isinstance(payload, dict):
                    raise ValueError
                question = payload.get("question")
                scope = payload.get("scope")
                use_model = payload.get("use_model", False)
                record_demo = payload.get("record_demo", False)
                if (
                    not isinstance(question, str)
                    or not 1 <= len(question.strip()) <= 500
                    or scope not in ("MA", "BOSTON")
                    or type(use_model) is not bool
                    or type(record_demo) is not bool
                ):
                    raise ValueError
            except (ValueError, UnicodeError):
                self.send_json({"error": "Choose a location and enter 1–500 characters."}, 400)
                return
            result = agent.answer(database, question, scope=scope, use_model=use_model)
            if record_demo:
                result["demo_status"] = "topic_missing"
                if result["topic"] in warehouse.TOPICS:
                    try:
                        warehouse.record_event(
                            database, topic=result["topic"], jurisdiction=scope,
                            outcome=result["outcome"],
                        )
                        result["demo_status"] = "recorded"
                    except sqlite3.Error:
                        result["demo_status"] = "unavailable"
            self.send_json(result)

    return NavigatorHandler


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765, help="Local port (default 8765)")
    parser.add_argument("--db", type=Path, default=warehouse.DEFAULT_DB)
    args = parser.parse_args()
    if not args.db.is_file():
        warehouse.build(args.db)
    with ThreadingHTTPServer(("127.0.0.1", args.port), make_handler(args.db)) as server:
        print(f"Housing Policy Navigator: http://127.0.0.1:{server.server_port}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            print("\nStopped Housing Policy Navigator.")


if __name__ == "__main__":
    main()

"""The web server: serves the chat page and the /api/ask endpoint.

Run locally:   flask --app app.main run
On the server: gunicorn behind nginx (see infra/user-data.sh.tpl)
"""

import logging
import threading
import time
from collections import defaultdict, deque

from flask import Flask, jsonify, request, send_from_directory

from .assistant import AIError, assistant_from_env
from .swedavia import client_from_env

MAX_QUESTION_LENGTH = 300
PER_IP_PER_MINUTE = 6      # one visitor cannot spend all the AI credits
TOTAL_PER_DAY = 300        # hard ceiling for the whole site

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("flightask")


class RateLimiter:
    """Simple in-memory limits. Fine for one small server."""

    def __init__(self, per_ip_per_minute, total_per_day):
        self.per_ip = per_ip_per_minute
        self.per_day = total_per_day
        self.hits = defaultdict(deque)
        self.day = time.strftime("%Y-%m-%d")
        self.today = 0
        self.lock = threading.Lock()

    def allow(self, ip, now=None):
        now = now or time.time()
        with self.lock:
            if time.strftime("%Y-%m-%d") != self.day:
                self.day, self.today = time.strftime("%Y-%m-%d"), 0
            if self.today >= self.per_day:
                return False
            hits = self.hits[ip]
            while hits and now - hits[0] > 60:
                hits.popleft()
            if len(hits) >= self.per_ip:
                return False
            hits.append(now)
            self.today += 1
            return True


def create_app(assistant=None):
    app = Flask(__name__, static_folder="static")
    limiter = RateLimiter(PER_IP_PER_MINUTE, TOTAL_PER_DAY)
    state = {"assistant": assistant}

    def get_assistant():
        # Created on first use, so the page loads even if AWS is not reachable yet.
        if state["assistant"] is None:
            state["assistant"] = assistant_from_env(client_from_env())
        return state["assistant"]

    @app.get("/")
    def index():
        return send_from_directory(app.static_folder, "index.html")

    @app.get("/health")
    def health():
        return jsonify(status="ok")

    @app.post("/api/ask")
    def ask():
        body = request.get_json(silent=True) or {}
        question = str(body.get("question", "")).strip()
        if not question:
            return jsonify(error="Write a question first."), 400
        if len(question) > MAX_QUESTION_LENGTH:
            return jsonify(error=f"Keep the question under {MAX_QUESTION_LENGTH} characters."), 400

        ip = request.headers.get("X-Real-IP", request.remote_addr)
        if not limiter.allow(ip):
            return jsonify(error="Too many questions right now. Wait a minute and try again."), 429

        try:
            answer, tool_calls = get_assistant().ask(question)
        except AIError as exc:
            return jsonify(error=str(exc)), 503
        except Exception:
            log.exception("ask failed")
            return jsonify(error="The assistant is not available right now. Try again later."), 503

        log.info("question=%r lookups=%s", question[:80], tool_calls)
        return jsonify(answer=answer, lookups=tool_calls)

    return app


app = create_app()

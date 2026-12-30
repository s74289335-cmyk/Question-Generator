"""Zero-dependency local web app for Questioneria.

Serves the generation dashboard, session-isolated REST API, PDF question sheets
and deployable quiz using only the Python standard library. Each browser gets
its own session cookie so several people can use it at the same time.
"""

from __future__ import annotations

import json
import re
import threading
import uuid
from dataclasses import asdict
from http import HTTPStatus
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Dict, Optional
from urllib.parse import parse_qs, urlparse

from .domain_specs import DOMAIN_KEYS, DOMAIN_SPECS
from .pdf import build_pdf
from .pipeline import BatchResult, GenerationPipeline, save_batch

UI_DIR = Path(__file__).parent / "ui"
SID_RE = re.compile(r"^[a-f0-9]{16}$")
MAX_SESSIONS = 40
MAX_PDF_QUESTIONS = 100


class QuestioneriaState:
    """Per-session batch results with a root fallback for CLI-generated quizzes."""

    def __init__(self, out_dir: Path) -> None:
        self.out_dir = out_dir
        self.lock = threading.Lock()
        self.sessions: Dict[str, Dict] = {}

    def session_dir(self, sid: str) -> Path:
        return self.out_dir / "sessions" / sid

    def _read_batch(self, folder: Path) -> Optional[Dict]:
        questions_path = folder / "accepted_questions.json"
        if not questions_path.exists():
            return None
        questions = json.loads(questions_path.read_text(encoding="utf-8"))
        logs_path = folder / "generation_logs.json"
        logs = (
            json.loads(logs_path.read_text(encoding="utf-8"))
            if logs_path.exists()
            else {"stats": {}, "attempts": []}
        )
        return {
            "questions": questions,
            "stats": logs.get("stats", {}),
            "audit": logs.get("attempts", []),
        }

    def load_from_disk(self, sid: Optional[str] = None) -> Optional[Dict]:
        with self.lock:
            if sid and sid in self.sessions:
                return self.sessions[sid]
            if sid and SID_RE.fullmatch(sid):
                stored = self._read_batch(self.session_dir(sid))
                if stored:
                    self.sessions[sid] = stored
                    return stored
            return self._read_batch(self.out_dir)

    def quiz_path(self, sid: Optional[str]) -> Optional[Path]:
        if sid and SID_RE.fullmatch(sid):
            candidate = self.session_dir(sid) / "quiz_single.html"
            if candidate.exists():
                return candidate
        fallback = self.out_dir / "quiz_single.html"
        return fallback if fallback.exists() else None

    def save_session(self, sid: str, result: BatchResult) -> None:
        folder = self.session_dir(sid)
        save_batch(result, folder)
        payload = {
            "questions": [asdict(q) for q in result.questions],
            "stats": result.stats,
            "audit": [
                {
                    "attempt": r.attempt,
                    "domain": r.domain,
                    "question": r.question,
                    "valid": r.valid,
                    "accepted": r.accepted,
                    "reason": r.reason,
                    "checks": r.checks,
                    "solver_results": [asdict(s) for s in r.solver_results],
                }
                for r in result.records
            ],
        }
        with self.lock:
            self.sessions[sid] = payload
            while len(self.sessions) > MAX_SESSIONS:
                old_sid = next(iter(self.sessions))
                del self.sessions[old_sid]


class QuestioneriaHandler(BaseHTTPRequestHandler):
    server: "QuestioneriaServer"

    def log_message(self, format: str, *args) -> None:
        print(f"[questioneria] {self.address_string()} {format % args}")

    def _resolve_session(self) -> str:
        cookie = SimpleCookie()
        try:
            cookie.load(self.headers.get("Cookie", ""))
        except Exception:
            pass
        morsel = cookie.get("hq_sid")
        if morsel and SID_RE.fullmatch(morsel.value):
            self.new_sid = False
            return morsel.value
        self.new_sid = True
        return uuid.uuid4().hex[:16]

    def _send(self, status: int, body: bytes, content_type: str,
              extra_headers: Optional[Dict[str, str]] = None) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        if getattr(self, "new_sid", False):
            self.send_header("Set-Cookie", f"hq_sid={self.sid}; Path=/; SameSite=Lax")
        for key, value in (extra_headers or {}).items():
            self.send_header(key, value)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _json(self, status: int, payload: Dict) -> None:
        self._send(status, json.dumps(payload).encode("utf-8"), "application/json; charset=utf-8")

    def _read_json(self) -> Dict:
        length = int(self.headers.get("Content-Length", "0"))
        if length == 0:
            return {}
        return json.loads(self.rfile.read(length).decode("utf-8"))

    def _pdf_response(self, params: Dict) -> None:
        """Build the PDF from the session's single canonical question set.

        Never generates a different set on each click:
        - existing session set -> use it (same questions as the quiz)
        - no set but count/domains provided -> generate once and save for the session
        - no set and no count -> 404 (generate first)
        """
        regenerate = str(params.get("regenerate", "")).lower() in ("1", "true")
        state = self.server.state.load_from_disk(self.sid)
        questions = (state or {}).get("questions", [])

        raw_count = params.get("count")
        has_explicit_request = raw_count not in (None, "") or params.get("domains") is not None

        if regenerate or not questions:
            if not questions and not has_explicit_request:
                return self._json(HTTPStatus.NOT_FOUND, {
                    "error": "No question set yet. Generate questions first, then download the PDF."
                })
            count = int(raw_count) if raw_count not in (None, "") else len(questions) or 10
            if not 1 <= count <= MAX_PDF_QUESTIONS:
                return self._json(HTTPStatus.BAD_REQUEST, {
                    "error": f"Choose between 1 and {MAX_PDF_QUESTIONS} questions"
                })
            domains = params.get("domains") or None
            if isinstance(domains, str):
                domains = [d.strip() for d in domains.split(",") if d.strip()]
            if domains:
                unknown = set(domains) - set(DOMAIN_KEYS)
                if unknown:
                    return self._json(HTTPStatus.BAD_REQUEST, {
                        "error": f"Unknown domain(s): {', '.join(sorted(unknown))}"
                    })
            seed_raw = params.get("seed")
            seed = int(seed_raw) if seed_raw not in (None, "") else None
            result = GenerationPipeline(seed=seed, domains=domains or list(DOMAIN_KEYS)).generate_batch(
                count=count, domains=domains
            )
            self.server.state.save_session(self.sid, result)
            questions = [asdict(q) for q in result.questions]

        pdf = build_pdf(questions, title=f"{len(questions)} Questions & Solutions")
        filename = f"questioneria-{len(questions)}-questions.pdf"
        self._send(
            HTTPStatus.OK, pdf, "application/pdf",
            {"Content-Disposition": f'attachment; filename="{filename}"'},
        )

    def do_HEAD(self) -> None:
        # UptimeRobot and many monitors probe with HEAD; treat as GET without a body.
        self.do_GET()

    def do_GET(self) -> None:
        self.sid = self._resolve_session()
        parsed = urlparse(self.path)
        path = parsed.path
        if path == "/health":
            return self._json(HTTPStatus.OK, {"status": "ok", "service": "Questioneria"})
        if path in ("/", "/index.html"):
            self._send(HTTPStatus.OK, (UI_DIR / "index.html").read_bytes(), "text/html; charset=utf-8")
        elif path in ("/studio", "/studio.html"):
            self._send(HTTPStatus.OK, (UI_DIR / "studio.html").read_bytes(), "text/html; charset=utf-8")
        elif path in ("/api/quiz/setup", "/quiz-setup"):
            self._send(HTTPStatus.OK, (UI_DIR / "quiz_setup.html").read_bytes(), "text/html; charset=utf-8")
        elif path.startswith("/ui/"):
            name = path[len("/ui/"):]
            target = (UI_DIR / name).resolve()
            if not target.is_file() or UI_DIR.resolve() not in target.parents:
                return self._json(HTTPStatus.NOT_FOUND, {"error": "Not found"})
            mime = {
                ".css": "text/css; charset=utf-8",
                ".js": "application/javascript; charset=utf-8",
                ".svg": "image/svg+xml",
            }.get(target.suffix, "application/octet-stream")
            self._send(HTTPStatus.OK, target.read_bytes(), mime)
        elif path == "/api/domains":
            self._json(HTTPStatus.OK, {
                "domains": [
                    {
                        "key": key,
                        "label": DOMAIN_SPECS[key].label,
                        "difficulty": DOMAIN_SPECS[key].difficulty,
                        "unit": DOMAIN_SPECS[key].unit,
                        "capacity": len(DOMAIN_SPECS[key].params),
                    }
                    for key in DOMAIN_KEYS
                ],
                "total_capacity": sum(len(DOMAIN_SPECS[k].params) for k in DOMAIN_KEYS),
            })
        elif path == "/api/state":
            self._json(HTTPStatus.OK, self.server.state.load_from_disk(self.sid) or {
                "questions": [], "stats": {}, "audit": []
            })
        elif path == "/api/pdf":
            query = {k: v[0] for k, v in parse_qs(parsed.query).items()}
            try:
                self._pdf_response(query)
            except (ValueError, TypeError) as exc:
                self._json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
        elif path == "/api/quiz":
            quiz = self.server.state.quiz_path(self.sid)
            if quiz:
                self._send(HTTPStatus.OK, quiz.read_bytes(), "text/html; charset=utf-8")
            else:
                self._json(HTTPStatus.NOT_FOUND, {"error": "No quiz generated yet"})
        else:
            self._json(HTTPStatus.NOT_FOUND, {"error": "Not found"})

    def do_POST(self) -> None:
        self.sid = self._resolve_session()
        path = urlparse(self.path).path
        try:
            body = self._read_json()
            if path == "/api/pdf":
                return self._pdf_response(body)
            if path != "/api/generate":
                return self._json(HTTPStatus.NOT_FOUND, {"error": "Not found"})

            mode = body.get("mode", "balanced")
            seed = body.get("seed")
            seed = int(seed) if seed not in (None, "") else None
            domains = body.get("domains") or None
            per_domain = body.get("per_domain") or None
            count = body.get("count")
            count = int(count) if count not in (None, "") else None

            active_domains = domains or (list(per_domain) if per_domain else list(DOMAIN_KEYS))
            pipeline = GenerationPipeline(seed=seed, domains=active_domains)
            if mode == "custom":
                result = pipeline.generate_batch(per_domain=per_domain)
            else:
                result = pipeline.generate_batch(count=count or 10, domains=domains)
            self.server.state.save_session(self.sid, result)

            self._json(HTTPStatus.OK, {
                "questions": [asdict(q) for q in result.questions],
                "stats": result.stats,
                "audit": self.server.state.sessions[self.sid]["audit"],
            })
        except (ValueError, TypeError, json.JSONDecodeError) as exc:
            self._json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
        except Exception as exc:  # pragma: no cover - defensive server response
            self._json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": f"Generation failed: {exc}"})


class QuestioneriaServer(ThreadingHTTPServer):
    allow_reuse_address = True

    def __init__(self, address: tuple[str, int], out_dir: Path):
        self.state = QuestioneriaState(out_dir)
        super().__init__(address, QuestioneriaHandler)


def serve(host: str = "127.0.0.1", port: int = 8000, out_dir: Optional[Path] = None) -> None:
    server = QuestioneriaServer((host, port), out_dir or Path("."))
    print(f"\nQuestioneria running at http://{host}:{port}")
    print("Health check: /health  |  PDF export: /api/pdf?count=10")
    print("Press Ctrl+C to stop.\n")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down.")
    finally:
        server.server_close()

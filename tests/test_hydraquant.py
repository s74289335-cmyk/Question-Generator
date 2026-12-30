"""Tests for the multi-domain multi-agent generation and validation pipeline."""

from __future__ import annotations

import json
import re
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from dataclasses import replace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from questioneria import DOMAIN_KEYS, DOMAIN_SPECS, GenerationPipeline, SmartValidator, run_solvers, save_batch
from questioneria.parser import exact_answer, parse_problem
from questioneria.server import QuestioneriaServer


class TestMultiAgentPipeline(unittest.TestCase):
    def test_every_domain_generates_fully_validated_questions(self):
        for key in DOMAIN_KEYS:
            with self.subTest(domain=key):
                pipeline = GenerationPipeline(seed=42, domains=[key])
                result = pipeline.generate_batch(3)
                self.assertEqual(len(result.questions), 3)
                self.assertEqual(len({q.question for q in result.questions}), 3)
                for q in result.questions:
                    self.assertEqual(q.meta["type"], key)
                    self.assertEqual(q.domain, DOMAIN_SPECS[key].label)
                    self.assertTrue(all(q.validation["checks"].values()), q.validation)
                    self.assertEqual(len(q.validation["solvers"]), 3)
                    self.assertEqual(
                        len({s["chosen_index"] for s in q.validation["solvers"]}), 1
                    )
                    self.assertEqual(q.validation["solvers"][0]["chosen_index"], q.answer_index)

    def test_balanced_multi_domain_batch(self):
        chosen = ["tsd", "percentage", "simple_interest", "mixture"]
        result = GenerationPipeline(seed=13, domains=chosen).generate_batch(10)
        self.assertEqual(sum(result.stats["by_domain"].values()), 10)
        self.assertEqual(result.stats["by_domain"]["tsd"], 3)
        self.assertEqual(result.stats["by_domain"]["percentage"], 3)
        self.assertEqual(result.stats["by_domain"]["simple_interest"], 2)
        self.assertEqual(result.stats["by_domain"]["mixture"], 2)

    def test_custom_per_domain_counts(self):
        result = GenerationPipeline(seed=9).generate_batch(
            per_domain={"work": 2, "ratio": 3, "train_pole": 1}
        )
        self.assertEqual(result.stats["plan"], {"work": 2, "ratio": 3, "train_pole": 1})
        self.assertEqual(len(result.questions), 6)
        counts = {}
        for q in result.questions:
            counts[q.meta["type"]] = counts.get(q.meta["type"], 0) + 1
        self.assertEqual(counts, {"work": 2, "ratio": 3, "train_pole": 1})

    def test_solvers_are_blind_to_generator_answer(self):
        for key in DOMAIN_KEYS:
            with self.subTest(domain=key):
                question = GenerationPipeline(seed=7, domains=[key]).generate_batch(1).questions[0]
                baseline = run_solvers(question.raw_problem())
                poisoned = replace(question, answer_index=(question.answer_index + 1) % 4)
                after = run_solvers(poisoned.raw_problem())
                self.assertEqual([asdict_solver(r) for r in baseline],
                                 [asdict_solver(r) for r in after])
                self.assertTrue(all(r.chosen_index == question.answer_index for r in after))

    def test_validator_rejects_tampered_question_text(self):
        for key in DOMAIN_KEYS:
            with self.subTest(domain=key):
                question = GenerationPipeline(seed=3, domains=[key]).generate_batch(1).questions[0]
                self.assertTrue(SmartValidator().validate(question, run_solvers(question.raw_problem())).is_valid)
                tampered_text = re.sub(r"\d+", "97", question.question, count=1)
                self.assertNotEqual(tampered_text, question.question)
                tampered = replace(question, question=tampered_text)
                result = SmartValidator().validate(tampered, run_solvers(tampered.raw_problem()))
                self.assertFalse(result.is_valid)

    def test_validator_rejects_duplicate_options(self):
        question = GenerationPipeline(seed=11).generate_batch(1).questions[0]
        bad_options = list(question.options)
        bad_options[(question.answer_index + 1) % 4] = bad_options[question.answer_index]
        tampered = replace(question, options=bad_options)
        result = SmartValidator().validate(tampered, run_solvers(tampered.raw_problem()))
        self.assertFalse(result.is_valid)
        self.assertFalse(result.checks["options_well_formed"])

    def test_validator_rejects_wrong_derivation_or_domain_label(self):
        question = GenerationPipeline(seed=5).generate_batch(1).questions[0]
        bad_derivation = replace(question, hidden_derivation="magic")
        self.assertFalse(
            SmartValidator().validate(bad_derivation, run_solvers(bad_derivation.raw_problem())).is_valid
        )
        wrong_label = replace(question, domain="Some Other Domain")
        self.assertFalse(
            SmartValidator().validate(wrong_label, run_solvers(wrong_label.raw_problem())).is_valid
        )

    def test_parser_identifies_every_domain(self):
        for key in DOMAIN_KEYS:
            with self.subTest(domain=key):
                q = GenerationPipeline(seed=4, domains=[key]).generate_batch(1).questions[0]
                parsed = parse_problem(q.question)
                self.assertEqual(parsed.domain, key)
                from fractions import Fraction

                self.assertEqual(exact_answer(parsed), Fraction(q.options[q.answer_index]))

    def test_capacity_guard(self):
        pipeline = GenerationPipeline(seed=1, domains=["ratio"])
        with self.assertRaises(ValueError):
            pipeline.generate_batch(len(DOMAIN_SPECS["ratio"].params) + 1)

    def test_seeded_runs_are_reproducible(self):
        first = GenerationPipeline(seed=99).generate_batch(5)
        second = GenerationPipeline(seed=99).generate_batch(5)
        self.assertEqual([q.question for q in first.questions],
                         [q.question for q in second.questions])

    def test_save_batch_writes_quiz_with_solver_breakdown(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = GenerationPipeline(seed=2).generate_batch(3)
            paths = save_batch(result, Path(tmp))
            self.assertTrue(all(p.exists() for p in paths.values()))
            html = paths["quiz"].read_text(encoding="utf-8")
            self.assertIn("Constraint verification", html)
            self.assertIn("Exact rational arithmetic", html)
            self.assertIn("Closed-form algebra", html)


class TestWebApp(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.server = QuestioneriaServer(("127.0.0.1", 0), Path(cls.tmp.name))
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.tmp.cleanup()

    def _get(self, path, cookie=None, raw=False):
        headers = {"Cookie": cookie} if cookie else {}
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", headers=headers)
        with urllib.request.urlopen(req) as res:
            body = res.read()
            return res.status, (body if raw else body.decode("utf-8")), res.headers.get("Set-Cookie")

    def _post(self, path, payload, cookie=None, raw=False):
        headers = {"Content-Type": "application/json"}
        if cookie:
            headers["Cookie"] = cookie
        req = urllib.request.Request(
            f"http://127.0.0.1:{self.port}{path}",
            data=json.dumps(payload).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        with urllib.request.urlopen(req) as res:
            body = res.read()
            return res.status, (body if raw else json.loads(body.decode("utf-8"))), res.headers.get("Set-Cookie")

    def test_domains_and_ui_endpoints(self):
        status, body, _ = self._get("/api/domains")
        self.assertEqual(status, 200)
        data = json.loads(body)
        self.assertEqual(len(data["domains"]), 10)
        self.assertGreater(data["total_capacity"], 1000)
        status, html, _ = self._get("/")
        self.assertEqual(status, 200)
        self.assertIn("Questioneria", html)
        self.assertIn("Quick Quiz", html)
        self.assertNotIn("Custom quiz setup", html)
        self.assertNotIn("Validation Studio", html)
        self.assertNotIn("Quiz Setup", html)
        status, studio, _ = self._get("/studio")
        self.assertEqual(status, 200)
        self.assertIn("Questioneria", studio)
        self.assertIn("Take Quiz", studio)
        self.assertIn("Download PDF", studio)
        self.assertIn("How many questions?", studio)
        self.assertIn("exact same set", studio)
        for asset in ("/ui/simple.css", "/ui/simple.js", "/ui/studio.css", "/ui/studio.js"):
            status, body, _ = self._get(asset)
            self.assertEqual(status, 200)
            self.assertTrue(len(body) > 100)
        status, studio_js, _ = self._get("/ui/studio.js")
        self.assertIn("generateSet", studio_js)
        self.assertIn("confirmQuiz", studio_js)
        self.assertIn("downloadPdf", studio_js)

    def test_generate_via_api(self):
        status, data, cookie = self._post(
            "/api/generate",
            {"mode": "custom", "per_domain": {"tsd": 2, "percentage": 2, "mixture": 1}, "seed": 7},
        )
        self.assertEqual(status, 200)
        self.assertEqual(len(data["questions"]), 5)
        self.assertEqual(data["stats"]["accepted"], 5)
        self.assertTrue(all(all(q["validation"]["checks"].values()) for q in data["questions"]))
        status, quiz, _ = self._get("/api/quiz", cookie)
        self.assertEqual(status, 200)
        self.assertIn("Questioneria", quiz)
        self.assertNotIn("createQuiz", quiz)
        self.assertNotIn("Choose topics &amp; count", quiz)
        self.assertIn("3-solver agent squad", quiz)
        status, setup, _ = self._get("/api/quiz/setup")
        self.assertEqual(status, 200)
        self.assertIn("How many questions?", setup)
        self.assertIn("PDF with Solutions", setup)
        status, studio_js, _ = self._get("/ui/studio.js")
        self.assertIn("downloadPdf", studio_js)
        self.assertNotIn("accepted_questions.json", studio_js)
        self.assertNotIn("generation_logs.json", studio_js)
        status, body, _ = self._get("/api/state", cookie)
        self.assertEqual(status, 200)
        state = json.loads(body)
        self.assertEqual(len(state["questions"]), 5)

    def test_sessions_are_isolated(self):
        status, first, cookie_a = self._post(
            "/api/generate", {"mode": "balanced", "count": 2, "domains": ["tsd"], "seed": 1}
        )
        self.assertEqual(status, 200)
        status, second, cookie_b = self._post(
            "/api/generate", {"mode": "balanced", "count": 3, "domains": ["ratio"], "seed": 2}
        )
        self.assertEqual(status, 200)
        self.assertNotEqual(cookie_a, cookie_b)
        for cookie, expected, domain in (
            (cookie_a, 2, "Time, Speed & Distance"),
            (cookie_b, 3, "Ratio & Proportion"),
        ):
            status, body, _ = self._get("/api/state", cookie)
            self.assertEqual(status, 200)
            self.assertEqual(len(json.loads(body)["questions"]), expected)
            status, quiz, _ = self._get("/api/quiz", cookie)
            self.assertEqual(status, 200)
            embedded = re.search(r"const questions = (\[.*?\]);", quiz, re.S)
            self.assertIsNotNone(embedded)
            quiz_questions = json.loads(embedded.group(1))
            self.assertEqual(len(quiz_questions), expected)
            self.assertTrue(all(q["domain"] == domain for q in quiz_questions))
        status, body, _ = self._get("/api/state")
        self.assertEqual(len(json.loads(body)["questions"]), 0)

    def test_health_and_pdf_export(self):
        status, body, _ = self._get("/health")
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body), {"status": "ok", "service": "Questioneria"})
        # HEAD support for uptime monitors (UptimeRobot/Render health probes)
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}/health", method="HEAD")
        with urllib.request.urlopen(req) as res:
            self.assertEqual(res.status, 200)
            self.assertEqual(res.read(), b"")

        status, data, _ = self._post(
            "/api/pdf", {"count": 7, "domains": ["tsd", "mixture"]}, raw=True
        )
        self.assertEqual(status, 200)
        self.assertTrue(data.startswith(b"%PDF-1.4"))
        self.assertIn(b"(Questioneria) Tj", data)
        self.assertIn(b"/Type /Pages", data)
        for n in range(1, 8):
            self.assertIn(f"(Q{n}. ".encode(), data)

        status, data, _ = self._get("/api/pdf?count=3&domains=percentage", raw=True)
        self.assertEqual(status, 200)
        self.assertTrue(data.startswith(b"%PDF-1.4"))
        for n in range(1, 4):
            self.assertIn(f"(Q{n}. ".encode(), data)
        self.assertNotIn(b"(Q4. ", data)

        with self.assertRaises(urllib.error.HTTPError) as ctx:
            self._post("/api/pdf", {"count": 0})
        self.assertEqual(ctx.exception.code, 400)

        with self.assertRaises(urllib.error.HTTPError) as ctx:
            self._get("/api/artifacts/accepted_questions.json")
        self.assertEqual(ctx.exception.code, 404)


def asdict_solver(result):
    return (
        result.agent, result.method, result.success, result.answer_value,
        result.chosen_index, result.reasoning,
    )


if __name__ == "__main__":
    unittest.main()

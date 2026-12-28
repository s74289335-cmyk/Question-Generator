# Questioneria — Self-Validating Multi-Agent Question Generator

Questioneria generates quantitative aptitude word problems across **10 domains**
and only publishes a question when **three independent solver agents agree 100%**.

## Question domains (2,006 unique problems)

| Key | Domain | Difficulty | Unique problems |
| --- | --- | --- | --- |
| `tsd` | Time, Speed & Distance | Easy | 294 |
| `work` | Work & Time | Medium | 36 |
| `pipes` | Pipes & Cisterns | Medium | 45 |
| `percentage` | Percentage & Discount | Easy | 88 |
| `profit_loss` | Profit & Loss | Easy | 80 |
| `simple_interest` | Simple Interest | Easy | 280 |
| `average` | Averages | Medium | 543 |
| `ratio` | Ratio & Proportion | Easy | 286 |
| `train_pole` | Trains & Speed Conversion | Medium | 108 |
| `mixture` | Mixture & Alligation | Hard | 246 |

Every domain defines its own word-problem template, exact rational answer,
three distinct solver computations and constraint equation in
`questioneria/domain_specs.py`. Adding a new domain = adding one class to the registry.

## Why validation is genuine

| Agent | Method | What it sees |
| --- | --- | --- |
| **Multi-Question Generator** | Produces word problems, exact-decimal options and a hidden derivation | Curated parameter space |
| **Solver A** | Closed-form algebra (floating point) | Question text + options **only** |
| **Solver B** | Exact rational arithmetic (`fractions.Fraction`) | Question text + options **only** |
| **Solver C** | Constraint verification by substituting every option (requires a unique exact match) | Question text + options **only** |
| **Smart Validator** | 7 gates: all 3 succeeded, option agreement, numeric agreement, well-formed options, text/domain match, derivation consensus, unambiguous distractors | Question + solver outputs |
| **Publisher** | Writes JSON, full audit log and deployable HTML quiz | Approved questions only |

Solvers receive a frozen `RawProblem` with no `meta`, `answer_index` or derivation,
and each re-parses the statement via `questioneria/parser.py`. Validation cannot be
circular. Invalid and duplicate candidates are recycled with a logged reason.

## Web UI

```bash
python3 -m venv .venv
source .venv/bin/activate
python questioneria.py --serve --port 8000
```

Four focused pages, so the experience stays simple by default:

| Link | Purpose |
| --- | --- |
| **`http://127.0.0.1:8000/`** | **Simple Quiz (default)** — one clean card, 3 steps: pick topic chips, set question count, Start Quiz. One question at a time, immediate feedback with derivation and 3/3 solver consensus, final score. |
| **`http://127.0.0.1:8000/api/quiz/setup`** | **Quiz Setup** — choose topics and question count, then **Create Quiz →** generates a fresh validated batch and opens the standalone quiz. |
| **`http://127.0.0.1:8000/api/quiz`** | **Standalone Cartoon Quiz** — a pure quiz screen (no setup controls) with friendly mascots, optimal solution and all three solver breakdowns on wrong answers. |
| **`http://127.0.0.1:8000/studio`** | **Questioneria — Validation Studio** — a clean, professional showcase of the multi-agent pipeline: pick topics & count, then watch the 3-act **Validation Showcase** (Prof. Quanta generates → 3 blind solvers answer independently → Judge Bot stamps the verdict). Step through any round, or download a **Questions + Solutions PDF** for any number of questions (1–100). |

### Questions + Solutions PDF (no JSON downloads)

The web app never serves raw question JSON. Instead, insert the number of questions
you want and click **📄 Download PDF** on `/studio` or **📄 PDF with Solutions** on
`/api/quiz/setup` — you get a printable A4 PDF containing exactly that many
validated questions, four options, the correct answer, the full derivation, and the
3-solver consensus line for each. The same document is available directly via:

```text
GET  /api/pdf?count=10&domains=tsd,percentage,mixture
POST /api/pdf   {"count": 10, "domains": ["tsd", "percentage"]}
```

PDFs are generated on the fly with a pure-standard-library PDF writer
(`questioneria/pdf.py`) — no `reportlab`, `weasyprint`, or other packages.

Each browser gets a private `hq_sid` session cookie, so **multiple people can generate
and take quizzes at the same time** without overwriting each other's results. Session
artifacts live under `sessions/<sid>/`; CLI-generated artifacts in the project root
remain available as a fallback.

## Deploying on Render + UptimeRobot

`render.yaml` is a ready-to-use Render Blueprint:

1. Push this folder to a GitHub repository and create a **New Blueprint Instance** on Render.
2. Render builds with `requirements.txt` (empty — stdlib only), pins Python via
   `runtime.txt`, and starts `python questioneria.py --serve --host 0.0.0.0 --port $PORT`.
3. Add an UptimeRobot **HTTP(s) monitor** pointing at `https://<your-service>.onrender.com/health`.
   `/health` returns `200 {"status": "ok", "service": "Questioneria"}`.
4. `--host` and `--port` now default to `$HOST` / `$PORT` when `PORT` is set, so local
   runs still default to `127.0.0.1:8000` while Render binds `0.0.0.0:$PORT`.

Zero external dependencies: the server uses only Python's standard library.

## CLI

```bash
python questioneria.py                                   # interactive menu (incl. Web UI)
python questioneria.py --count 10                        # balanced across all 10 domains
python questioneria.py --count 6 --domains tsd,percentage,mixture
python questioneria.py --per-domain tsd=3,work=2,simple_interest=4
python questioneria.py --infinite                        # stream unique questions, Ctrl+C to stop
```

Other flags: `--seed 42`, `--max-attempts 200`, `--host`, `--port`, `--out ./output`.

## Outputs

- `accepted_questions.json` — validated questions, derivations, solver reasoning, per-check audit
- `generation_logs.json` — statistics plus every attempt (accepted, rejected or duplicate)
- `quiz_single.html` — standalone deployable quiz
- `generated_questions.jsonl` — one JSON object per line in infinite mode

## Architecture

```
questioneria.py               CLI + web server launcher
questioneria/
  domain_specs.py           10-domain registry (templates, exact answers, constraints)
  models.py                 RawProblem, Question, SolverResult, ValidationResult, AttemptRecord
  parser.py                 Independent text parser + exact constraint helper
  generator.py              QuestionGeneratorAgent (domain-aware)
  solvers.py                SolverA, SolverB, SolverC
  validator.py              SmartValidator (7-gate approval)
  pipeline.py               GenerationPipeline orchestration + persistence
  pdf.py                    Pure-stdlib Questions + Solutions PDF builder
  quiz.py                   Standalone HTML quiz builder
  server.py                 Zero-dependency HTTP API + static UI
  ui/index.html             Simple Quiz (default page)
  ui/quiz_setup.html        Quiz Setup (topics + count)
  ui/studio.html            Validation Studio (3-act showcase)
  ui/studio.css             Studio styles
  ui/studio.js              Studio showcase logic
tests/test_questioneria.py    unittest suite
```

Run the tests with:

```bash
python -m unittest discover -s tests -v
```

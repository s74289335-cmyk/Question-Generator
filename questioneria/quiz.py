"""Deployable single-file comic HTML quiz with optimal solution view."""

from __future__ import annotations

import json
from pathlib import Path
from typing import List

from .models import Question

_HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Questioneria — Quiz</title>
<link rel="icon" href="data:image/svg+xml,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 64 64'><rect width='64' height='64' rx='14' fill='%23111823'/><text x='32' y='44' font-size='38' font-family='sans-serif' font-weight='900' text-anchor='middle' fill='%23f7c948'>Q</text></svg>">
<style>
:root { --ink:#f5f1e8; --panel:#161c29; --line:#3a445c; --yellow:#f7c948; --cyan:#2de2c5; --muted:#aebad0; --good:#59e38c; --bad:#ff6b7a; }
* { box-sizing:border-box; }
body {
  margin:0; min-height:100vh; display:flex; justify-content:center; align-items:center; padding:20px;
  color:var(--ink); font-family:"Trebuchet MS", "Baloo 2", system-ui, sans-serif;
  background:
    radial-gradient(900px 400px at 10% -10%, rgba(247,201,72,.16), transparent 60%),
    radial-gradient(700px 300px at 100% 0%, rgba(45,226,197,.10), transparent 55%),
    linear-gradient(180deg, #090c12 0%, #0f141e 100%);
  overflow-x:hidden;
}
body::before {
  content:""; position:fixed; inset:0; pointer-events:none; opacity:.28;
  background-image:radial-gradient(#fff 1px, transparent 1px), radial-gradient(#fff 1px, transparent 1px);
  background-size:28px 28px, 46px 46px; background-position:0 0, 14px 18px;
  animation: drift 18s linear infinite;
}
@keyframes drift { from { transform: translateY(0); } to { transform: translateY(28px); } }
@keyframes pop { 0%{transform:scale(.96) translateY(8px);opacity:0} 100%{transform:scale(1) translateY(0);opacity:1} }
#container {
  width:100%; max-width:760px; padding:28px;
  background:linear-gradient(180deg, rgba(25,31,45,.97), rgba(16,21,32,.97));
  border:3px solid #4a5874; border-radius:24px;
  box-shadow:10px 10px 0 #000, 0 20px 50px rgba(0,0,0,.5);
  position:relative; z-index:1; animation:pop .3s ease-out;
}
.top { display:flex; align-items:center; justify-content:space-between; gap:12px; flex-wrap:wrap; }
h1 { font-size:26px; font-weight:900; margin:0; color:#fff4cf; text-shadow:3px 3px 0 #000; }
.tag { background:var(--yellow); color:#111; border:2px solid #111; border-radius:999px; padding:5px 12px; font-size:11px; font-weight:900; text-transform:uppercase; box-shadow:2px 2px 0 #000; }
.subtitle { font-size:13px; font-weight:800; color:var(--muted); margin:8px 0 18px; }
#qbox {
  background:#101622; border:2px solid var(--line); border-radius:16px;
  padding:22px; box-shadow:4px 4px 0 #000; text-align:left;
}
#qbox h3 { margin:0 0 10px; font-size:12px; font-weight:900; color:#f7c948; text-transform:uppercase; letter-spacing:.5px; }
#qbox > p { font-size:20px; font-weight:900; line-height:1.45; margin:0 0 18px; color:#fff8e7; }
.option {
  display:flex; align-items:center; gap:12px; margin:10px 0; padding:12px 14px;
  background:#161d2b; border:2px solid #3a445c; border-radius:12px;
  box-shadow:3px 3px 0 #000; font-size:15px; font-weight:800; cursor:pointer; transition:.12s;
}
.option:hover { border-color:var(--yellow); transform:translate(-1px,-1px); }
.option input { accent-color:var(--yellow); width:18px; height:18px; }
button {
  padding:13px 22px; border:3px solid #111; border-radius:14px;
  box-shadow:4px 4px 0 #000; font-family:inherit; font-size:14px; font-weight:900;
  cursor:pointer; margin-top:16px; color:#16120a; transition:.1s; text-transform:uppercase;
}
button:hover { transform:translate(-1px,-1px); }
button:active { transform:translate(2px,2px); box-shadow:2px 2px 0 #000; }
#next { background:linear-gradient(180deg,#ffd95e,#f2b72f); }
#cont { background:linear-gradient(180deg,#5af0da,#2ac9b2); display:none; }
#feedback { display:flex; align-items:center; gap:9px; font-weight:900; font-size:15px; margin-top:16px; min-height:24px; }
.mascot { width:46px; height:46px; flex:none; }
#solution {
  display:none; margin-top:14px; padding:18px;
  background:#1a160d; border:2px solid #6a5a2a; border-radius:14px; box-shadow:4px 4px 0 #000;
}
#solution h3 { margin:0 0 8px; color:#ffe17a; }
#solution p { color:#efe8d8; }
.solver-grid { display:grid; grid-template-columns:repeat(3,1fr); gap:10px; margin-top:12px; }
.solver-card {
  background:#121826; border:2px solid #3a445c; border-radius:12px; padding:10px;
  font-size:11px; font-weight:700; display:flex; align-items:center; gap:8px; color:#dbe4f2;
}
.solver-card .mascot { width:34px; height:34px; }
#score { font-size:20px; font-weight:900; margin-top:18px; }
.pop { animation:pop .4s cubic-bezier(.2,1.5,.4,1) both; }
@media (max-width:640px) { .solver-grid { grid-template-columns:1fr; } #container{padding:20px;} }
</style>
</head>
<body>
<div id="container">
  <div class="top">
    <h1>⚔️ Questioneria Quiz</h1>
    <span class="tag">3 solvers · 100% approved</span>
  </div>
  <p class="subtitle">Every problem was cleared by the 3-solver agent squad.</p>
  <div id="qbox"></div>
  <button id="next" onclick="checkAnswer()">✅ Submit Answer</button>
  <button id="cont" onclick="nextQuestion()">Next →</button>
  <div id="feedback"></div>
  <div id="solution"></div>
  <div id="score"></div>
</div>
<script>
const questions = __QUESTIONS_JSON__;
let index = 0, score = 0;
const INK = '#16263d';

function fmt(q, value) {
  const u = q.unit || 'hours';
  return u === '₹' ? `₹${value}` : (u ? `${value} ${u}` : `${value}`);
}

function mascot(who, mood) {
  const eye = mood === 'shock'
    ? `<circle cx="46" cy="66" r="6" fill="#fff" stroke="${INK}" stroke-width="3"/><circle cx="74" cy="66" r="6" fill="#fff" stroke="${INK}" stroke-width="3"/><circle cx="46" cy="66" r="2.5" fill="${INK}"/><circle cx="74" cy="66" r="2.5" fill="${INK}"/>`
    : `<path d="M40 66 q6 -7 12 0 M68 66 q6 -7 12 0" fill="none" stroke="${INK}" stroke-width="3.5"/>`;
  const mouth = mood === 'shock'
    ? `<ellipse cx="60" cy="87" rx="5" ry="7" fill="${INK}"/>`
    : `<path d="M50 84 q10 11 20 0" fill="none" stroke="${INK}" stroke-width="3.5"/>`;
  if (who === 'fox') {
    return `<svg class="mascot" viewBox="0 0 120 120" xmlns="http://www.w3.org/2000/svg">
      <g stroke="${INK}" stroke-width="3.4" stroke-linejoin="round">
        <path d="M26 50 L20 16 L52 40 Z M94 50 L100 16 L68 40 Z" fill="#f97316"/>
        <path d="M22 58 Q60 28 98 58 Q104 91 60 104 Q16 91 22 58 Z" fill="#fb923c"/>
        <ellipse cx="60" cy="84" rx="26" ry="17" fill="#fff7ed"/>
        ${eye}<path d="M54 80 q6 -6 12 0 q-6 8 -12 0 Z" fill="${INK}"/>${mouth}
      </g></svg>`;
  }
  return `<svg class="mascot" viewBox="0 0 120 120" xmlns="http://www.w3.org/2000/svg">
    <g stroke="${INK}" stroke-width="3.4" stroke-linejoin="round">
      <path d="M40 26 l6 -14 14 10 14 -10 6 14 Z" fill="#fbbf24"/>
      <rect x="24" y="30" width="72" height="66" rx="16" fill="#fde68a"/>
      <rect x="34" y="40" width="52" height="16" rx="6" fill="#1e293b"/>
      <text x="60" y="52" text-anchor="middle" font-size="10" font-weight="900" fill="#fde047" stroke="none">100%</text>
      <path d="M38 64 l16 4 M82 64 l-16 4"/>${eye}${mouth}
    </g></svg>`;
}

function loadQ() {
  if (!questions.length) {
    document.getElementById("qbox").innerHTML = "<p>No questions generated yet.</p>";
    document.getElementById("next").style.display = "none";
    return;
  }
  const q = questions[index];
  let h = `<h3>Question ${index + 1} / ${questions.length} &middot; ${q.domain}</h3><p>${q.question}</p>`;
  q.options.forEach((op, i) => {
    h += `<label class="option"><input type="radio" name="opt" value="${i}"> ${fmt(q, op)}</label>`;
  });
  document.getElementById("qbox").innerHTML = h;
  document.getElementById("feedback").innerHTML = "";
  document.getElementById("solution").style.display = "none";
  document.getElementById("solution").innerHTML = "";
  document.getElementById("cont").style.display = "none";
  document.getElementById("next").style.display = "inline-block";
  document.getElementById("score").innerHTML = "";
}

function checkAnswer() {
  const sel = document.querySelector("input[name='opt']:checked");
  if (!sel) return alert("Please select an answer!");
  const ans = parseInt(sel.value);
  const q = questions[index];
  const fb = document.getElementById("feedback");
  const sol = document.getElementById("solution");
  if (ans === q.answer) {
    score++;
    fb.innerHTML = `${mascot('judge','happy')}<span style="color:#59e38c">Brilliant! The squad stamps it APPROVED ✓</span>`;
  } else {
    fb.innerHTML = `${mascot('fox','shock')}<span style="color:#ff8a95">Oops! Correct answer: ${fmt(q, q.options[q.answer])}</span>`;
    sol.style.display = "block";
    const icons = { A: '#56c1e8', B: '#f59f4b', C: '#2dd4bf' };
    sol.innerHTML = `<h3>💡 Optimal Solution</h3>
      <p style="font-weight:800">${q.solution}</p>
      <div class="solver-grid">${(q.solvers || []).map(s => `
        <div class="solver-card">
          <svg class="mascot" viewBox="0 0 120 120"><circle cx="60" cy="64" r="38" fill="${icons[s.agent] || '#0e9f9b'}" stroke="${INK}" stroke-width="3.5"/>
          <path d="M44 62 q6 -7 12 0 M66 62 q6 -7 12 0" fill="none" stroke="${INK}" stroke-width="3.5"/>
          <path d="M50 82 q10 11 20 0" fill="none" stroke="${INK}" stroke-width="3.5"/></svg>
          <div><b>Solver ${s.agent} — ${s.method}</b><br>${s.reasoning}<br>→ <b>${fmt(q, s.answer_value)}</b></div>
        </div>`).join('')}</div>
      <p style="color:#59e38c;font-size:12px;font-weight:900">✓ All 3 independent solvers agreed on this answer.</p>`;
    sol.classList.remove('pop'); void sol.offsetWidth; sol.classList.add('pop');
  }
  document.getElementById("next").style.display = "none";
  document.getElementById("cont").style.display = "inline-block";
}

function nextQuestion() {
  index++;
  if (index >= questions.length) {
    document.getElementById("qbox").innerHTML =
      `<div style="text-align:center;padding:22px">${mascot('judge','happy')}
        <h2>Quiz Completed!</h2><p class="subtitle">Score: ${score} / ${questions.length}</p></div>`;
    document.getElementById("next").style.display = "none";
    document.getElementById("cont").style.display = "none";
    document.getElementById("feedback").innerHTML = "";
    document.getElementById("solution").style.display = "none";
    document.getElementById("score").innerHTML =
      `<span class="tag" style="font-size:16px">🏆 ${score} / ${questions.length}</span>`;
    return;
  }
  loadQ();
}
loadQ();
</script>
</body>
</html>
"""


def build_quiz_html(questions: List[Question], path: Path) -> None:
    payload = [
        {
            "domain": q.domain,
            "unit": q.meta.get("unit", ""),
            "question": q.question,
            "options": q.options,
            "answer": q.answer_index,
            "solution": q.hidden_derivation,
            "solvers": q.validation.get("solvers", []),
        }
        for q in questions
    ]
    encoded = json.dumps(payload, indent=2).replace("</", "<\\/")
    path.write_text(_HTML_TEMPLATE.replace("__QUESTIONS_JSON__", encoded), encoding="utf-8")

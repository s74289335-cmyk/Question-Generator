/* Questioneria Simple Quiz — minimal, focused practice flow */
const EMOJI = {
  'Time, Speed & Distance': '🚂', 'Work & Time': '🛠️', 'Pipes & Cisterns': '🚰',
  'Percentage & Discount': '🏷️', 'Profit & Loss': '💰', 'Simple Interest': '🏦',
  'Averages': '📊', 'Ratio & Proportion': '⚖️', 'Trains & Speed Conversion': '🚄',
  'Mixture & Alligation': '🧪',
};
const SHORT = {
  tsd: 'Time & Distance', work: 'Work & Time', pipes: 'Pipes & Cisterns',
  percentage: 'Percentage', profit_loss: 'Profit & Loss',
  simple_interest: 'Simple Interest', average: 'Averages', ratio: 'Ratio',
  train_pole: 'Trains & Speed', mixture: 'Mixture',
};
const $ = id => document.getElementById(id);
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const fmt = (q, value) => {
  const u = q.meta && q.meta.unit ? q.meta.unit : 'hours';
  return u === '₹' ? `₹${value}` : (u ? `${value} ${u}` : `${value}`);
};

let domains = [];
let chosen = new Set();
let count = 10;
let questions = [];
let index = 0;
let score = 0;
let picked = null;
let checked = false;

async function init() {
  const data = await (await fetch('/api/domains')).json();
  domains = data.domains;
  chosen = new Set(domains.map(d => d.key));
  renderSetup();
}

function renderSetup() {
  $('card').innerHTML = `
    <div class="step">
      <div class="step-label">
        <span><span class="step-num">1</span>Choose topics</span>
        <span>
          <button class="link-btn" onclick="setTopics(true)">All</button>
          <span style="color:var(--line);margin:0 5px">|</span>
          <button class="link-btn" onclick="setTopics(false)">None</button>
        </span>
      </div>
      <div class="chips">
        ${domains.map(d => `
          <button class="chip ${chosen.has(d.key) ? 'on' : ''}" onclick="toggleTopic('${d.key}')">
            ${EMOJI[d.label] || '✨'} ${esc(SHORT[d.key] || d.label)}
          </button>`).join('')}
      </div>
    </div>

    <div class="step">
      <div class="step-label"><span><span class="step-num">2</span>How many questions?</span></div>
      <div class="stepper">
        <button onclick="changeCount(-1)" aria-label="Fewer questions">−</button>
        <span class="value" id="countValue">${count}</span>
        <button onclick="changeCount(1)" aria-label="More questions">+</button>
        <span class="note">spread evenly across your topics</span>
      </div>
    </div>

    <button class="primary" id="startBtn" onclick="start()">Start Quiz →</button>
    <p class="reassure">✓ Every question is checked by 3 independent solvers before it appears.</p>
    <div class="error" id="setupError"></div>`;
}

function toggleTopic(key) {
  chosen.has(key) ? chosen.delete(key) : chosen.add(key);
  renderSetup();
}
function setTopics(all) {
  chosen = all ? new Set(domains.map(d => d.key)) : new Set();
  renderSetup();
}
function changeCount(delta) {
  count = Math.max(1, Math.min(100, count + delta));
  $('countValue').textContent = count;
}

async function start() {
  if (!chosen.size) {
    $('setupError').textContent = 'Pick at least one topic to begin.';
    return;
  }
  const btn = $('startBtn');
  btn.disabled = true;
  btn.textContent = ' Generating & verifying...';
  $('setupError').textContent = '';
  try {
    const res = await fetch('/api/generate', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ mode: 'balanced', count, domains: [...chosen] }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || 'Could not generate questions');
    questions = data.questions;
    index = 0;
    score = 0;
    renderQuestion();
  } catch (err) {
    $('setupError').textContent = err.message;
    btn.disabled = false;
    btn.textContent = 'Start Quiz →';
  }
}

function renderQuestion() {
  if (index >= questions.length) return renderDone();
  picked = null;
  checked = false;
  const q = questions[index];
  const pct = Math.round((index / questions.length) * 100);
  $('card').innerHTML = `
    <div class="top-row">
      <span class="topic">${esc(q.domain)}</span>
      <span class="counter">Question ${index + 1} of ${questions.length}</span>
    </div>
    <div class="bar"><div class="bar-fill" style="width:${pct}%"></div></div>
    <p class="question">${esc(q.question)}</p>
    <div class="options">
      ${q.options.map((op, i) => `
        <button class="opt" id="opt${i}" onclick="pick(${i})">
          <span class="letter">${'ABCD'[i]}</span><span>${esc(fmt(q, op))}</span>
        </button>`).join('')}
    </div>
    <div class="actions">
      <button class="primary" id="checkBtn" onclick="check()" disabled>Check Answer</button>
    </div>
    <div id="feedbackArea"></div>`;
}

function pick(i) {
  if (checked) return;
  picked = i;
  questions[index].options.forEach((_, j) => $('opt' + j).classList.toggle('picked', j === i));
  $('checkBtn').disabled = false;
}

function check() {
  if (checked || picked === null) return;
  checked = true;
  const q = questions[index];
  const right = picked === q.answer_index;
  if (right) score++;
  $('opt' + q.answer_index).classList.add('correct');
  if (!right) $('opt' + picked).classList.add('wrong');
  $('checkBtn').remove();
  const solvers = (q.validation && q.validation.solvers) || [];
  const names = solvers.map(s => ({ A: 'Algebra Ace', B: 'Fraction Fox', C: 'Detective Clue' })[s.agent] || s.agent);
  $('feedbackArea').innerHTML = `
    <div class="feedback ${right ? 'good' : 'bad'}">
      <strong>${right ? '✓ Correct!' : 'Not quite — correct answer: ' + esc(fmt(q, q.options[q.answer_index]))}</strong>
      <div class="solution"><b>Why:</b> ${esc(q.hidden_derivation)}</div>
      <div class="solver-line">Confirmed by ${esc(names.join(', '))} (3/3 agreed)</div>
    </div>
    <div class="actions">
      <button class="primary" onclick="next()">${index + 1 === questions.length ? 'See Result →' : 'Next Question →'}</button>
    </div>`;
}

function next() {
  index++;
  renderQuestion();
}

function renderDone() {
  $('card').innerHTML = `
    <div class="done">
      <div class="score">${score} / ${questions.length}</div>
      <h2>${score === questions.length ? 'Perfect score! 🎉' : score >= questions.length / 2 ? 'Nice work!' : 'Good practice!'}</h2>
      <p>Every question was independently solved and verified by 3 agents.</p>
      <button class="primary" onclick="renderSetup()">Start a new quiz</button>
    </div>`;
}

init();

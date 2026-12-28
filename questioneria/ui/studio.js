/* Questioneria landing page — one canonical question set per session */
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

let domains = [];
let chosen = new Set();
let count = 10;

async function init() {
  const data = await (await fetch('/api/domains')).json();
  domains = data.domains;
  chosen = new Set(domains.map(d => d.key));
  renderChips();
  syncCount();
}

function renderChips() {
  $('chips').innerHTML = domains.map(d => `
    <button class="chip ${chosen.has(d.key) ? 'on' : ''}" onclick="toggleTopic('${d.key}')">
      ${EMOJI[d.label] || '✨'} ${esc(SHORT[d.key] || d.label)}
    </button>`).join('');
}
function toggleTopic(key) {
  chosen.has(key) ? chosen.delete(key) : chosen.add(key);
  renderChips();
}
function setTopics(all) {
  chosen = all ? new Set(domains.map(d => d.key)) : new Set();
  renderChips();
}
function syncCount() {
  count = Math.max(1, Math.min(100, parseInt($('countInput').value, 10) || count));
  $('countInput').value = count;
  const modal = $('modalCount');
  if (modal) modal.value = count;
}
function changeCount(delta) {
  count = Math.max(1, Math.min(100, count + delta));
  $('countInput').value = count;
}
$('countInput').addEventListener('input', syncCount);

function setStatus(text, kind = '') {
  const el = $('statusLine');
  el.textContent = text;
  el.className = 'status-line ' + kind;
}

function selectedDomains() {
  return domains.filter(d => chosen.has(d.key)).map(d => d.key);
}

async function generateSet(questionCount) {
  const keys = selectedDomains();
  if (!keys.length) throw new Error('Pick at least one topic.');
  const res = await fetch('/api/generate', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ mode: 'balanced', count: questionCount, domains: keys }),
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || 'Generation failed');
  return data;
}

async function openCountModal() {
  syncCount();
  $('modalCount').value = count;
  $('modalMsg').textContent = '';
  $('modalMsg').className = 'modal-msg';
  $('modalGo').disabled = false;
  $('modalGo').textContent = 'Generate & Start Quiz →';
  // If a set already exists, offer to open it (keeps quiz+PDF identical).
  try {
    const state = await (await fetch('/api/state')).json();
    const existing = (state.questions || []).length;
    const existingBtn = $('modalExisting');
    const lead = $('modalLead');
    if (existing > 0) {
      lead.textContent = `You already have a ${existing}-question set (same one used by the PDF). Open it, or generate a new set below.`;
      existingBtn.hidden = false;
      existingBtn.textContent = `Open existing ${existing}-question quiz`;
    } else {
      lead.textContent = "We'll generate one verified set for your quiz and PDF.";
      existingBtn.hidden = true;
    }
  } catch (_) {
    $('modalExisting').hidden = true;
  }
  $('modal').hidden = false;
  $('modalCount').focus();
}
function closeModal() { $('modal').hidden = true; }
function openExistingQuiz() { window.location.href = '/api/quiz'; }

async function confirmQuiz() {
  const n = Math.max(1, Math.min(100, parseInt($('modalCount').value, 10) || count));
  count = n;
  $('countInput').value = n;
  const btn = $('modalGo');
  const msg = $('modalMsg');
  btn.disabled = true;
  btn.textContent = 'Generating...';
  msg.textContent = 'Building your verified question set...';
  msg.className = 'modal-msg';
  try {
    const data = await generateSet(n); // creates the single canonical session set
    msg.textContent = `✓ ${data.stats.accepted} questions ready — opening quiz...`;
    msg.className = 'modal-msg ok';
    window.location.href = '/api/quiz';
  } catch (err) {
    msg.textContent = err.message;
    msg.className = 'modal-msg err';
    btn.disabled = false;
    btn.textContent = 'Generate & Start Quiz →';
  }
}

async function downloadPdf() {
  syncCount();
  const btn = $('pdfBtn');
  btn.disabled = true;
  try {
    // Use the existing canonical session set when present (same as the quiz).
    // Only generate if there is no set yet.
    let state = await (await fetch('/api/state')).json();
    let questions = state.questions || [];
    if (!questions.length) {
      setStatus('Generating your verified question set...');
      const data = await generateSet(count);
      questions = data.questions || [];
      setStatus(`Set ready (${questions.length} questions). Preparing PDF...`);
    } else {
      setStatus(`Preparing PDF for your current ${questions.length}-question set...`);
    }

    const res = await fetch('/api/pdf'); // serves the session's canonical set
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.error || 'PDF download failed');
    }
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `questioneria-${questions.length}-questions.pdf`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
    setStatus(`✓ PDF downloaded (${questions.length} questions). This is the same set used by the quiz.`, 'ok');
  } catch (err) {
    setStatus(err.message, 'error');
  } finally {
    btn.disabled = false;
  }
}

// close modal on backdrop click / Escape
$('modal').addEventListener('click', (e) => { if (e.target.id === 'modal') closeModal(); });
document.addEventListener('keydown', (e) => { if (e.key === 'Escape') closeModal(); });

init();

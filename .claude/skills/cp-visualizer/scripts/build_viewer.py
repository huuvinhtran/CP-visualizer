#!/usr/bin/env python3
"""
build_viewer.py — Ghép trace (trace_cpp.py) + nhận diện (detect_techniques.py)
thành một trang HTML tự chứa để xem từng bước.

    python3 build_viewer.py trace.json --out viewer.html
"""
import argparse
import json
import re
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _engine  # noqa: E402,F401  (thêm engine/ vào sys.path)
from cpviz_engine.detect_techniques import detect, strip_comments, expand_macros  # noqa: E402


def semantic_hints(code, detection):
    """Tìm tên mảng ứng với cấu trúc dữ liệu để vẽ theo ngữ nghĩa thay vì mảng phẳng."""
    clean = expand_macros(strip_comments(code))
    ids = {t["id"] for t in detection["techniques"]}
    hints = {}
    if "segment_tree" in ids:
        m = re.search(r"\b(\w+)\s*\[\s*(4\s*\*\s*\w+|\w+\s*\*\s*4)\s*(\+\s*\d+\s*)?\]", clean)
        if m:
            hints["segment_tree"] = m.group(1)
    if "dsu" in ids:
        m = (re.search(r"return\s+(\w+)\s*\[\s*(\w+)\s*\]\s*==\s*\2", clean)
             or re.search(r"(\w+)\s*\[\s*(\w+)\s*\]\s*=\s*\w+\s*\(\s*\1\s*\[\s*\2\s*\]\s*\)", clean))
        if m:
            hints["dsu"] = m.group(1)
    if "fenwick" in ids:
        m = re.search(r"\+=\s*\(?\s*\w+\s*&\s*\(?-\s*\w+\s*\)?\s*\)?\s*\)?\s*\{?\s*(\w+)\s*\[", clean)
        if m:
            hints["fenwick"] = m.group(1)
    return hints


TEMPLATE = r"""<!DOCTYPE html>
<html lang="vi">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>__TITLE__</title>
<style>
  :root {
    --bg: #f6f5f2; --panel: #ffffff; --ink: #1d1d1f; --muted: #6b6b70; --line: #e4e2dc;
    --accent: #2f5fd0; --accent-soft: #e6edff; --changed: #fff1c2; --changed-ink: #8a5a00;
    --good: #1f8a4c; --bad: #c0392b;
    --l1: #2e8b57; --l2: #3b7dd8; --l3: #8e44ad; --l4: #d35400; --l5: #c0392b;
    --mono: ui-monospace, "SF Mono", "JetBrains Mono", Menlo, Consolas, monospace;
  }
  * { box-sizing: border-box; }
  body { margin: 0; font: 14px/1.45 system-ui, -apple-system, "Segoe UI", Roboto, sans-serif; color: var(--ink); background: var(--bg); }
  header { padding: 14px 20px 10px; border-bottom: 1px solid var(--line); background: var(--panel); }
  header h1 { margin: 0 0 6px; font-size: 17px; font-weight: 650; }
  .meta { color: var(--muted); font-size: 12.5px; }
  .chips { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 8px; }
  .chip { border: 1px solid var(--line); border-radius: 999px; padding: 2px 10px 2px 4px; font-size: 12.5px; cursor: default; background: #fff; display: inline-flex; align-items: center; gap: 6px; }
  .chip .lv { color: #fff; border-radius: 999px; padding: 0 7px; font-size: 11px; font-weight: 700; }
  .chip.secondary { opacity: .6; }
  .chip:hover { border-color: var(--accent); }
  main { display: grid; grid-template-columns: minmax(360px, 1.05fr) minmax(380px, 1fr); gap: 14px; padding: 14px 20px 90px; }
  @media (max-width: 900px) { main { grid-template-columns: 1fr; } }
  .panel { background: var(--panel); border: 1px solid var(--line); border-radius: 10px; overflow: hidden; }
  .panel h2 { margin: 0; padding: 8px 12px; font-size: 12px; letter-spacing: .04em; text-transform: uppercase; color: var(--muted); border-bottom: 1px solid var(--line); font-weight: 600; display: flex; justify-content: space-between; align-items: center; }
  .code { font: 13px/1.6 var(--mono); overflow: auto; max-height: calc(100vh - 230px); }
  .code .ln { display: grid; grid-template-columns: 44px 1fr; white-space: pre; cursor: pointer; }
  .code .ln .no { text-align: right; padding-right: 10px; color: #a3a3a8; user-select: none; }
  .code .ln.cur { background: var(--accent-soft); box-shadow: inset 3px 0 0 var(--accent); }
  .code .ln.ev { background: #fff7e0; }
  .code .ln.guess-ok { background: #e3f5ea; }
  .code .ln.guess-bad { background: #fde7e4; }
  .code .ln:hover .no { color: var(--accent); }
  .side { display: flex; flex-direction: column; gap: 14px; }
  .frames { padding: 8px 10px; display: flex; flex-direction: column-reverse; gap: 8px; }
  .frame { border: 1px solid var(--line); border-radius: 8px; padding: 6px 8px; }
  .frame.top { border-color: var(--accent); box-shadow: 0 0 0 2px var(--accent-soft); }
  .frame .fh { font: 600 12.5px var(--mono); margin-bottom: 4px; display: flex; justify-content: space-between; }
  .frame .fh span { color: var(--muted); font-weight: 400; }
  table.vars { border-collapse: collapse; width: 100%; font: 12.5px var(--mono); }
  table.vars td { padding: 3px 6px; vertical-align: top; border-top: 1px solid #f0efea; }
  table.vars td.k { color: var(--muted); width: 1%; white-space: nowrap; }
  table.vars tr.chg td.v { background: var(--changed); }
  .arr { display: inline-flex; flex-wrap: wrap; gap: 2px; }
  .cell { display: inline-flex; flex-direction: column; align-items: center; min-width: 26px; border: 1px solid var(--line); border-radius: 4px; padding: 0 4px; background: #fbfbfa; }
  .cell i { font-style: normal; font-size: 9.5px; color: #a3a3a8; }
  .cell.chg { background: var(--changed); border-color: #f0c96a; }
  .cell.hl { border-color: var(--accent); box-shadow: 0 0 0 1px var(--accent); }
  .more { color: var(--muted); font-size: 11px; align-self: center; padding-left: 4px; }
  .sem { padding: 8px 10px; overflow-x: auto; }
  .sem .cap { font-size: 12px; color: var(--muted); margin-bottom: 4px; }
  .sem svg { display: block; }
  .io { display: grid; grid-template-columns: 1fr 1fr; }
  .io pre { margin: 0; padding: 8px 12px; font: 12.5px var(--mono); white-space: pre-wrap; min-height: 44px; max-height: 160px; overflow: auto; }
  .io pre + pre { border-left: 1px solid var(--line); }
  .io .lbl { font-size: 11px; color: var(--muted); padding: 6px 12px 0; }
  .note { padding: 8px 12px; font-size: 12.5px; color: var(--muted); }
  footer { position: fixed; left: 0; right: 0; bottom: 0; background: var(--panel); border-top: 1px solid var(--line); padding: 10px 20px; display: flex; gap: 10px; align-items: center; flex-wrap: wrap; }
  button { font: inherit; border: 1px solid var(--line); background: #fff; border-radius: 8px; padding: 5px 11px; cursor: pointer; }
  button:hover { border-color: var(--accent); }
  button.primary { background: var(--accent); border-color: var(--accent); color: #fff; }
  input[type=range] { flex: 1; min-width: 160px; accent-color: var(--accent); }
  .stepinfo { font: 12.5px var(--mono); color: var(--muted); min-width: 210px; }
  label.toggle { display: inline-flex; gap: 6px; align-items: center; font-size: 13px; cursor: pointer; }
  .banner { padding: 8px 12px; font-size: 13px; }
  .banner.err { background: #fde7e4; color: var(--bad); }
  .banner.predict { background: #eef3ff; color: var(--accent); display: none; }
</style>
</head>
<body>
<header>
  <h1 id="title"></h1>
  <div class="meta" id="meta"></div>
  <div class="chips" id="chips"></div>
</header>
<main>
  <section class="panel">
    <h2>Code <span id="lineinfo"></span></h2>
    <div class="banner predict" id="predictBanner">Chế độ dự đoán: bấm vào dòng bạn nghĩ sẽ chạy tiếp theo.</div>
    <div class="code" id="code"></div>
  </section>
  <section class="side">
    <div class="panel" id="semPanel" style="display:none"><h2>Cấu trúc dữ liệu (theo ngữ nghĩa)</h2><div id="sem"></div></div>
    <div class="panel"><h2>Call stack <span id="depth"></span></h2><div class="frames" id="frames"></div></div>
    <div class="panel"><h2>Biến toàn cục</h2><div id="globals" style="padding:6px 10px"></div></div>
    <div class="panel"><h2>Vào / ra</h2>
      <div class="io"><div><div class="lbl">stdin</div><pre id="stdin"></pre></div><div><div class="lbl">stdout (tới bước này)</div><pre id="stdout"></pre></div></div>
    </div>
  </section>
</main>
<footer>
  <button id="first" title="Về đầu (Home)">⏮</button>
  <button id="prev" title="Lùi (←)">◀</button>
  <button id="play" class="primary" title="Chạy/Dừng (Space)">▶ Chạy</button>
  <button id="next" title="Tiến (→)">▶</button>
  <button id="last" title="Tới cuối (End)">⏭</button>
  <input type="range" id="slider" min="0" value="0">
  <span class="stepinfo" id="stepinfo"></span>
  <label class="toggle"><input type="checkbox" id="predict"> Đoán dòng tiếp theo</label>
  <span id="score" class="stepinfo" style="min-width:0"></span>
</footer>
<script id="data" type="application/json">__DATA__</script>
<script>
const D = JSON.parse(document.getElementById('data').textContent);
const T = D.trace, steps = T.steps || [], det = D.detection, hints = D.hints || {};
const lines = (T.code || '').split('\n');
const LV = {L1:'var(--l1)',L2:'var(--l2)',L3:'var(--l3)',L4:'var(--l4)',L5:'var(--l5)'};
let cur = 0, timer = null, predict = false, guesses = 0, correct = 0;

const $ = id => document.getElementById(id);
const esc = s => String(s).replace(/[&<>]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;'}[c]));
const fmt = v => v === null ? 'null' : (typeof v === 'object' ? JSON.stringify(v) : String(v));

$('title').textContent = (T.source_path || 'code.cpp') + ' — trực quan hoá từng bước';
const statusText = {finished:'chạy xong', step_limit:'dừng do vượt giới hạn bước', runtime_error:'lỗi khi chạy', compile_error:'lỗi biên dịch', timeout:'quá thời gian', tracer_error:'lỗi tracer'}[T.status] || T.status;
$('meta').innerHTML = `${steps.length} bước · ${statusText} · Độ phức tạp ước lượng: <b>${esc(det.complexity.estimate)}</b>` +
  (det.max_level ? ` · Mức cao nhất: <b>${det.max_level}</b>` : '');

// --- chips kỹ thuật
for (const t of det.techniques) {
  const c = document.createElement('span');
  c.className = 'chip' + (t.primary ? '' : ' secondary');
  c.innerHTML = `<span class="lv" style="background:${LV[t.level]}">${t.level}</span>${esc(t.name)}`;
  c.title = `${t.group}\nTham khảo: ${t.reference}\nDòng: ${t.evidence.map(e=>e.line).join(', ')}`;
  c.onmouseenter = () => t.evidence.forEach(e => lineEl(e.line)?.classList.add('ev'));
  c.onmouseleave = () => document.querySelectorAll('.ln.ev').forEach(el => el.classList.remove('ev'));
  $('chips').appendChild(c);
}
if (!det.techniques.length) $('chips').innerHTML = '<span class="meta">Chưa nhận diện được kỹ thuật đặc trưng.</span>';

// --- code
const codeEl = $('code');
lines.forEach((l, i) => {
  const d = document.createElement('div');
  d.className = 'ln'; d.dataset.line = i + 1;
  d.innerHTML = `<span class="no">${i + 1}</span><span>${esc(l) || ' '}</span>`;
  d.onclick = () => onGuess(i + 1);
  codeEl.appendChild(d);
});
function lineEl(n) { return codeEl.querySelector(`.ln[data-line="${n}"]`); }
$('stdin').textContent = T.input || '(trống)';
if (T.status !== 'finished' && T.error) {
  const b = document.createElement('div'); b.className = 'banner err'; b.textContent = T.error;
  codeEl.parentNode.insertBefore(b, codeEl);
}
(T.notes || []).forEach(n => {
  const b = document.createElement('div'); b.className = 'banner'; b.textContent = n;
  codeEl.parentNode.insertBefore(b, codeEl);
});
if (T.exit_code) {
  const b = document.createElement('div'); b.className = 'banner err';
  b.textContent = `Chương trình kết thúc với mã ${T.exit_code} (khác 0): trên online judge sẽ bị tính là lỗi khi chạy.`;
  codeEl.parentNode.insertBefore(b, codeEl);
}

// --- hiển thị giá trị
function prevValue(path) {
  if (cur === 0) return undefined;
  const p = steps[cur - 1];
  if (path[0] === 'g') return p.globals[path[1]]?.value;
  const fr = p.stack[path[1]];
  const now = steps[cur].stack[path[1]];
  if (!fr || !now || fr.func !== now.func) return undefined;
  return fr.locals[path[2]]?.value;
}
function renderValue(v, meta, prev, hiIdx) {
  if (Array.isArray(v) && meta.kind !== 'map') {
    const start = (meta.kind === 'array' && hints.__one_based) ? 0 : 0;
    let h = '<span class="arr">';
    v.forEach((x, i) => {
      const chg = Array.isArray(prev) && JSON.stringify(prev[i]) !== JSON.stringify(x);
      h += `<span class="cell${chg ? ' chg' : ''}${hiIdx && hiIdx.has(i) ? ' hl' : ''}"><i>${i + start}</i>${esc(fmt(x))}</span>`;
    });
    const total = meta.used ?? meta.size;
    if (meta.truncated || (total && total > v.length)) h += `<span class="more">… (${total ?? '?'} phần tử)</span>`;
    else if (meta.kind === 'array' && meta.size > v.length) h += `<span class="more">(mảng ${meta.size}, phần còn lại = 0)</span>`;
    return h + '</span>';
  }
  if (meta.kind === 'map' && Array.isArray(v)) {
    return '<span class="arr">' + v.map(([k, x]) => `<span class="cell"><i>${esc(fmt(k))}</i>${esc(fmt(x))}</span>`).join('') + (meta.truncated ? `<span class="more">… (${meta.size})</span>` : '') + '</span>';
  }
  return esc(fmt(v));
}
function varsTable(obj, pathFn) {
  const keys = Object.keys(obj).filter(k => !k.startsWith('__'));
  if (!keys.length) return '<div class="meta" style="padding:2px 6px">(không có)</div>';
  let h = '<table class="vars">';
  for (const k of keys) {
    const o = obj[k], prev = prevValue(pathFn(k));
    const chg = cur > 0 && prev !== undefined && JSON.stringify(prev) !== JSON.stringify(o.value);
    const isNew = cur > 0 && prev === undefined && pathFn(k)[0] !== 'g';
    h += `<tr class="${chg || isNew ? 'chg' : ''}"><td class="k" title="${esc(o.type)}">${esc(k)}</td><td class="v">${renderValue(o.value, o, prev)}</td></tr>`;
  }
  return h + '</table>';
}

// --- hiển thị theo ngữ nghĩa
function treeSVG(nodes, edges, hlSet, chgSet) {
  // nodes: [{id, label, x, y}], toạ độ đã tính
  const W = Math.max(...nodes.map(n => n.x)) + 40, H = Math.max(...nodes.map(n => n.y)) + 30;
  let s = `<svg width="${W}" height="${H}" font-family="ui-monospace,monospace" font-size="11">`;
  const pos = Object.fromEntries(nodes.map(n => [n.id, n]));
  for (const [a, b] of edges) if (pos[a] && pos[b]) s += `<line x1="${pos[a].x}" y1="${pos[a].y}" x2="${pos[b].x}" y2="${pos[b].y}" stroke="#c9c7c0"/>`;
  for (const n of nodes) {
    const hl = hlSet.has(n.id), chg = chgSet.has(n.id);
    s += `<g><rect x="${n.x - 19}" y="${n.y - 11}" width="38" height="22" rx="6" fill="${chg ? '#fff1c2' : '#fff'}" stroke="${hl ? '#2f5fd0' : '#bdbab2'}" stroke-width="${hl ? 2 : 1}"/>` +
         `<text x="${n.x}" y="${n.y + 4}" text-anchor="middle">${esc(n.label)}</text>` +
         (n.sub ? `<text x="${n.x}" y="${n.y + 21}" text-anchor="middle" fill="#a3a3a8" font-size="9">${esc(n.sub)}</text>` : '') + '</g>';
  }
  return s + '</svg>';
}
function innermostLocal(names) {
  const fr = steps[cur].stack[steps[cur].stack.length - 1];
  for (const n of names) if (fr && fr.locals[n] && typeof fr.locals[n].value === 'number') return fr.locals[n].value;
  return null;
}
function renderSemantic() {
  const st = steps[cur]; let h = '';
  const prevG = cur > 0 ? steps[cur - 1].globals : {};
  if (hints.segment_tree && st.globals[hints.segment_tree]) {
    const arr = st.globals[hints.segment_tree].value, prev = prevG[hints.segment_tree]?.value || [];
    const n = arr.length; const nodes = [], edges = [];
    const maxDepth = Math.floor(Math.log2(Math.max(1, n - 1))) + 1;
    const W = Math.max(320, Math.pow(2, maxDepth - 1) * 44);
    for (let i = 1; i < n; i++) {
      const d = Math.floor(Math.log2(i)), idx = i - Math.pow(2, d), cnt = Math.pow(2, d);
      nodes.push({id: i, label: fmt(arr[i]), sub: '#' + i, x: 20 + (idx + 0.5) * (W / cnt), y: 18 + d * 46});
      if (i > 1) edges.push([Math.floor(i / 2), i]);
    }
    const id = innermostLocal(['id', 'node', 'nd', 'x', 'k', 'p', 'v', 'idx', 'i']);
    const chg = new Set(nodes.filter(nd => JSON.stringify(prev[nd.id]) !== JSON.stringify(arr[nd.id]) && cur > 0).map(nd => nd.id));
    h += `<div class="sem"><div class="cap">Segment tree <b>${esc(hints.segment_tree)}[]</b> vẽ thành cây (nút i có con 2i, 2i+1). Viền xanh: nút đang xét${id !== null ? ' (id = ' + id + ')' : ''}; nền vàng: vừa thay đổi.</div>${nodes.length ? treeSVG(nodes, edges, new Set(id !== null ? [id] : []), chg) : '<div class="meta">Cây chưa có giá trị.</div>'}</div>`;
  }
  if (hints.dsu && st.globals[hints.dsu]) {
    const p = st.globals[hints.dsu].value; const prev = prevG[hints.dsu]?.value || [];
    const kids = {}; const roots = [];
    p.forEach((par, i) => { if (typeof par !== 'number') return; if (par === i) roots.push(i); else (kids[par] = kids[par] || []).push(i); });
    const nodes = [], edges = []; let xCursor = 20;
    const place = (u, d) => { const ch = kids[u] || []; let xs = [];
      for (const c of ch) { xs.push(place(c, d + 1)); edges.push([u, c]); }
      const x = xs.length ? (xs[0] + xs[xs.length - 1]) / 2 : (xCursor += 46) - 23;
      nodes.push({id: u, label: String(u), x, y: 18 + d * 44}); return x; };
    roots.filter(r => r !== 0 || kids[0]).forEach(r => place(r, 0));
    const chg = new Set(p.map((x, i) => (cur > 0 && prev[i] !== x) ? i : -1).filter(i => i >= 0));
    const xv = innermostLocal(['x', 'u', 'a', 'v', 'b']);
    h += `<div class="sem"><div class="cap">DSU <b>${esc(hints.dsu)}[]</b> vẽ thành rừng: mỗi cây là một tập, gốc là đại diện. Nền vàng: vừa đổi cha (nén đường / hợp nhất).</div>${nodes.length ? treeSVG(nodes, edges, new Set(xv !== null ? [xv] : []), chg) : ''}</div>`;
  }
  if (hints.fenwick && st.globals[hints.fenwick]) {
    const b = st.globals[hints.fenwick].value; const prev = prevG[hints.fenwick]?.value || [];
    let row = '<span class="arr">';
    for (let i = 1; i < b.length; i++) {
      const lo = i - (i & -i) + 1;
      row += `<span class="cell${cur > 0 && prev[i] !== b[i] ? ' chg' : ''}"><i>${i}</i>${esc(fmt(b[i]))}<i>[${lo}..${i}]</i></span>`;
    }
    h += `<div class="sem"><div class="cap">Fenwick <b>${esc(hints.fenwick)}[]</b>: ô i lưu tổng đoạn [i − (i &amp; −i) + 1 .. i].</div>${row}</span></div>`;
  }
  $('semPanel').style.display = h ? '' : 'none';
  $('sem').innerHTML = h;
}

// --- vẽ một bước
function render() {
  if (!steps.length) { $('stepinfo').textContent = 'Không có bước nào'; return; }
  const st = steps[cur];
  document.querySelectorAll('.ln.cur').forEach(el => el.classList.remove('cur'));
  const le = lineEl(st.line); if (le) { le.classList.add('cur'); if (!predict) le.scrollIntoView({block: 'nearest'}); }
  $('lineinfo').textContent = `dòng ${st.line} · ${st.func}()`;
  $('depth').textContent = `độ sâu ${st.depth}`;
  $('frames').innerHTML = st.stack.map((fr, i) =>
    `<div class="frame${i === st.stack.length - 1 ? ' top' : ''}"><div class="fh">${esc(fr.func)}()<span>dòng ${fr.line}</span></div>${varsTable(fr.locals, k => ['l', i, k])}</div>`).join('');
  $('globals').innerHTML = varsTable(st.globals, k => ['g', k]);
  $('stdout').textContent = (T.stdout || '').slice(0, st.stdout_len ?? (T.stdout || '').length);
  $('slider').value = cur;
  $('stepinfo').textContent = `bước ${cur + 1}/${steps.length}`;
  renderSemantic();
}
function go(i) { cur = Math.max(0, Math.min(steps.length - 1, i)); render(); }
function next() {
  if (predict && cur < steps.length - 1) { $('predictBanner').style.display = 'block'; return; }
  go(cur + 1);
}
function onGuess(line) {
  if (!predict || cur >= steps.length - 1) return;
  const actual = steps[cur + 1].line; guesses++;
  const ok = line === actual; if (ok) correct++;
  const el = lineEl(line); el.classList.add(ok ? 'guess-ok' : 'guess-bad');
  setTimeout(() => el.classList.remove('guess-ok', 'guess-bad'), 700);
  $('score').textContent = `đoán đúng ${correct}/${guesses}`;
  go(cur + 1);
}
$('slider').max = Math.max(0, steps.length - 1);
$('slider').oninput = e => go(+e.target.value);
$('first').onclick = () => go(0);
$('last').onclick = () => go(steps.length - 1);
$('prev').onclick = () => go(cur - 1);
$('next').onclick = next;
$('play').onclick = () => {
  if (timer) { clearInterval(timer); timer = null; $('play').textContent = '▶ Chạy'; return; }
  $('play').textContent = '⏸ Dừng';
  timer = setInterval(() => { if (cur >= steps.length - 1) { $('play').click(); return; } go(cur + 1); }, 450);
};
$('predict').onchange = e => { predict = e.target.checked; $('predictBanner').style.display = predict ? 'block' : 'none'; if (predict && timer) $('play').click(); };
document.addEventListener('keydown', e => {
  if (e.key === 'ArrowRight') next(); else if (e.key === 'ArrowLeft') go(cur - 1);
  else if (e.key === 'Home') go(0); else if (e.key === 'End') go(steps.length - 1);
  else if (e.key === ' ') { e.preventDefault(); $('play').click(); }
});
render();
</script>
</body>
</html>
"""


def build(trace, detection=None, title=None):
    detection = detection or detect(trace.get("code", ""))
    data = {"trace": trace, "detection": detection, "hints": semantic_hints(trace.get("code", ""), detection)}
    payload = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    return (TEMPLATE.replace("__TITLE__", title or f"{trace.get('source_path', 'code')} — CP Visualizer")
            .replace("__DATA__", payload))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("trace")
    ap.add_argument("--out", default="viewer.html")
    args = ap.parse_args()
    trace = json.load(open(args.trace))
    with open(args.out, "w") as f:
        f.write(build(trace))
    print(args.out)


if __name__ == "__main__":
    main()

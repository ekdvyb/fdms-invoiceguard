/* FDMS Fleet dashboard - reads only the dashboard DB; branches are contacted only by "Pull". */
(() => {
  const $ = (s, r = document) => r.querySelector(s);
  const CSRF = document.querySelector('meta[name=csrf]').content;
  const LABEL = { OPEN: 'Open', CLOSING: 'Closing', CLOSED: 'Closed', FAILED: 'Close failed', UNKNOWN: 'Unknown' };
  const COLOR = { OPEN: '#38bdf8', CLOSING: '#f59e0b', CLOSED: '#22c55e', FAILED: '#ef4444', UNKNOWN: '#667085' };
  const RECON_LABEL = { AUTO: 'Auto', MANUAL: 'Manual', AUTO_FAILED: 'Auto close failed', UNKNOWN: 'Unknown' };
  let D = null, filter = 'all', sortKey = 'attention', sortDir = 1, term = '', pollTimer = null, wasActive = false, openBranch = null;

  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  function reconTag(state, raw) {
    if (!state && !raw) return '';
    const k = state || 'UNKNOWN';
    const label = k === 'UNKNOWN' ? (raw || 'Not read') : (RECON_LABEL[k] || raw || k);
    return `<span class="recon ${esc(k)}" title="Reconciliation Mode${raw ? ': ' + esc(raw) : ''}">${esc(label)}</span>`;
  }
  const num = n => (n === null || n === undefined) ? '—' : Number(n).toLocaleString();
  const pd = s => s ? new Date(s.replace(' ', 'T')) : null;
  const fmt = s => { const d = pd(s); return d ? d.toLocaleString([], { day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit', hour12: false }) : '—'; };
  const ago = s => {
    const d = pd(s); if (!d) return 'never';
    const m = Math.round((Date.now() - d) / 60000);
    return m < 1 ? 'just now' : m < 60 ? m + ' min ago' : m < 1440 ? Math.round(m / 60) + ' h ago' : Math.round(m / 1440) + ' d ago';
  };
  const dur = (a, b) => { const m = Math.max(0, Math.round((b - a) / 60000)); return Math.floor(m / 60) + 'h ' + String(m % 60).padStart(2, '0') + 'm'; };

  async function api(action, opts = {}, qs = '') {
    const r = await fetch('api.php?action=' + action + qs, opts.body ? { method: 'POST', headers: { 'X-CSRF': CSRF, 'Content-Type': 'application/json' }, body: JSON.stringify(opts.body) } : opts.post ? { method: 'POST', headers: { 'X-CSRF': CSRF } } : {});
    if (r.status === 401) { location.reload(); return {}; }
    const j = await r.json();
    if (!r.ok) throw new Error(j.error || r.statusText);
    return j;
  }
  function toast(msg, kind = '') {
    const t = document.createElement('div'); t.className = 'toast ' + kind; t.textContent = msg;
    $('#toasts').append(t); setTimeout(() => t.remove(), 6000);
  }

  // ---- derived per-branch facts ------------------------------------------------
  function facts(b) {
    const now = pd(D.now), opened = pd(b.opened_at);
    const err = b.last_error && !b.last_error.startsWith('Status values');
    const f = {
      never: !!b.never, unreach: !!err, failed: +b.failed_days > 0,
      overdue: b.current_state === 'OPEN' && opened && (now - opened) / 36e5 > D.warn_hours,
      stale: b.last_ok_at && (now - pd(b.last_ok_at)) / 36e5 > D.stale_hours
    };
    f.attn = f.failed || f.unreach || f.overdue || f.stale;
    return f;
  }

  // ---- render ------------------------------------------------------------------
  function renderKpis() {
    const B = D.branches, F = B.map(facts);
    const cnt = k => F.filter(x => x[k]).length;
    const open = B.filter(b => b.current_state === 'OPEN').length, closed = B.filter(b => b.current_state === 'CLOSED').length;
    const today = B.reduce((s, b) => s + (+b.invoices_current || 0), 0), m30 = B.reduce((s, b) => s + (+b.invoices_30d || 0), 0);
    const K = [
      ['Branches', B.length, '#3b82f6', 'all', ''], ['Day open', open, '#38bdf8', 'open', ''], ['Day closed', closed, '#22c55e', 'closed', ''],
      ['Failed closes', cnt('failed'), '#ef4444', 'failed', 'branches'], ['Unreachable', cnt('unreach') + cnt('never'), '#667085', 'unreach', ''],
      ['Invoices · current days', num(today), '#a78bfa', 'all', num(m30) + ' in 30d']
    ];
    $('#kpis').innerHTML = K.map(([l, v, c, f, s]) => `<div class="kpi" style="--c:${c}" data-f="${f}"><small>${l}</small><b>${v}</b><span>${s}</span></div>`).join('');
    $('#kpis').querySelectorAll('.kpi').forEach(e => e.onclick = () => { filter = e.dataset.f; renderChips(); renderRows(); });
  }

  const FILTERS = [['all', 'All'], ['attn', 'Needs attention'], ['open', 'Open'], ['closed', 'Closed'], ['failed', 'Failed close'], ['unreach', 'Unreachable']];
  function matches(b, f) {
    const x = facts(b);
    return f === 'all' || (f === 'attn' && x.attn) || (f === 'open' && b.current_state === 'OPEN') || (f === 'closed' && b.current_state === 'CLOSED')
      || (f === 'failed' && x.failed) || (f === 'unreach' && (x.unreach || x.never));
  }
  function renderChips() {
    $('#chips').innerHTML = FILTERS.map(([k, l]) => `<button class="chip ${filter === k ? 'on' : ''}" data-k="${k}">${l}<em>${D.branches.filter(b => matches(b, k)).length}</em></button>`).join('');
    $('#chips').querySelectorAll('.chip').forEach(e => e.onclick = () => { filter = e.dataset.k; renderChips(); renderRows(); });
  }

  function spark(trend, w = 112, h = 26) {
    if (!trend.length) return '<span class="zero">—</span>';
    const max = Math.max(1, ...trend.map(t => t.n || 0)), bw = w / 7, g = 3;
    const pad = 7 - trend.length;
    return `<svg class="spark" width="${w}" height="${h}" viewBox="0 0 ${w} ${h}">` + trend.map((t, i) => {
      const v = t.n || 0, bh = Math.max(2, v / max * (h - 2)), x = (i + pad) * bw;
      return `<rect x="${x + g / 2}" y="${h - bh}" width="${bw - g}" height="${bh}" rx="2" fill="${COLOR[t.s] || COLOR.UNKNOWN}" opacity="${t.s === 'OPEN' ? .55 : 1}"><title>Day ${esc(t.d)} · ${LABEL[t.s] || t.s}${t.r ? ' · recon ' + (RECON_LABEL[t.r] || t.r) : ''} · ${num(t.n)} invoices</title></rect>`;
    }).join('') + '</svg>';
  }

  const SORT = {
    attention: b => { const f = facts(b); return -(f.failed * 8 + f.unreach * 4 + f.overdue * 2 + f.stale); },
    branch: b => b.branch.toLowerCase(), day: b => +b.current_day_seq || 0, state: b => b.current_state || 'z',
    recon: b => b.current_recon_state || 'z', time: b => b.opened_at || '', inv: b => +b.invoices_current || 0,
    failed: b => +b.failed_days || 0, pulled: b => b.last_pull_at || ''
  };
  function renderRows() {
    let L = D.branches.filter(b => matches(b, filter) && b.branch.toLowerCase().includes(term));
    const k = SORT[sortKey];
    L.sort((a, b) => { const x = k(a), y = k(b); return (x < y ? -1 : x > y ? 1 : a.branch.localeCompare(b.branch)) * sortDir; });
    document.querySelectorAll('th[data-s]').forEach(th => { th.classList.remove('asc', 'desc'); if (th.dataset.s === sortKey) th.classList.add(sortDir > 0 ? 'asc' : 'desc'); });
    $('#rows').innerHTML = L.map(b => {
      const f = facts(b), now = pd(D.now), opened = pd(b.opened_at);
      const state = b.current_state ? `<span class="pill ${b.current_state}">${LABEL[b.current_state] || b.current_state}</span>` : '<span class="pill none">No data</span>';
      const flags = (f.overdue ? `<span class="flag" title="Open longer than ${D.warn_hours}h">OPEN ${dur(opened, now)}</span>` : '')
        + (f.unreach ? `<span class="flag bad" title="${esc(b.last_error)}">UNREACHABLE</span>` : '') + (f.stale && !f.unreach ? '<span class="flag">STALE DATA</span>' : '');
      const when = b.current_state === 'OPEN' ? 'Opened ' + fmt(b.opened_at) : b.closed_at ? 'Closed ' + fmt(b.closed_at) : '—';
      return `<tr data-b="${esc(b.branch)}" class="${f.failed || f.unreach ? 'attn' : ''} ${b.never ? 'dim' : ''}">
        <td><span class="name">${esc(b.branch)}</span></td>
        <td>${b.current_day ? '#' + esc(b.current_day) : '—'}</td><td>${state}${flags}</td>
        <td>${reconTag(b.current_recon_state, b.current_recon_mode) || '<span class="zero">—</span>'}</td>
        <td>${when}</td><td class="r">${num(b.invoices_current)}<span class="sub">${b.invoices_30d ? num(b.invoices_30d) + ' / 30d' : ''}</span></td>
        <td>${spark(b.trend)}</td>
        <td class="r">${+b.failed_days ? `<span class="badge" title="Oldest: day ${esc(b.oldest_failed_day)}">${b.failed_days}</span>` : '<span class="zero">0</span>'}</td>
        <td>${ago(b.last_pull_at)}<span class="sub">${b.last_ms ? (b.last_ms / 1000).toFixed(1) + ' s' : ''}</span></td>
        <td class="act"><button class="btn" data-pull="${esc(b.branch)}">Pull</button></td></tr>`;
    }).join('') || '<tr><td colspan="10" style="padding:30px;text-align:center;color:var(--mute)">No branches match.</td></tr>';
  }

  // ---- drawer ------------------------------------------------------------------
  async function showBranch(name) {
    openBranch = name;
    $('#dName').textContent = name; $('#dSub').innerHTML = ''; $('#dBody').innerHTML = '<p style="color:var(--mute)">Loading…</p>';
    $('#drawer').classList.add('open'); $('#scrim').classList.add('on');
    const j = await api('history', {}, '&limit=90&branch=' + encodeURIComponent(name)), b = j.branch || {}, days = j.days;
    $('#dSub').innerHTML = b.current_state ? `<span class="pill ${b.current_state}">${LABEL[b.current_state] || b.current_state}</span> ${reconTag(b.current_recon_state, b.current_recon_mode)} <span class="sub" style="display:inline;margin-left:8px">day #${esc(b.current_day)} · pulled ${ago(b.last_pull_at)}</span>` : '';
    const series = days.slice(0, 30).reverse(), max = Math.max(1, ...series.map(d => +d.invoices || 0)), W = 580, H = 110, bw = W / Math.max(series.length, 1);
    const chart = series.length ? `<svg viewBox="0 0 ${W} ${H + 16}" width="100%">${series.map((d, i) => { const h = Math.max(2, (+d.invoices || 0) / max * H); return `<rect x="${i * bw + 1.5}" y="${H - h}" width="${bw - 3}" height="${h}" rx="2" fill="${COLOR[d.state] || COLOR.UNKNOWN}"><title>Day ${esc(d.day_no)} · ${LABEL[d.state] || d.state} · ${num(d.invoices)} invoices</title></rect>`; }).join('')}
      <text x="0" y="${H + 13}" fill="#667085" font-size="10">day ${esc(series[0].day_no)}</text><text x="${W}" y="${H + 13}" fill="#667085" font-size="10" text-anchor="end">day ${esc(series.at(-1).day_no)}</text></svg>` : '<span class="zero">No history pulled yet.</span>';
    const failed = days.filter(d => d.state === 'FAILED');
    $('#dBody').innerHTML = `
      ${b.last_error ? `<div class="errbox"><b>Last pull problem:</b> ${esc(b.last_error)}</div>` : ''}
      <div class="mini"><div><small>Invoices · current day</small><b>${num(b.invoices_current)}</b></div><div><small>Failed days</small><b style="color:${failed.length ? '#ef4444' : 'inherit'}">${failed.length}</b></div><div><small>Pull time</small><b>${b.last_ms ? (b.last_ms / 1000).toFixed(1) + ' s' : '—'}</b></div></div>
      <div class="chart"><h4>Invoices per fiscal day · last ${series.length}</h4>${chart}</div>
      <div style="display:flex;gap:8px;margin-bottom:14px"><button class="btn primary" data-pull="${esc(name)}">⟳ Pull this branch</button><a class="btn" href="api.php?action=export&branch=${encodeURIComponent(name)}">Export history</a></div>
      <table class="dtable"><thead><tr><th>Day</th><th>Status</th><th>Recon mode</th><th>Opened</th><th>Closed</th><th class="r">Invoices</th></tr></thead><tbody>
      ${days.map(d => `<tr><td>#${esc(d.day_no)}</td><td><span class="pill ${d.state}">${LABEL[d.state] || d.state}</span></td><td>${reconTag(d.recon_state, d.recon_mode) || '<span class="zero">—</span>'}</td><td>${fmt(d.opened_at)}</td><td>${fmt(d.closed_at)}</td><td class="r">${num(d.invoices)}</td></tr>`).join('') || '<tr><td colspan="6" class="zero">No days stored.</td></tr>'}
      </tbody></table>`;
  }
  const closeDrawer = () => { $('#drawer').classList.remove('open'); $('#scrim').classList.remove('on'); openBranch = null; };

  // ---- pull --------------------------------------------------------------------
  function renderRun(run, log) {
    const act = run && ['queued', 'running', 'cancelling'].includes(run.status);
    $('#pullBtn').disabled = act; $('#cancelBtn').classList.toggle('hidden', !act);
    const pct = run && +run.total ? Math.round(run.done / run.total * 100) : 0;
    $('#pullbar').style.width = (act ? Math.max(pct, 4) : run ? 100 : 0) + '%';
    $('#pullbar').style.background = act ? '' : run && run.status === 'done' && +run.failed === 0 ? '#22c55e' : run && run.failed > 0 ? '#f59e0b' : '';
    if (!run) { $('#pulltext').textContent = 'No data yet — press “Pull all branches”.'; return; }
    if (act) {
      const last = log && log[0] ? ` · ${log[0].branch} ${+log[0].ok ? '✓' : '✗'}` : '';
      $('#pulltext').textContent = `${run.status === 'cancelling' ? 'Stopping…' : 'Pulling'} ${run.done}/${run.total}${last}`;
    } else {
      $('#pulltext').textContent = `Last pull ${ago(run.finished_at || run.started_at)} · ${run.ok} ok${+run.failed ? ', ' + run.failed + ' unreachable' : ''} · ${run.status}`;
    }
  }
  async function poll() {
    try {
      const s = await api('pull_status'); renderRun(s.run, s.log);
      const act = s.run && ['queued', 'running', 'cancelling'].includes(s.run.status);
      if (act) { wasActive = true; if (!pollTimer) pollTimer = setInterval(poll, 1500); }
      else {
        clearInterval(pollTimer); pollTimer = null;
        if (wasActive) { wasActive = false; await load(); if (openBranch) showBranch(openBranch); toast(`Pull ${s.run.status}: ${s.run.ok} ok, ${s.run.failed} failed`, +s.run.failed ? 'bad' : 'ok'); }
      }
    } catch (e) { /* transient */ }
  }
  async function startPull(branches) {
    try {
      const r = await api('pull_start', { body: { branches: branches || [] } });
      toast(`Pull started (${r.total} branch${r.total === 1 ? '' : 'es'}). Branch databases are read gently, 4 at a time.`);
      wasActive = true; poll();
    } catch (e) { toast(e.message, 'bad'); }
  }

  // ---- data --------------------------------------------------------------------
  async function load() {
    try { D = await api('overview'); } catch (e) { $('#pulltext').textContent = e.message; return; }
    renderKpis(); renderChips(); renderRows(); if (!pollTimer) renderRun(D.run, null);
    if (D.active && !pollTimer) poll();
  }

  document.addEventListener('click', e => {
    const p = e.target.closest('[data-pull]'); if (p) { e.stopPropagation(); startPull([p.dataset.pull]); return; }
    const tr = e.target.closest('#rows tr[data-b]'); if (tr) showBranch(tr.dataset.b);
  });
  document.querySelectorAll('th[data-s]').forEach(th => th.onclick = () => { sortDir = sortKey === th.dataset.s ? -sortDir : 1; sortKey = th.dataset.s; renderRows(); });
  $('#search').oninput = e => { term = e.target.value.trim().toLowerCase(); renderRows(); };
  $('#pullBtn').onclick = () => confirm('Pull all branches now?\nThis reads each branch database (read-only, low priority).') && startPull();
  $('#cancelBtn').onclick = () => api('pull_cancel', { post: true }).then(() => toast('Stopping after the branches in progress…'));
  $('#dClose').onclick = $('#scrim').onclick = closeDrawer;
  document.addEventListener('keydown', e => e.key === 'Escape' && closeDrawer());
  load(); setInterval(() => { if (!document.hidden) load(); }, 30000);
})();

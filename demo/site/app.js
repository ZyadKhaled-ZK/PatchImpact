/* PatchImpact interactive demo — reads data.js, no network, no backend. */
(() => {
  'use strict';

  const D = window.PATCHIMPACT_DATA;
  if (!D || !D.scenarios || !D.scenarios.length) {
    document.body.innerHTML = '<p style="color:#ff7b87;padding:40px;font-family:monospace">' +
      'data.js is missing. Run: python demo/site/build_data.py</p>';
    return;
  }

  const $ = (id) => document.getElementById(id);
  const esc = (v) => String(v == null ? '' : v).replace(/[&<>"']/g, (c) => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
  }[c]));
  const pct = (n) => `${Number(n || 0).toFixed(1)}%`;
  /* The pipeline writes evidence in Arabic by default; translate the short
     structural phrases so the UI stays English. Raw issue bodies stay intact. */
  const AR = [
    [/ملف متغيّر مباشرة:\s*/g, 'Changed directly: '],
    [/متأثر على مسافة (\d+):/g, 'Affected at depth $1: '],
    [/بيستخدم/g, 'uses'],
    [/بيسلسل/g, 'serializes'],
    [/في نفس namespace\s*/g, 'shares namespace '],
    [/الكود ده اتغيّر ومفيش أي اختبار بيغطيه/g, 'This code changed and has no covering test'],
    [/اتغيّر ومفيش أي اختبار بيغطيه/g, 'changed with no covering test'],
    [/مطابق لقاعدة ignore/g, 'Matches an ignore rule'],
    [/نوع ملف غير مؤثر/g, 'Non-impactful file type'],
  ];
  const human = (v) => AR.reduce((s, [re, to]) => s.replace(re, to), String(v == null ? '' : v));
  const etext = (v) => esc(human(v));
  const accentVar = { red: '--red', amber: '--amber', green: '--green', slate: '--slate', violet: '--violet', cyan: '--cyan' };
  const state = {
    i: 0, view: 'overview', highlight: true, flow: 0,
    planFilter: 'selected', planSearch: '', decisionFilter: 'all', node: null,
  };
  const scenario = () => D.scenarios[state.i];

  function applyAccent() {
    const s = scenario();
    document.documentElement.style.setProperty('--accent', `var(${accentVar[s.accent] || '--blue'})`);
  }

  function badge(status) {
    const cls = status === 'ok' ? 'ok' : status === 'degraded' ? 'degraded' : 'bad';
    return `<span class="badge ${cls}">${esc(status)}</span>`;
  }

  /* ---------- hero + scenario strip ---------- */
  function renderHero() {
    const m = D.meta;
    const cards = [
      [m.total_tests, 'Tests in project'],
      [pct(m.avg_reduction), 'Average reduction'],
      [m.seeded_regressions, 'Regressions caught'],
      [m.unit_tests, 'Unit tests passing'],
    ];
    $('heroStats').innerHTML = cards.map(([v, label]) =>
      `<div class="stat"><b>${esc(v)}</b><span>${esc(label)}</span></div>`).join('');
  }

  function renderStrip() {
    $('scenarioStrip').innerHTML = D.scenarios.map((s, i) => `
      <button data-i="${i}" class="${i === state.i ? 'active' : ''}">
        <span class="dot ${esc(s.accent)}"></span>
        <span class="sid">${esc(s.id)}</span>
        <span class="stitle">${esc(s.title)}</span>
      </button>`).join('');
  }

  function renderScenarioGrid() {
    $('scenarioGrid').innerHTML = D.scenarios.map((s, i) => `
      <article class="scard" data-i="${i}" style="--scolor:var(${accentVar[s.accent] || '--blue'})">
        <div class="top"><span class="sid">${esc(s.id)}</span>${badge(s.status)}</div>
        <h3>${esc(s.title)}</h3>
        <p>${esc(s.description)}</p>
        <div class="metrics">
          <div><b>${s.metrics.selected_tests}/${s.metrics.total_tests}</b>tests run</div>
          <div><b>${pct(s.metrics.reduction_pct)}</b>reduction</div>
          <div><b>${s.metrics.regressions}</b>regressions</div>
        </div>
        <div class="go">Open scenario →</div>
      </article>`).join('');
  }

  /* ---------- overview ---------- */
  function renderOverview() {
    const s = scenario(), m = s.metrics;
    $('ovTitle').textContent = `${s.id} — ${s.title}`;
    $('ovDesc').textContent = s.description;
    $('ovKicker').textContent = s.kicker;
    $('ovStatus').outerHTML = badge(s.status).replace('class="badge', 'id="ovStatus" class="badge');
    $('ovQuestion').innerHTML = `<strong>Question:</strong> ${esc(s.question)}`;

    const kpis = [
      [m.selected_tests + ' / ' + m.total_tests, 'Tests selected'],
      [pct(m.reduction_pct), 'Work avoided'],
      [m.regressions, 'Regressions found'],
      [m.duration_s + 's', 'Wall time'],
    ];
    $('ovKpis').innerHTML = kpis.map(([v, l]) =>
      `<div class="kpi"><b>${esc(v)}</b><span>${esc(l)}</span></div>`).join('');

    $('ovChangedCount').textContent = `(${s.changed.length})`;
    $('ovChanged').innerHTML = s.changed.length ? s.changed.map((c) => `
      <div class="file ${c.ignored ? 'ignored' : ''}">
        <span class="kind">${esc(c.kind)}</span>
        <span class="path" title="${esc(c.path)}">${esc(c.path)}</span>
        <span class="state">${c.ignored ? 'ignored' : esc(c.status)}</span>
      </div>`).join('') : '<p class="muted">No changed files.</p>';

    const actors = {};
    s.decisions.forEach((d) => { actors[d.actor] = (actors[d.actor] || 0) + 1; });
    const narr = s.decisions.find((d) => d.kind === 'narration');
    const escalated = s.decisions.filter((d) => d.escalated).length;
    const effects = [...new Set(s.decisions.map((d) => d.side_effect).filter((x) => x && x !== 'none'))];
    const rows = [
      ['Decisions recorded', s.decisions.length],
      ['Actors', Object.entries(actors).map(([k, v]) => `${k} ×${v}`).join(' · ') || '—'],
      ['Escalations', `${escalated} ${escalated ? '→ human should review' : ''}`],
      ['Narration source', narr ? narr.actor : 'none (no failures)'],
      ['Side effects', effects.join(', ') || 'none'],
      ['Fallback', s.fallback && s.fallback.triggered ? 'YES — all tests' : 'not needed'],
    ];
    $('ovPulse').innerHTML = rows.map(([k, v]) => `
      <div class="pulse-row"><span>${esc(k)}</span><b class="${k === 'Escalations' && escalated ? 'warn-text' : ''}">${esc(v)}</b></div>`).join('');
  }

  /* ---------- decision flow ---------- */
  const FLOW = [
    { name: 'Diff & state', desc: 'isolated base/head worktrees', kinds: ['state', 'scope'], detail: 'Each run gets two detached git worktrees. Path classification and ignore globs decide what enters analysis.' },
    { name: 'Index & graph', desc: 'C# AST + .meta GUIDs', kinds: [], detail: 'A single pass builds the Script ↔ GUID ↔ Prefab/Scene graph and discovers all EditMode/PlayMode tests.' },
    { name: 'Impact', desc: 'reverse transitive closure', kinds: ['fallback'], detail: 'Seeds start at confidence 1.0. Weighted edges propagate confidence; global changes trigger the safety fallback.' },
    { name: 'Selection', desc: 'confidence gate ≥ 0.5', kinds: ['selection'], detail: 'A test runs only when max(link × confidence) clears the threshold. Exclusions and gaps are recorded with reasons.' },
    { name: 'Run & classify', desc: 'base vs head + reruns', kinds: ['runner', 'classification'], detail: 'The same NUnit3 XML contract comes from Unity CLI or the dotnet shim. Failures become regression / pre-existing / flaky / unverified.' },
    { name: 'Govern & publish', desc: 'permission + dedup', kinds: ['narration', 'permission', 'publication'], detail: 'The LLM writes prose only. PermissionGate checks opt-in, mode, repo, token and an issue cap before any write.' },
  ];

  function renderFlow() {
    $('flowStages').innerHTML = FLOW.map((f, i) => `
      <div class="stage ${i === state.flow ? 'active' : ''}" data-i="${i}">
        <span class="link">›</span>
        <span class="num">0${i + 1}</span>
        <h4>${esc(f.name)}</h4>
        <p>${esc(f.desc)}</p>
      </div>`).join('');

    const f = FLOW[state.flow], s = scenario();
    const decisions = s.decisions.filter((d) => f.kinds.includes(d.kind));
    let body = `<h3>${esc(f.name)}</h3><p>${esc(f.detail)}</p>`;
    if (!decisions.length) {
      body += `<div class="mini-table"><table><tr><th>Project graph</th><th>Value</th></tr>
        <tr><td>Nodes</td><td>${D.graph.nodes.length}</td></tr>
        <tr><td>Edges</td><td>${D.graph.edges.length}</td></tr>
        <tr><td>Prefabs / Scenes</td><td>${D.graph.nodes.filter((n) => n.kind === 'prefab' || n.kind === 'scene').length}</td></tr>
        <tr><td>Tests discovered</td><td>${s.total_tests}</td></tr>
        </table></div>`;
    } else {
      body += `<div class="mini-table"><table><tr><th>#</th><th>Decision</th><th>Rule</th><th>Conf.</th><th>Side effect</th></tr>` +
        decisions.map((d) => `<tr><td>${d.id}</td><td><code>${esc(d.kind)}</code></td>
          <td><code>${esc(d.rule)}</code></td><td>${d.confidence == null ? '—' : d.confidence}</td>
          <td>${esc(d.side_effect)}</td></tr>`).join('') + '</table></div>';
    }
    $('flowDetail').innerHTML = body;
  }

  /* ---------- impact graph ---------- */
  const GRAPH_COLORS = {
    script: '#7aa2ff', prefab: '#ffc866', scene: '#b79bff', asmdef: '#ff7b87',
    asset: '#5ed6d0', settings: '#8fa3bb', test: '#61d99a',
  };
  const groupOf = (n) => n.path && /Tests?\//.test(n.path) ? 'test' : (n.kind || 'script');

  function layoutGraph() {
    const groups = {};
    D.graph.nodes.forEach((n) => {
      const g = groupOf(n);
      (groups[g] = groups[g] || []).push(n);
    });
    const xs = { settings: 60, asmdef: 60, prefab: 150, scene: 150, asset: 150, script: 520, test: 910 };
    const pos = {};
    Object.entries(groups).forEach(([g, nodes]) => {
      const x = xs[g] != null ? xs[g] : 300;
      nodes.forEach((n, i) => {
        pos[n.id] = { x, y: 52 + i * (g === 'test' ? 20.5 : 25), g, node: n };
      });
    });
    return pos;
  }

  function renderGraph() {
    const s = scenario();
    const impacted = new Set(s.impact.map((i) => i.node_id));
    const pos = layoutGraph();
    const w = (g) => g === 'test' ? 215 : g === 'script' ? 270 : 205;
    const edgeLines = D.graph.edges.map((e) => {
      const a = pos[e.src], b = pos[e.dst];
      if (!a || !b) return '';
      const hot = state.highlight && impacted.has(e.src) && impacted.has(e.dst);
      const dim = state.highlight && !hot;
      const x1 = a.x + w(a.g), y1 = a.y + 7, x2 = b.x, y2 = b.y + 7;
      return `<line class="edge ${hot ? 'hot' : ''} ${dim ? 'dim' : ''}" x1="${x1}" y1="${y1}" x2="${x2}" y2="${y2}"><title>${esc(e.relation)} · ${esc(e.weight)}</title></line>`;
    }).join('');

    const nodes = D.graph.nodes.map((n) => {
      const p = pos[n.id];
      const hit = state.highlight && impacted.has(n.id);
      const dim = state.highlight && !hit;
      const selected = state.node === n.id;
      const name = n.name.length > 26 ? n.name.slice(0, 25) + '…' : n.name;
      return `<g class="node ${dim ? 'dim' : ''} ${hit ? 'hit' : ''} ${selected ? 'selected' : ''}" data-id="${esc(n.id)}">
        <rect x="${p.x}" y="${p.y}" width="${w(p.g)}" height="16" rx="5"
          fill="${GRAPH_COLORS[p.g] || '#7aa2ff'}" fill-opacity="${hit || !state.highlight ? .24 : .09}"
          stroke="${GRAPH_COLORS[p.g] || '#7aa2ff'}" stroke-opacity="${hit || !state.highlight ? .95 : .4}"/>
        <text x="${p.x + 8}" y="${p.y + 12}">${esc(name)}</text>
        <title>${esc(n.path)} · ${esc(n.kind)}</title>
      </g>`;
    }).join('');

    $('graphSvg').innerHTML =
      `<defs><marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="5" markerHeight="5" orient="auto">
        <path d="M0,0 L10,5 L0,10 z" fill="#5c6c85"/></marker></defs>` +
      `<g marker-end="url(#arrow)">${edgeLines}</g>${nodes}`;
    $('graphCounts').textContent = `${D.graph.nodes.length} nodes · ${D.graph.edges.length} edges`;
    $('graphLegend').innerHTML = Object.entries(GRAPH_COLORS).map(([k, v]) =>
      `<span><i style="background:${v}"></i>${esc(k)}</span>`).join('') +
      `<span><i style="background:#ffc866;box-shadow:0 0 0 2px #fff"></i>in impact closure</span>`;

    const node = D.graph.nodes.find((n) => n.id === state.node);
    if (!node) {
      $('nodeDetail').innerHTML = '<p class="muted">Select a node to inspect it.</p>';
    } else {
      const impactItem = s.impact.find((i) => i.node_id === node.id);
      const links = D.graph.edges.filter((e) => e.src === node.id || e.dst === node.id);
      const kv = [
        ['Kind', node.kind], ['Path', node.path], ['GUID', node.guid || '—'],
        ['Assembly', node.assembly || '—'], ['Links', links.length],
        ['Impact', impactItem ? `confidence ${impactItem.confidence} · depth ${impactItem.depth}` : 'not in closure'],
      ];
      $('nodeDetail').innerHTML = `<h3>${esc(node.name)}</h3>` + kv.map(([k, v]) =>
        `<div class="kv"><span>${esc(k)}</span><b>${esc(v)}</b></div>`).join('') +
        (impactItem && impactItem.reasons.length ? `<p class="muted" style="margin-top:10px">${etext(impactItem.reasons.join(' · '))}</p>` : '');
    }
  }

  /* ---------- test plan ---------- */
  function renderPlan() {
    const s = scenario(), q = state.planSearch.toLowerCase().trim();
    const match = (v) => !q || String(v || '').toLowerCase().includes(q);
    let html = '';

    if (state.planFilter === 'selected') {
      const rows = s.selection.filter((x) => match(x.id) || match(x.path) || match(x.reason));
      html = `<div class="bar"><i style="width:${pct(s.metrics.reduction_pct)}"></i></div>
        <p class="muted">${rows.length} selected · ${pct(s.metrics.reduction_pct)} of the suite avoided</p>`;
      html += rows.length ? `<div class="plan-list">${rows.map((x) => `
        <div class="test-card" data-test="${esc(x.id)}">
          <div class="row1"><span class="tid">${esc(x.id)}</span><span class="prio">${esc(pct(x.priority))}</span></div>
          <div class="reason">${etext(x.reason)}</div>
          <div class="evidence">${(x.evidence || []).slice(0, 4).map((e) => `<span>${esc(e)}</span>`).join('')}</div>
          <div class="detail">Path: ${esc(x.path)}\nMode: ${esc(x.mode)}\nEvidence: ${esc((x.evidence || []).join(' | '))}</div>
        </div>`).join('')}</div>` : '<div class="empty">No selected tests match.</div>';
    } else if (state.planFilter === 'excluded') {
      const rows = (s.excluded || []).filter((x) => match(x.test_id) || match(x.reason));
      html = rows.length ? `<div class="plan-list">${rows.map((x) => `
        <div class="test-card"><div class="row1"><span class="tid">${esc(x.test_id)}</span></div>
        <div class="reason">${etext(x.reason)}</div></div>`).join('')}</div>`
        : '<div class="empty">Nothing was excluded (full fallback) or no match.</div>';
    } else {
      html = (s.gaps || []).length ? `<div class="plan-list">${s.gaps.map((g) => `
        <div class="test-card open"><div class="row1"><span class="tid">${esc(g.name)}</span><span class="prio">GAP</span></div>
        <div class="reason">${etext(g.reason)}</div>
        <div class="detail">${esc(g.node_id)}\n${esc(g.path)}</div></div>`).join('')}</div>`
        : '<div class="empty">No test gaps detected in this scenario.</div>';
    }
    $('planContent').innerHTML = html;
  }

  /* ---------- decision ledger ---------- */
  function renderDecisions() {
    const s = scenario();
    const filters = {
      all: () => true,
      escalated: (d) => d.escalated,
      static: (d) => d.actor === 'static',
      llm: (d) => d.actor === 'llm' || d.actor === 'template',
      rule: (d) => d.actor === 'rule',
    };
    const rows = s.decisions.filter(filters[state.decisionFilter]);
    const escCount = s.decisions.filter((d) => d.escalated).length;
    $('decisionSummary').textContent = `${s.decisions.length} decisions · ${escCount} escalated`;

    $('ledgerTable').innerHTML = `<thead><tr><th>#</th><th>Kind</th><th>Rule</th><th>Actor</th><th>Conf.</th><th>Esc.</th><th>Side effect</th></tr></thead>
      <tbody>${rows.map((d) => `
        <tr class="clickable" data-id="${d.id}">
          <td>${d.id}</td><td class="kind">${esc(d.kind)}</td><td class="rule">${esc(d.rule)}</td>
          <td class="actor">${esc(d.actor)}</td><td>${d.confidence == null ? '—' : esc(d.confidence)}</td>
          <td class="${d.escalated ? 'yes' : ''}">${d.escalated ? 'YES' : '—'}</td>
          <td class="actor">${esc(d.side_effect)}</td>
        </tr>
        <tr class="detail-row" data-detail="${d.id}" hidden><td colspan="7"><pre>${esc(JSON.stringify({ inputs: d.inputs, output: d.output, evidence: d.evidence }, null, 2))}</pre></td></tr>`
      ).join('')}</tbody>`;
  }

  /* ---------- issues ---------- */
  function renderIssues() {
    const s = scenario();
    $('issueCount').textContent = `${s.issues.length} draft(s)`;
    if (!s.issues.length) {
      $('issueList').innerHTML = '<div class="empty">No issues. No regression or unverified failure was detected in this scenario.</div>';
      return;
    }
    $('issueList').innerHTML = s.issues.map((issue) => {
      const result = s.results.find((r) => issue.title.includes(r.test_id)) || {};
      const labels = (issue.labels || []).map((l) =>
        `<span class="${esc(l)}">${esc(l)}</span>`).join('');
      const suspects = (result.suspects || []).join(', ') || '—';
      return `<article class="issue">
        <h3>${esc(issue.title)}</h3>
        <div class="labels">${labels}</div>
        <div class="kv"><span>Action</span><b>${esc(issue.action)}</b></div>
        <div class="kv"><span>Test</span><b>${esc(result.test_id || '—')}</b></div>
        <div class="kv"><span>Classification</span><b>${esc(result.classification || '—')}</b></div>
        <div class="kv"><span>Base → Head</span><b>${esc(result.base_status || '—')} → ${esc(result.head_status || '—')}</b></div>
        <div class="kv"><span>Reruns</span><b>${esc(result.reruns == null ? '—' : result.reruns)}</b></div>
        <div class="kv"><span>Suspects</span><b>${esc(suspects)}</b></div>
        <div class="kv"><span>Fingerprint</span><b>${esc(issue.fingerprint.slice(0, 16))}…</b></div>
        <details><summary>Raw generated body (Arabic)</summary><pre>${esc(issue.body)}</pre></details>
      </article>`;
    }).join('');
  }

  /* ---------- navigation + events ---------- */
  function setView(view) {
    state.view = view;
    document.querySelectorAll('.view').forEach((v) => v.classList.toggle('active', v.id === `view-${view}`));
    document.querySelectorAll('#tabs button').forEach((b) => b.classList.toggle('active', b.dataset.view === view));
    if (view === 'graph') renderGraph();
  }

  function selectScenario(i) {
    state.i = i;
    state.node = null;
    applyAccent();
    renderStrip();
    renderOverview();
    renderFlow();
    renderGraph();
    renderPlan();
    renderDecisions();
    renderIssues();
    renderScenarioGrid();
  }

  $('tabs').addEventListener('click', (e) => {
    const b = e.target.closest('button[data-view]');
    if (b) setView(b.dataset.view);
  });
  $('scenarioStrip').addEventListener('click', (e) => {
    const b = e.target.closest('button[data-i]');
    if (b) selectScenario(Number(b.dataset.i));
  });
  $('scenarioGrid').addEventListener('click', (e) => {
    const c = e.target.closest('.scard[data-i]');
    if (c) { selectScenario(Number(c.dataset.i)); setView('overview'); window.scrollTo({ top: 0, behavior: 'smooth' }); }
  });
  $('flowStages').addEventListener('click', (e) => {
    const s = e.target.closest('.stage[data-i]');
    if (s) { state.flow = Number(s.dataset.i); renderFlow(); }
  });
  $('graphHighlight').addEventListener('change', (e) => { state.highlight = e.target.checked; renderGraph(); });
  $('graphSvg').addEventListener('click', (e) => {
    const n = e.target.closest('.node[data-id]');
    if (n) { state.node = n.dataset.id; renderGraph(); }
  });
  $('planFilters').addEventListener('click', (e) => {
    const b = e.target.closest('button[data-filter]');
    if (b) { state.planFilter = b.dataset.filter;
      document.querySelectorAll('#planFilters button').forEach((x) => x.classList.toggle('active', x === b));
      renderPlan(); }
  });
  $('planSearch').addEventListener('input', (e) => { state.planSearch = e.target.value; renderPlan(); });
  $('planContent').addEventListener('click', (e) => {
    const c = e.target.closest('.test-card[data-test]');
    if (c) c.classList.toggle('open');
  });
  $('decisionFilters').addEventListener('click', (e) => {
    const b = e.target.closest('button[data-filter]');
    if (b) { state.decisionFilter = b.dataset.filter;
      document.querySelectorAll('#decisionFilters button').forEach((x) => x.classList.toggle('active', x === b));
      renderDecisions(); }
  });
  $('ledgerTable').addEventListener('click', (e) => {
    const row = e.target.closest('tr.clickable[data-id]');
    if (!row) return;
    const detail = document.querySelector(`tr.detail-row[data-detail="${row.dataset.id}"]`);
    if (detail) detail.hidden = !detail.hidden;
  });

  renderHero();
  selectScenario(0);
  setView('overview');
})();

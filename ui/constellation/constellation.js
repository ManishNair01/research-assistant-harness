// Constellation: 3D knowledge map of a run's verified notes.
// Usage: import { mountConstellation } from './constellation.js';
//        const view = mountConstellation(el, graphJson, { motion: true }); view.destroy();
// Every node/edge drawn comes from graphData (no decorative particles or fake nodes).
const V = { three: '0.187.0', fg3d: '1.80.3', fg2d: '1.52.1' };
const CDN = 'https://esm.sh';
const C = {
  concept: '#5EEAD4', paper: '#A78BFA', product: '#F0ABFC', contradicts: '#FBBF24',
  note: '#E6E9FF', supports: '#5EEAD4', mixed: '#F0ABFC',
};
const ROT_SPEED = 1.0;   // OrbitControls: 2.0 = 30 s/rev at 60 fps -> 1.0 ~ 60 s/rev
const IDLE_MS = 3000;
const INTRO_MS = 1500;
const EASE_MS = 1100;

const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const idOf = x => (x && typeof x === 'object') ? x.id : x;
const safeUrl = u => /^https?:\/\//i.test(u || '') ? u : '';
const hexA = (hex, a) => { const n = parseInt(hex.slice(1), 16); return `rgba(${n >> 16},${(n >> 8) & 255},${n & 255},${a})`; };
const easeOut = t => 1 - Math.pow(1 - Math.min(1, Math.max(0, t)), 3);

function hasWebGL() {
  try { const c = document.createElement('canvas'); return !!(window.WebGLRenderingContext && (c.getContext('webgl2') || c.getContext('webgl'))); }
  catch { return false; }
}

function nodeColor(n) {
  if (n.type === 'concept') return C.concept;
  if (n.type === 'note') return C.note;
  if (n.stance === 'contradicts') return C.contradicts;
  return n.kind === 'product' ? C.product : C.paper;
}

const ends = l => [idOf(l.source), idOf(l.target)];
function linkStyle(l, hl) {
  const [a, b] = ends(l);
  const on = hl ? (hl.has(a) && hl.has(b)) : null;
  const k = on === null ? 1 : on ? 3 : 0.15;
  switch (l.type) {
    case 'related': return { color: hexA(C.paper, Math.min(0.6, 0.18 * k)), width: 0.2 + 1.2 * Math.min(1, l.weight <= 1 ? l.weight : l.weight / 6), particles: true };
    case 'similar': return l.cross_source
      ? { color: hexA(C.product, Math.min(0.6, 0.2 * k)), width: 0.25, particles: true }
      : { color: hexA(C.concept, Math.min(0.5, 0.1 * k)), width: 0, particles: false };
    case 'in_concept': return { color: hexA('#E6E9FF', Math.min(0.25, 0.035 * k)), width: 0, particles: false };
    case 'from_source': return { color: hexA('#E6E9FF', Math.min(0.5, 0.12 * k)), width: 0, particles: false };
    default: return { color: hexA(C.concept, Math.min(0.5, 0.08 * k)), width: 0, particles: false };
  }
}

function prep(data) {
  const nodes = data.nodes.map(n => ({ ...n }));
  const ltype = (a, b) => a.startsWith('n:') && b.startsWith('s:') ? 'from_source'
    : a.startsWith('c:') && b.startsWith('c:') ? 'related' : 'mentions';  // legacy graphs had no type
  const links = data.links.map(l => {
    const source = idOf(l.source), target = idOf(l.target);
    return { ...l, source, target, type: l.type || ltype(source, target) };
  });
  // atlas graphs carry PCA x/y/z: position = meaning. Pin concepts + sources there; notes orbit their source.
  const atlas = nodes.length > 0 && nodes.every(n => Number.isFinite(n.x) && Number.isFinite(n.y) && Number.isFinite(n.z));
  for (const n of nodes) {
    if (atlas) n.home = { x: n.x, y: n.y, z: n.z };
    else { delete n.x; delete n.y; delete n.z; }
  }
  const byId = new Map(nodes.map(n => [n.id, n]));
  const adj = new Map(nodes.map(n => [n.id, new Set()]));
  for (const l of links) {
    if (!byId.has(l.source) || !byId.has(l.target)) continue;
    adj.get(l.source).add(l.target); adj.get(l.target).add(l.source);
  }
  return { nodes, links: links.filter(l => byId.has(l.source) && byId.has(l.target)), byId, adj, atlas };
}

export function mountConstellation(container, graphData, options = {}) {
  const reduced = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;
  const st = {
    motion: options.motion ?? !reduced, hidden: new Set(), hl: null, focus: null,
    lastInteract: 0, destroyed: false, raf: 0, t0: performance.now(), lastClick: 0,
  };
  const g = prep(graphData);
  const stats = graphData.stats || {};

  // ---------- DOM ----------
  const root = document.createElement('div');
  root.className = 'cst-root';
  root.innerHTML = `
    <div class="cst-canvas"></div>
    <div class="cst-vignette"></div>
    <section class="cst-panel cst-glass">
      <div class="cst-counter"><b>${esc(stats.notes ?? '–')}</b> verified findings · <b>${esc(stats.concepts ?? '–')}</b> concepts · <b>${esc(stats.sources ?? '–')}</b> sources${stats.cross_source_links != null ? ` · <b>${esc(stats.cross_source_links)}</b> cross-source links` : ''}</div>
      <h1 class="cst-q">${esc(graphData.question || '')}</h1>
      <p class="cst-cap">${graphData.status === 'too_few' ? esc(graphData.message || 'Too few verified notes to map.')
        : g.atlas ? 'Every point is a verified quote. Close together = similar meaning; every link shows its similarity.'
        : 'Every point is a verified quote. Similar ideas sit close together.'}</p>
      ${graphData.method ? `<p class="cst-method">${esc(graphData.method)}</p>` : ''}
      ${options.badge ? `<p class="cst-badge">${esc(options.badge)}</p>` : ''}
    </section>
    <div class="cst-search cst-glass">
      <input type="search" placeholder="Search a concept…" list="cst-dl" aria-label="Search concepts" />
      <datalist id="cst-dl">${g.nodes.filter(n => n.type === 'concept').map(n => `<option value="${esc(n.label)}">`).join('')}</datalist>
    </div>
    <nav class="cst-legend">
      ${[['concept', 'Concept'], ['paper', 'Paper'], ['product', 'Product'], ['contradicts', 'Contradicts']]
        .map(([k, t]) => `<button class="cst-chip" data-k="${k}" aria-pressed="true"><i style="background:${C[k]};box-shadow:0 0 10px ${C[k]}"></i>${t}</button>`).join('')}
      <button class="cst-chip cst-motion" aria-pressed="${st.motion}">Motion ${st.motion ? 'on' : 'off'}</button>
    </nav>
    <div class="cst-tip cst-glass" hidden></div>
    <aside class="cst-drawer cst-glass" aria-hidden="true"><button class="cst-x" aria-label="Close">×</button><div class="cst-body"></div></aside>`;
  container.appendChild(root);
  const $ = s => root.querySelector(s);
  const canvasEl = $('.cst-canvas'), tip = $('.cst-tip'), drawer = $('.cst-drawer');

  // ---------- filters ----------
  const sourceHidden = s => s && ((s.stance === 'contradicts' && st.hidden.has('contradicts')) || st.hidden.has(s.kind || 'paper'));
  const visible = n => {
    if (n.type === 'concept') return !st.hidden.has('concept');
    if (n.type === 'source') return !sourceHidden(n);
    return !sourceHidden(g.byId.get(n.source));
  };
  const isCC = l => l.type === 'related';
  const style = l => linkStyle(l, st.hl);
  const simLinks = id => g.links.filter(l => l.type === 'similar' && (idOf(l.source) === id || idOf(l.target) === id))
    .map(l => ({ l, other: g.byId.get(idOf(l.source) === id ? idOf(l.target) : idOf(l.source)) }))
    .sort((a, b) => b.l.weight - a.l.weight);
  const lit = id => !st.hl || st.hl.has(id);

  // ---------- drawer ----------
  const verdictBadge = v => v === 'supported' ? '<span class="cst-ok">✅ Supported by quote</span>'
    : v === 'partial' ? '<span class="cst-warn">⚠️ Partially supported</span>'
    : v === 'unsupported' ? '<span class="cst-warn">⚠️ Report sentence not supported</span>'
    : '<span class="cst-dim">Saved verbatim · not cited in report</span>';
  const stanceChip = s => s ? `<span class="cst-stance" style="--c:${C[s] || C.paper}">${esc(s)}</span>` : '<span class="cst-stance cst-dim">stance not labelled</span>';
  const notesOf = sid => g.nodes.filter(n => n.type === 'note' && n.source === sid);
  const link = (u, t = 'Open source ↗') => safeUrl(u) ? `<a href="${esc(safeUrl(u))}" target="_blank" rel="noopener">${t}</a>` : '';

  function openDrawer(n) {
    let h = '';
    if (n.type === 'concept') {
      const nb = [...g.adj.get(n.id)].map(id => g.byId.get(id));
      const members = nb.filter(x => x.type === 'note');
      const srcs = members.length ? [...new Set(members.map(x => x.source))].map(id => g.byId.get(id)).filter(Boolean)
        : nb.filter(x => x.type === 'source');
      const rel = g.links.filter(l => l.type === 'related' && (idOf(l.source) === n.id || idOf(l.target) === n.id))
        .map(l => ({ l, c: g.byId.get(idOf(l.source) === n.id ? idOf(l.target) : idOf(l.source)) })).sort((a, b) => b.l.weight - a.l.weight);
      h = `<p class="cst-kicker" style="color:${C.concept}">Concept</p><h2>${esc(n.label)}</h2>
        ${n.keywords?.length ? `<p class="cst-kws">${n.keywords.map(k => `<span>${esc(k)}</span>`).join('')}</p>` : ''}
        <p class="cst-meta">${members.length ? `<b>${members.length}</b> finding${members.length === 1 ? '' : 's'} from ` : 'Discussed by '}<b>${srcs.length}</b> source${srcs.length === 1 ? '' : 's'}</p>
        <ul class="cst-list">${srcs.map(s => `<li><button data-go="${esc(s.id)}"><i style="background:${nodeColor(s)}"></i>${esc(s.label)}</button></li>`).join('')}</ul>
        ${rel.length ? `<p class="cst-sub">Related concepts</p><ul class="cst-list">${rel.map(({ l, c }) => `<li><button data-go="${esc(c.id)}"><i style="background:${C.concept}"></i><span>${esc(c.label)}<small>${esc(l.reason || '')}</small></span></button></li>`).join('')}</ul>` : ''}`;
    } else if (n.type === 'source') {
      const ns = notesOf(n.id);
      h = `<p class="cst-kicker" style="color:${nodeColor(n)}">${esc(n.kind || 'source')}${n.year ? ' · ' + esc(n.year) : ''}</p>
        <h2>${esc(n.title || n.label)}</h2><p class="cst-meta">${stanceChip(n.stance)} ${link(n.url)}</p>
        ${ns.map(x => `<div class="cst-note"><p class="cst-claim">${esc(x.label)}</p><blockquote>“${esc(x.quote)}”</blockquote>${verdictBadge(x.verdict)}</div>`).join('')}`;
    } else {
      const s = g.byId.get(n.source) || {};
      h = `<p class="cst-kicker">Verified note</p><h2 class="cst-h-small">${esc(n.label)}</h2>
        <blockquote class="cst-big">“${esc(n.quote)}”</blockquote>
        <p class="cst-meta">${verdictBadge(n.verdict)} ${n.stance ? stanceChip(n.stance) : ''}</p>
        <p class="cst-meta">From <button class="cst-inline" data-go="${esc(s.id)}">${esc(s.label || 'source')}</button></p>
        <p>${link(s.url)}</p>`;
      const sims = simLinks(n.id);
      if (sims.length) h += `<p class="cst-sub">Similar findings</p><ul class="cst-list">${sims.map(({ l, other }) => {
        const os = g.byId.get(other.source) || {};
        return `<li><button data-go="${esc(other.id)}"><i style="background:${l.cross_source ? C.product : C.concept}"></i><span>${esc(other.label)}
          <small>${l.cross_source ? 'Different source: ' : 'Same source: '}${esc(os.title || os.label || '')}</small>
          <small class="cst-mono">${esc(l.reason || '')}</small></span></button></li>`;
      }).join('')}</ul>`;
    }
    $('.cst-body').innerHTML = h;
    drawer.classList.add('open'); drawer.setAttribute('aria-hidden', 'false');
  }
  function closeDrawer() { drawer.classList.remove('open'); drawer.setAttribute('aria-hidden', 'true'); }

  function highlightFor(n) {
    const s = new Set([n.id]);
    for (const id of g.adj.get(n.id)) {
      const m = g.byId.get(id); s.add(id);
      if (n.type === 'concept' && m.type === 'note') s.add(m.source);
      if (n.type === 'concept' && m.type === 'source' && !g.atlas) notesOf(id).forEach(x => s.add(x.id));
      if (n.type === 'source' && m.type === 'note' && m.cluster) s.add(m.cluster);
    }
    if (n.type === 'note' && n.source) s.add(n.source);
    return s;
  }

  // engine-specific hooks filled by the 3D or 2D renderer
  const eng = { flyTo() {}, reset() {}, refresh() {}, resize() {}, destroy() {}, setMotion() {} };

  function select(n, { drawer: withDrawer = true } = {}) {
    st.focus = n; st.hl = highlightFor(n); eng.refresh(); eng.flyTo(n);
    if (withDrawer) openDrawer(n);
  }
  function clearSel() { st.focus = null; st.hl = null; closeDrawer(); eng.refresh(); }

  root.addEventListener('click', e => {
    const b = e.target.closest('[data-go]'); if (b) { const n = g.byId.get(b.dataset.go); if (n) select(n); }
  });
  $('.cst-x').addEventListener('click', clearSel);
  const onKey = e => { if (e.key === 'Escape') { clearSel(); $('.cst-search input').blur(); } };
  window.addEventListener('keydown', onKey);

  $('.cst-legend').addEventListener('click', e => {
    const b = e.target.closest('.cst-chip'); if (!b) return;
    if (b.classList.contains('cst-motion')) {
      st.motion = !st.motion; b.setAttribute('aria-pressed', st.motion); b.textContent = `Motion ${st.motion ? 'on' : 'off'}`;
      eng.setMotion(st.motion); return;
    }
    const k = b.dataset.k; st.hidden.has(k) ? st.hidden.delete(k) : st.hidden.add(k);
    b.setAttribute('aria-pressed', !st.hidden.has(k)); eng.refresh();
  });

  const input = $('.cst-search input');
  function search(q) {
    q = q.trim().toLowerCase(); if (!q) { clearSel(); return; }
    const pool = g.nodes.filter(visible);
    const hit = pool.find(n => n.type === 'concept' && n.label.toLowerCase() === q)
      || pool.find(n => n.type === 'concept' && n.label.toLowerCase().includes(q))
      || pool.find(n => n.type === 'source' && n.label.toLowerCase().includes(q))
      || pool.find(n => n.type === 'note' && (n.label + ' ' + n.quote).toLowerCase().includes(q));
    if (hit) { select(hit, { drawer: hit.type !== 'concept' }); if (hit.type === 'concept') openDrawer(hit); input.classList.remove('cst-miss'); }
    else input.classList.add('cst-miss');
  }
  input.addEventListener('keydown', e => { if (e.key === 'Enter') search(input.value); });
  input.addEventListener('change', () => search(input.value));

  function showTip(n, ev) {
    if (!n) { tip.hidden = true; return; }
    const kind = n.type === 'source' ? (n.kind || 'source') : n.type;
    tip.innerHTML = `<span class="cst-tk" style="color:${nodeColor(n)}">${esc(kind)}</span>${esc(n.label.length > 140 ? n.label.slice(0, 137) + '…' : n.label)}`;
    tip.hidden = false;
    if (ev) placeTip(ev);
  }
  function showLinkTip(l, ev) {
    if (!l || !l.reason) { tip.hidden = true; return; }
    const lab = { similar: l.cross_source ? 'similar · cross-source' : 'similar', related: 'related concepts' }[l.type] || l.type;
    tip.innerHTML = `<span class="cst-tk" style="color:${l.cross_source ? C.product : C.paper}">${esc(lab)}</span>${esc(l.reason)}`;
    tip.hidden = false; if (ev) placeTip(ev);
  }
  function placeTip(ev) {
    const r = root.getBoundingClientRect();
    tip.style.transform = `translate(${Math.min(ev.clientX - r.left + 14, r.width - 300)}px, ${ev.clientY - r.top + 14}px)`;
  }
  const onMove = ev => { if (!tip.hidden) placeTip(ev); };
  root.addEventListener('pointermove', onMove);

  const api = {
    root, options, ctx: { g, st, eng, visible, isCC, lit, select, clearSel, showTip, showLinkTip, nodeColor, style },
    destroy() {
      st.destroyed = true; cancelAnimationFrame(st.raf); window.removeEventListener('keydown', onKey);
      ro.disconnect(); try { eng.destroy(); } catch { /* ignore */ } root.remove();
    },
  };
  const ro = new ResizeObserver(() => eng.resize(canvasEl.clientWidth, canvasEl.clientHeight));
  ro.observe(canvasEl);

  const start = (hasWebGL() && !options.force2D) ? init3D : init2D;
  start(api, canvasEl).catch(err => {
    console.error('[constellation] 3D init failed, falling back to 2D', err);
    if (start === init3D && !st.destroyed) { canvasEl.innerHTML = ''; init2D(api, canvasEl).catch(e => console.error(e)); }
  });
  return api;
}

// ---------------- 3D (three.js + 3d-force-graph + bloom) ----------------
async function init3D(api, el) {
  const { g, st, eng, visible, isCC, lit, select, clearSel, showTip, showLinkTip, style } = api.ctx;
  const [THREE, { default: ForceGraph3D }, { UnrealBloomPass }] = await Promise.all([
    import(`${CDN}/three@${V.three}`),
    import(`${CDN}/3d-force-graph@${V.fg3d}?deps=three@${V.three}`),
    import(`${CDN}/three@${V.three}/examples/jsm/postprocessing/UnrealBloomPass.js`),
  ]);
  try { await Promise.race([document.fonts.load('600 48px "Space Grotesk"'), new Promise(r => setTimeout(r, 1200))]); } catch { /* ignore */ }
  if (st.destroyed) return;

  const glowTex = (() => {
    const c = document.createElement('canvas'); c.width = c.height = 128; const x = c.getContext('2d');
    const gr = x.createRadialGradient(64, 64, 0, 64, 64, 64);
    gr.addColorStop(0, 'rgba(255,255,255,1)'); gr.addColorStop(0.18, 'rgba(255,255,255,.85)');
    gr.addColorStop(0.45, 'rgba(255,255,255,.22)'); gr.addColorStop(1, 'rgba(255,255,255,0)');
    x.fillStyle = gr; x.fillRect(0, 0, 128, 128);
    const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; return t;
  })();
  const sprite = (color, opacity, scale) => {
    const m = new THREE.SpriteMaterial({ map: glowTex, color, transparent: true, opacity, depthWrite: false, blending: THREE.AdditiveBlending });
    const s = new THREE.Sprite(m); s.scale.setScalar(scale); return s;
  };
  const textSprite = (text, color, h) => {
    const c = document.createElement('canvas'), x = c.getContext('2d'), fs = 64;
    x.font = `600 ${fs}px "Space Grotesk", Inter, sans-serif`;
    c.width = Math.ceil(x.measureText(text).width) + 24; c.height = fs + 24;
    x.font = `600 ${fs}px "Space Grotesk", Inter, sans-serif`;
    x.textBaseline = 'middle'; x.fillStyle = color; x.shadowColor = 'rgba(0,0,0,.9)'; x.shadowBlur = 12;
    x.fillText(text, 12, c.height / 2);
    const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; t.minFilter = THREE.LinearFilter;
    const m = new THREE.SpriteMaterial({ map: t, transparent: true, opacity: 0.9, depthWrite: false });
    const s = new THREE.Sprite(m); s.scale.set(h * c.width / c.height, h, 1); return s;
  };

  const parts = []; // {node, obj, base scale vector, mat, baseOpacity, pulse}
  const maxW = Math.max(1, ...g.nodes.filter(n => n.type === 'concept').map(n => n.weight || 1));
  function makeObj(n) {
    const grp = new THREE.Group(); const col = new THREE.Color(api.ctx.nodeColor(n));
    const add = (o, op, pulse = false) => {
      grp.add(o); parts.push({ node: n, obj: o, base: o.scale.clone(), mat: o.material, op, pulse, cur: 1 });
    };
    if (n.type === 'concept') {
      const r = 10 + 14 * Math.sqrt((n.weight || 1) / maxW);
      add(sprite(col, 0.32, r * 2.0), 0.32, true);
      add(sprite(new THREE.Color('#ffffff'), 0.9, r * 0.45), 0.9, true);
      const label = textSprite(n.label, '#CFF7EF', 4.2 + 2.2 * Math.sqrt((n.weight || 1) / maxW));
      label.position.set(0, -r * 0.75 - 3, 0); add(label, 0.8);
    } else if (n.type === 'source') {
      add(sprite(col, 0.38, 11), 0.38);
      add(sprite(new THREE.Color('#ffffff'), 0.7, 2.6), 0.7);
    } else {
      add(sprite(col, 0.35, 3.0), 0.35);
    }
    return grp;
  }


  const Graph = new ForceGraph3D(el, { controlType: 'orbit' })
    .backgroundColor("#070a15")
    .showNavInfo(false)
    .graphData({ nodes: g.nodes, links: g.links })
    .nodeThreeObject(makeObj)
    .nodeThreeObjectExtend(false)
    .nodeVisibility(visible)
    .linkVisibility(l => visible(g.byId.get(idOf(l.source))) && visible(g.byId.get(idOf(l.target))))
    .linkColor(l => style(l).color)
    .linkOpacity(1)
    .linkWidth(l => style(l).width)
    .linkDirectionalParticles(l => (st.motion && style(l).particles && (!st.hl || (st.hl.has(idOf(l.source)) && st.hl.has(idOf(l.target))))) ? (l.type === 'related' ? 2 : 1) : 0)
    .linkDirectionalParticleSpeed(0.0035)
    .linkDirectionalParticleWidth(1.4)
    .linkDirectionalParticleColor(l => l.type === 'related' ? C.paper : C.product)
    .onLinkHover(l => { showLinkTip(l, lastEv); if (l) interact(); })
    .enableNodeDrag(false)
    .warmupTicks(0)
    .cooldownTime(6000)
    .onEngineStop(() => { if (!st.fitted && !st.focus && performance.now() - st.lastInteract > IDLE_MS) { st.fitted = true; Graph.zoomToFit(EASE_MS, 40); } })
    .onNodeHover((n, prev) => { el.style.cursor = n ? 'pointer' : ''; showTip(n, lastEv); if (n) interact(); })
    .onNodeClick(n => { interact(); select(n); })
    .onBackgroundClick(() => {
      const now = performance.now();
      if (now - st.lastClick < 350) { clearSel(); eng.reset(); } else if (st.focus) clearSel();
      st.lastClick = now;
    });
  let lastEv = null;
  el.addEventListener('pointermove', e => { lastEv = e; });

  // forces: concepts are heavy anchors; notes sit on short links around their source
  if (g.atlas) {
    // positions come from the embedding (PCA). Only notes move: a short halo around their source.
    Graph.d3Force('charge').strength(n => n.type === 'note' ? -6 : 0);
    Graph.d3Force('center', null);
    Graph.d3Force('link')
      .distance(l => l.type === 'from_source' ? 9 : 30)
      .strength(l => l.type === 'from_source' ? 1 : 0);
    for (const n of g.nodes) if (n.type !== 'note') { n.fx = n.fy = n.fz = 0; }
  } else {
    Graph.d3Force('charge').strength(n => n.type === 'concept' ? -420 : n.type === 'source' ? -110 : -12);
    Graph.d3Force('link')
      .distance(l => l.type === 'from_source' ? 7 : isCC(l) ? 95 : 48)
      .strength(l => l.type === 'from_source' ? 1 : isCC(l) ? 0.04 * Math.min(6, l.weight) : 0.12);
  }

  const bloom = new UnrealBloomPass(new THREE.Vector2(el.clientWidth, el.clientHeight), api.options.bloomStrength ?? 0.75, 0.08, 0.6);
  if (api.options.bloom !== false) {
    // With the bloom composer the clear colour gets sRGB-encoded a second time, which washes the
    // background out to slate. Pre-linearise it so it lands on the intended deep navy (#070a15).
    Graph.backgroundColor('#010102');
    Graph.postProcessingComposer().addPass(bloom);
  }

  const controls = Graph.controls();
  controls.enableDamping = true; controls.dampingFactor = 0.08;
  controls.autoRotateSpeed = ROT_SPEED;
  Graph.cameraPosition({ x: 0, y: 40, z: 420 }, { x: 0, y: 0, z: 0 });

  function interact() { st.lastInteract = performance.now(); }
  el.addEventListener('pointerdown', interact);
  el.addEventListener('wheel', interact, { passive: true });

  const refresh = () => {
    Graph.nodeVisibility(Graph.nodeVisibility()).linkVisibility(Graph.linkVisibility())
      .linkColor(Graph.linkColor()).linkWidth(Graph.linkWidth()).linkDirectionalParticles(Graph.linkDirectionalParticles());
  };
  Object.assign(eng, {
    refresh,
    flyTo(n) {
      interact();
      const { x = 0, y = 0, z = 0 } = n; const d = g.atlas ? (n.type === 'concept' ? 230 : n.type === 'source' ? 170 : 140) : (n.type === 'concept' ? 150 : n.type === 'source' ? 90 : 55);
      const len = Math.hypot(x, y, z) || 1;
      Graph.cameraPosition({ x: x + (x / len) * d, y: y + (y / len) * d + 10, z: z + (z / len) * d + (len < 1 ? d : 0) }, { x, y, z }, EASE_MS);
    },
    reset() { interact(); Graph.zoomToFit(EASE_MS, 40); },
    resize(w, h) { if (w && h) { Graph.width(w).height(h); bloom.setSize(w, h); } },
    setMotion() { refresh(); },
    destroy() { Graph.pauseAnimation(); Graph._destructor?.(); },
  });
  eng.resize(el.clientWidth, el.clientHeight);

  // animation: intro "big bang", breathing concepts, smooth dimming, idle auto-rotate
  const loop = now => {
    if (st.destroyed) return;
    const intro = easeOut((now - st.t0) / INTRO_MS);
    if (g.atlas && !st.expanded) {  // "big bang": pinned nodes expand from the centre to their real coordinates
      for (const n of g.nodes) if (n.type !== 'note') { n.fx = n.home.x * intro; n.fy = n.home.y * intro; n.fz = n.home.z * intro; }
      if (intro >= 1) st.expanded = true;
      Graph.d3ReheatSimulation();
    }
    const breathe = st.motion ? 1 + 0.03 * (1 + Math.sin(now / 4000 * Math.PI * 2)) : 1;
    for (const p of parts) {
      const target = lit(p.node.id) ? 1 : 0.07;
      p.cur += (target - p.cur) * 0.12;
      p.mat.opacity = p.op * p.cur * intro;
      const k = intro * (p.pulse ? breathe : 1);
      p.obj.scale.set(p.base.x * k, p.base.y * k, 1);
    }
    controls.autoRotate = st.motion && intro >= 1 && !st.focus && (now - st.lastInteract > IDLE_MS) && tip.hidden;
    st.raf = requestAnimationFrame(loop);
  };
  const tip = api.root.querySelector('.cst-tip');
  st.raf = requestAnimationFrame(loop);
  api.graph = Graph;
}

// ---------------- 2D fallback (force-graph on canvas) ----------------
async function init2D(api, el) {
  const { g, st, eng, visible, isCC, lit, select, clearSel, showTip, showLinkTip, nodeColor, style } = api.ctx;
  if (g.atlas) for (const n of g.nodes) if (n.type !== 'note') { n.fx = n.home.x; n.fy = n.home.y; }
  const { default: ForceGraph } = await import(`${CDN}/force-graph@${V.fg2d}`);
  if (st.destroyed) return;
  const maxW = Math.max(1, ...g.nodes.filter(n => n.type === 'concept').map(n => n.weight || 1));
  const rad = n => n.type === 'concept' ? 6 + 8 * Math.sqrt((n.weight || 1) / maxW) : n.type === 'source' ? 4 : 1.4;
  let lastEv = null; el.addEventListener('pointermove', e => { lastEv = e; });
  const Graph = new ForceGraph(el)
    .backgroundColor('rgba(0,0,0,0)')
    .graphData({ nodes: g.nodes, links: g.links })
    .nodeRelSize(1)
    .nodeVal(n => rad(n) ** 2)
    .nodeVisibility(visible)
    .linkVisibility(l => visible(g.byId.get(idOf(l.source))) && visible(g.byId.get(idOf(l.target))))
    .nodeCanvasObject((n, ctx, scale) => {
      const a = lit(n.id) ? 1 : 0.1, r = rad(n), col = nodeColor(n);
      ctx.save(); ctx.globalAlpha = a * (n.type === 'note' ? 0.6 : 1);
      ctx.shadowColor = col; ctx.shadowBlur = n.type === 'note' ? 4 : 18;
      ctx.fillStyle = col; ctx.beginPath(); ctx.arc(n.x, n.y, r, 0, 2 * Math.PI); ctx.fill();
      if (n.type === 'concept') {
        ctx.shadowBlur = 0; ctx.fillStyle = '#E8FFFB'; ctx.font = `600 ${Math.max(4, 11 / scale)}px "Space Grotesk", sans-serif`;
        ctx.textAlign = 'center'; ctx.fillText(n.label, n.x, n.y + r + 10 / scale);
      }
      ctx.restore();
    })
    .linkColor(l => style(l).color)
    .linkWidth(l => Math.max(0.4, style(l).width * 2))
    .linkDirectionalParticles(l => st.motion && style(l).particles ? 1 : 0)
    .linkDirectionalParticleColor(l => l.type === 'related' ? C.paper : C.product)
    .onLinkHover(l => showLinkTip(l, lastEv))
    .onNodeHover(n => { el.style.cursor = n ? 'pointer' : ''; showTip(n, lastEv); })
    .onNodeClick(n => select(n))
    .onBackgroundClick(() => {
      const now = performance.now();
      if (now - st.lastClick < 350) { clearSel(); eng.reset(); } else if (st.focus) clearSel();
      st.lastClick = now;
    });
  Graph.d3Force('charge').strength(n => n.type === 'concept' ? -200 : n.type === 'source' ? -50 : -6);
  if (g.atlas) {
    Graph.d3Force('charge').strength(n => n.type === 'note' ? -5 : 0);
    Graph.d3Force('center', null);
    Graph.d3Force('link').distance(l => l.type === 'from_source' ? 8 : 30).strength(l => l.type === 'from_source' ? 1 : 0);
  } else {
    Graph.d3Force('link').distance(l => l.type === 'from_source' ? 6 : isCC(l) ? 80 : 40);
  }
  Object.assign(eng, {
    refresh() { Graph.nodeVisibility(Graph.nodeVisibility()).linkVisibility(Graph.linkVisibility()).linkColor(Graph.linkColor()).linkDirectionalParticles(Graph.linkDirectionalParticles()); },
    flyTo(n) { Graph.centerAt(n.x, n.y, EASE_MS); Graph.zoom(n.type === 'concept' ? 3 : 4, EASE_MS); },
    reset() { Graph.zoomToFit(EASE_MS, 60); },
    resize(w, h) { if (w && h) Graph.width(w).height(h); },
    setMotion() { eng.refresh(); },
    destroy() { Graph.pauseAnimation(); Graph._destructor?.(); },
  });
  eng.resize(el.clientWidth, el.clientHeight);
  setTimeout(() => !st.destroyed && Graph.zoomToFit(800, 60), 1500);
  api.graph = Graph;
}

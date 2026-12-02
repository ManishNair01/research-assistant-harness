"""Self-contained HTML widgets (no JS deps; fonts from Google Fonts) rendered with st.iframe, plus
two markdown snippets (headline, counters). Every widget takes plain data from state.json /
notes.jsonl; nothing is invented. Motion only plays when the data changed since this browser last
saw it (remembered per run key in localStorage)."""
import html, json, re
from ui.theme import BASE_CSS, SPRING

_e = html.escape
CITE = re.compile(r"\[(note-\d+)\]")

# Remember what this browser last saw for a widget, so only changes animate.
_SEEN_JS = r"""
const seen=(k,v)=>{let p=null;try{p=JSON.parse(localStorage.getItem('rh:'+k));localStorage.setItem('rh:'+k,JSON.stringify(v))}catch(e){}return p};
const reduce=matchMedia('(prefers-reduced-motion: reduce)').matches;
"""

# Spotlight for cards in the parent Streamlit page: sets --mx/--my on the hovered card. Installed once.
SPOT_JS = r"""
try{const P=window.parent,d=P.document;if(!P.__rhSpot){P.__rhSpot=1;
 d.addEventListener('pointermove',e=>{const t=e.target.closest&&e.target.closest('.spot,[data-testid="stExpander"]');
  if(!t)return;const r=t.getBoundingClientRect();t.style.setProperty('--mx',(e.clientX-r.left)+'px');
  t.style.setProperty('--my',(e.clientY-r.top)+'px')},{passive:true})}}catch(e){}
"""


def _page(body, css="", js=""):
    return (f"<!doctype html><meta charset=utf-8><style>{BASE_CSS}{css}</style>{body}"
            f"<script>{_SEEN_JS}{js}</script>")


# ---------------------------------------------------------------- headline + counters (markdown)
def headline(question, meta):
    """Question as a one-time word reveal (CSS only). `meta` is plain text shown under it."""
    words = _e(question).split()
    spans = " ".join(f'<span class="w" style="animation-delay:{min(i, 30) * 45}ms">{w}</span>'
                     for i, w in enumerate(words))
    return f'<h1 class="q-head" aria-label="{_e(question)}">{spans}</h1><div class="q-meta">{meta}</div>'


def counters(items):
    """items = [(label, value, tone)], tone in {'', 'warn', 'quiet'}; value int or str.
    Ints count up from 0 with CSS (replays only when the value changes)."""
    cells = []
    for label, value, tone in items:
        if isinstance(value, int):
            v = (f'<span class="v cnt {tone}" style="--to:{value};min-width:{len(str(value))}ch" '
                 f'aria-label="{value}"></span>')
        else:
            v = f'<span class="v {tone}">{_e(str(value))}</span>'
        cells.append(f'<div class="stat">{v}<span class="l">{_e(label)}</span></div>')
    return f'<div class="stats">{"".join(cells)}</div>'


def cite_chips(md, valid_ids=()):
    """Turn [note-3] into pill chips (red when the id has no saved note)."""
    ok = set(valid_ids)
    md = md.replace("<", "&lt;")  # model output is untrusted; only our own chip spans may be HTML

    def sub(m):
        i = m.group(1)
        cls = "cite-chip" if not ok or i in ok else "cite-chip bad"
        return f'<span class="{cls}" title="{i}">{i.split("-")[1]}</span>'
    return CITE.sub(sub, md)


# ---------------------------------------------------------------- stage timeline
STAGE_LABEL = {"scope": "Scope the question", "plan": "Plan the search", "gather": "Gather sources",
               "synthesize": "Write cited draft", "verify": "Verify every citation", "map": "Map the evidence",
               "panel": "Persona panel critique", "recommend": "Recommend next action"}


def timeline(order, done, live=None, detail=None, key=""):
    """Vertical stage trace. Done stages are lit; stages that completed since this browser last
    looked light up in order with a glow pulse. `live` = pulsing dot. Also installs SPOT_JS."""
    detail = detail or {}
    rows = []
    for i, s in enumerate(order):
        st = "done" if s in done else "live" if s == live else "todo"
        icon = {"done": "&#10003;", "live": '<i class="pulse"></i>', "todo": ""}[st]
        line = '<span class="line"><i></i></span>' if i < len(order) - 1 else ""
        d = f'<div class="det">{_e(detail[s])}</div>' if detail.get(s) else ""
        rows.append(f'<li class="{st}" data-s="{s}">{line}<span class="dot">{icon}</span>'
                    f'<div><b>{_e(STAGE_LABEL.get(s, s))}</b>{d}</div></li>')
    css = f"""ol{{list-style:none;margin:0;padding:0}}li{{position:relative;display:flex;gap:14px;padding-bottom:16px}}
    li:last-child{{padding-bottom:0}}b{{font-weight:500}}
    .dot{{z-index:1;flex:none;width:24px;height:24px;border-radius:50%;display:grid;place-items:center;
    font:600 .72rem 'JetBrains Mono',monospace;border:1px solid rgb(var(--c-border)/.25);color:rgb(var(--c-muted));
    background:rgb(var(--c-bg))}}
    .done .dot{{background:rgb(var(--c-accent-soft));color:rgb(var(--c-accent));border-color:rgb(var(--c-accent)/.6);
    box-shadow:0 0 10px rgb(var(--c-accent)/.35)}}
    .live .dot{{border-color:rgb(var(--c-accent)/.6)}}.todo{{opacity:.45}}
    .line{{position:absolute;left:11.5px;top:24px;bottom:0;width:1px;background:rgb(var(--c-border)/.15)}}
    .line i{{position:absolute;inset:0;background:rgb(var(--c-accent)/.6);transform-origin:top;transform:scaleY(0)}}
    .done .line i{{transform:scaleY(1)}}
    .lit .dot{{animation:glow 1.1s ease-out both}}.lit b{{animation:ink .9s ease-out both}}
    .lit .line i{{animation:draw .5s ease-in both;animation-delay:inherit}}
    @keyframes glow{{0%{{box-shadow:0 0 0 0 rgb(var(--c-accent)/.0);transform:scale(.85)}}
      35%{{box-shadow:0 0 0 7px rgb(var(--c-accent)/.25),0 0 26px 6px rgb(var(--c-accent)/.7);transform:scale(1.08)}}
      100%{{box-shadow:0 0 10px rgb(var(--c-accent)/.35);transform:scale(1)}}}}
    @keyframes ink{{from{{color:rgb(var(--c-muted))}}to{{color:rgb(var(--c-ink))}}}}
    @keyframes draw{{from{{transform:scaleY(0)}}to{{transform:scaleY(1)}}}}
    .pulse{{width:8px;height:8px;border-radius:50%;background:rgb(var(--c-accent));animation:pulse-dot 1.1s infinite}}
    .det{{font:400 .78rem/1.4 'JetBrains Mono',monospace;color:rgb(var(--c-muted));margin-top:2px}}"""
    js = f"""const done={json.dumps(sorted(done))},prev=seen('stages:'+{json.dumps(key)},done)||[];
    let k=0;if(!reduce)document.querySelectorAll('li.done').forEach(li=>{{if(prev.includes(li.dataset.s))return;
      const n=k++;li.style.animationDelay=(n*220)+'ms';li.querySelectorAll('.dot,b,.line i').forEach(e=>e.style.animationDelay=(n*220)+'ms');
      li.classList.add('lit')}});{SPOT_JS}"""
    return _page(f'<div class="card"><ol>{"".join(rows)}</ol></div>', css, js)


# ---------------------------------------------------------------- trust ring + verdict badges
def trust_meter(stats, key=""):
    """Ring = % fully verified; stacked bar + verdict badges = supported / partial / unsupported /
    unverified counts. Ring, bar and badges animate only when the counts changed since last view."""
    t = max(stats.get("total", 0), 1)
    parts = [("supported", "good", "&#9989;"), ("partial", "warn", "&#9888;&#65039;"),
             ("unsupported", "bad", "&#10060;"), ("unverified", "muted", "&#8230;")]
    counts = {k: stats.get(k, 0) for k, _, _ in parts}
    pct = round(100 * counts["supported"] / t)
    segs = "".join(f'<span class="seg" style="width:{100*counts[k]/t}%;background:rgb(var(--c-{c}))" '
                   f'title="{k}: {counts[k]}"></span>' for k, c, _ in parts if counts[k])
    badges = "".join(f'<span class="badge {c}" data-k="{k}"><span class="ic">{ic}</span>'
                     f'<span class="num">{counts[k]}</span> {k}</span>' for k, c, ic in parts if counts[k])
    css = f""".w{{display:flex;gap:22px;align-items:center;padding:16px 20px}}
    @property --p{{syntax:'<number>';inherits:false;initial-value:0}}
    .ring{{--p:{pct};width:92px;height:92px;border-radius:50%;flex:none;display:grid;place-items:center;
    background:conic-gradient(rgb(var(--c-good)) calc(var(--p)*1%),rgb(var(--c-surface2)) 0);
    transition:--p 1.2s cubic-bezier(.16,1,.3,1)}}
    .ring b{{width:76px;height:76px;border-radius:50%;background:rgb(var(--c-bg));display:grid;place-items:center;
    font:600 1.25rem 'JetBrains Mono',monospace;font-variant-numeric:tabular-nums}}
    .lbl{{font-size:.85rem;color:rgb(var(--c-muted))}}.tr{{font-weight:500}}
    .bar{{display:flex;height:6px;border-radius:99px;overflow:hidden;background:rgb(var(--c-surface2));margin:10px 0;
    transform-origin:left}}.bar.grow{{animation:grow .9s cubic-bezier(.16,1,.3,1) both}}
    @keyframes grow{{from{{transform:scaleX(0)}}to{{transform:scaleX(1)}}}}
    .bs{{display:flex;flex-wrap:wrap;gap:6px}}
    .badge{{display:inline-flex;align-items:center;gap:5px;padding:2px 9px 2px 6px;border-radius:99px;font-size:.78rem;
    border:1px solid rgb(var(--c-border)/.15);background:rgb(var(--c-surface2)/.6);color:rgb(var(--c-muted))}}
    .badge .num{{color:rgb(var(--c-ink));font-weight:600}}.ic{{font-size:.8rem}}
    .badge.good{{border-color:rgb(var(--c-good)/.4)}}.badge.warn{{border-color:rgb(var(--c-warn)/.5);color:rgb(var(--c-warn))}}
    .badge.bad{{border-color:rgb(var(--c-bad)/.5);color:rgb(var(--c-bad))}}
    .badge.pop{{animation:pop .5s {SPRING} both}}"""
    body = (f'<div class="card w"><div class="ring"><b id="pct">{pct}%</b></div><div style="flex:1">'
            f'<div class="lbl">Citation trust</div><div class="tr">{_e(stats.get("trust",""))}</div>'
            f'<div class="bar">{segs}</div><div class="bs">{badges}</div></div></div>')
    js = f"""const now={json.dumps(counts)},pct={pct},prev=seen('trust:'+{json.dumps(key)},now);
    if(!reduce&&JSON.stringify(prev)!==JSON.stringify(now)){{
      const ring=document.querySelector('.ring'),old=prev?Math.round(100*(prev.supported||0)/Math.max(1,Object.values(prev).reduce((a,b)=>a+b,0))):0;
      ring.style.transition='none';ring.style.setProperty('--p',old);ring.offsetWidth;ring.style.transition='';
      requestAnimationFrame(()=>ring.style.setProperty('--p',pct));
      const el=document.getElementById('pct'),t0=performance.now();
      (function f(t){{const x=Math.min(1,(t-t0)/1200),e=1-Math.pow(1-x,4);el.textContent=Math.round(old+(pct-old)*e)+'%';if(x<1)requestAnimationFrame(f)}})(t0);
      document.querySelector('.bar').classList.add('grow');
      let i=0;document.querySelectorAll('.badge').forEach(b=>{{const k=b.dataset.k;if(prev&&prev[k]===now[k])return;
        b.style.animationDelay=(300+i++*110)+'ms';b.classList.add('pop')}})}}"""
    return _page(body, css, js)


# ---------------------------------------------------------------- panel score heatmap
def score_heatmap(directions, critiques, totals, winner_id=None):
    """Rows = directions, columns = personas, cell = 1-5 score (colour = score)."""
    head = "".join(f"<th>{_e(c['persona'])}</th>" for c in critiques)
    rows = []
    for d in directions:
        cells = []
        for c in critiques:
            r = next((x for x in c["reviews"] if x["direction"] == d["id"]), None)
            s = r["score"] if r else None
            tip = _e(f"Objection: {r['objection']}\nStrength: {r['strength']}") if r else ""
            cells.append(f'<td><span class="s s{s}" title="{tip}">{"-" if s is None else s}</span></td>')
        win = "win" if d["id"] == winner_id else ""
        total = totals.get(d["id"], totals.get(str(d["id"]), ""))
        rows.append(f'<tr class="{win}"><th class="d">{d["id"]}. {_e(d["title"])}</th>{"".join(cells)}'
                    f'<td class="t">{total}</td></tr>')
    css = """table{width:100%;border-collapse:separate;border-spacing:0 6px;font-size:.85rem}
    th{font-weight:500;text-align:center;color:rgb(var(--c-muted));padding:2px 6px;font-size:.8rem}
    th.d{text-align:left;color:inherit;font-size:.88rem}
    td{text-align:center}tr.win th.d{color:rgb(var(--c-accent))}
    .t{font:600 .95rem 'JetBrains Mono',monospace}tr.win .t{color:rgb(var(--c-accent));text-shadow:0 0 12px rgb(var(--c-accent)/.6)}
    .s{display:inline-grid;place-items:center;width:34px;height:34px;border-radius:8px;
    font:600 .85rem 'JetBrains Mono',monospace;border:1px solid transparent;background:rgb(var(--c-surface2));cursor:help}
    .s1,.s2{background:rgb(var(--c-bad-soft));color:rgb(var(--c-bad));border-color:rgb(var(--c-bad)/.25)}
    .s3{background:rgb(var(--c-warn-soft));color:rgb(var(--c-warn));border-color:rgb(var(--c-warn)/.25)}
    .s4,.s5{background:rgb(var(--c-good-soft));color:rgb(var(--c-good));border-color:rgb(var(--c-good)/.3)}"""
    return _page(f'<div class="card"><table><tr><th></th>{head}<th>Total</th></tr>{"".join(rows)}</table>'
                 f'<div class="mono" style="margin-top:8px">Hover a score to read the objection and strength.</div></div>',
                 css)


# ---------------------------------------------------------------- evidence graph
CONF_COLOR = {"high": "good", "medium": "warn", "low": "bad"}

_GRAPH_JS = r"""
const D=__DATA__,NS='http://www.w3.org/2000/svg',svg=document.getElementById('g'),tip=document.getElementById('tip');
let W=svg.clientWidth||640,H=D.h;
const N=D.nodes.map(n=>({...n,x:W/2+(Math.random()-.5)*200,y:H/2+(Math.random()-.5)*200,vx:0,vy:0,r:n.kind=='src'?13:7}));
const by=Object.fromEntries(N.map(n=>[n.id,n])),L=D.links.map(l=>({s:by[l.s],t:by[l.t]}));
const css=v=>'rgb('+getComputedStyle(document.documentElement).getPropertyValue('--c-'+v)+')';
const el=(t,a)=>{const e=document.createElementNS(NS,t);for(const k in a)e.setAttribute(k,a[k]);svg.appendChild(e);return e};
const le=L.map(()=>el('line',{'stroke-width':1.3,opacity:.5}));
let alpha=1,raf=0;
const ne=N.map(n=>{const c=el('circle',{r:n.r,cursor:'grab'});
  c.addEventListener('pointerenter',()=>show(n));c.addEventListener('pointerleave',()=>tip.style.opacity=0);
  c.addEventListener('pointerdown',e=>{c.setPointerCapture(e.pointerId);n.drag=1;n.fx=n.x;n.fy=n.y;alpha=.6;run()});
  c.addEventListener('pointermove',e=>{if(!n.drag)return;const r=svg.getBoundingClientRect();
    n.fx=(e.clientX-r.left)/r.width*W;n.fy=(e.clientY-r.top)/r.height*H;if(reduce){n.x=n.fx;n.y=n.fy;draw()}});
  c.addEventListener('pointerup',()=>{n.drag=0;n.fx=n.fy=null});return c});
function show(n){const h=n.kind=='src'?'Source':n.id+' &middot; '+(n.conf||'?')+' confidence'+(n.cited?' &middot; cited in report':'');
  tip.innerHTML='<b>'+h+'</b><br>'+n.label.replace(/</g,'&lt;');tip.style.opacity=1}
function paint(){N.forEach((n,i)=>{const c=ne[i];c.setAttribute('fill',n.kind=='src'?css('accent'):css(D.colors[n.conf]||'muted'));
  c.setAttribute('stroke',n.cited?css('accent'):css('surface'));c.setAttribute('stroke-width',n.cited?3:1.5)});
  le.forEach(l=>l.setAttribute('stroke',css('muted')))}
function draw(){L.forEach((l,i)=>{le[i].setAttribute('x1',l.s.x);le[i].setAttribute('y1',l.s.y);le[i].setAttribute('x2',l.t.x);le[i].setAttribute('y2',l.t.y)});
  N.forEach((n,i)=>{ne[i].setAttribute('cx',n.x);ne[i].setAttribute('cy',n.y)})}
function step(){
  for(const a of N)for(const b of N){if(a===b)continue;const dx=a.x-b.x,dy=a.y-b.y,d2=dx*dx+dy*dy||1,d=Math.sqrt(d2),
    f=(a.kind=='src'||b.kind=='src'?2600:700)/d2*alpha;a.vx+=dx/d*f;a.vy+=dy/d*f}
  for(const l of L){const dx=l.t.x-l.s.x,dy=l.t.y-l.s.y,d=Math.hypot(dx,dy)||1,f=(d-60)*.04*alpha;
    l.t.vx-=dx/d*f;l.t.vy-=dy/d*f;l.s.vx+=dx/d*f;l.s.vy+=dy/d*f}
  for(const n of N){n.vx+=(W/2-n.x)*.004*alpha;n.vy+=(H/2-n.y)*.006*alpha;n.vx*=.8;n.vy*=.8;
    if(n.fx!=null){n.x=n.fx;n.y=n.fy;n.vx=n.vy=0}
    else{n.x=Math.max(16,Math.min(W-16,n.x+n.vx));n.y=Math.max(16,Math.min(H-16,n.y+n.vy))}}
  alpha*=.985}
function run(){if(raf)return;const f=()=>{step();draw();raf=(alpha>.02||N.some(n=>n.drag))?requestAnimationFrame(f):0};
  raf=requestAnimationFrame(f)}
paint();matchMedia('(prefers-color-scheme: dark)').addEventListener('change',paint);
if(reduce){for(let i=0;i<300;i++)step();draw()}else run();
"""


def evidence_graph(notes, cited_ids=(), height=380):
    """Notes grouped by source paper: source = large node, note = small node coloured by confidence.
    Notes cited in the final report get a ring. Force-directed, draggable, hover for the claim."""
    cited = set(cited_ids)
    srcs = {}
    for n in notes:
        srcs.setdefault(n["source_url"], n["source_title"])
    nodes = [{"id": u, "label": t, "kind": "src"} for u, t in srcs.items()]
    nodes += [{"id": n["id"], "label": n["claim"], "kind": "note", "conf": n.get("confidence", ""),
               "cited": n["id"] in cited} for n in notes]
    links = [{"s": n["source_url"], "t": n["id"]} for n in notes]
    data = json.dumps({"nodes": nodes, "links": links, "h": height, "colors": CONF_COLOR})
    css = f"""svg{{width:100%;height:{height}px;display:block;touch-action:none;user-select:none}}
    #tip{{position:absolute;left:12px;bottom:12px;right:12px;font-size:.82rem;pointer-events:none;
    opacity:0;transition:opacity .15s;background:rgb(var(--c-surface));border:1px solid rgb(var(--c-border));
    border-radius:10px;padding:8px 10px}}.lg{{position:absolute;top:10px;left:12px;font-size:.74rem;
    color:rgb(var(--c-muted));display:flex;gap:12px}}.lg i{{display:inline-block;width:9px;height:9px;
    border-radius:50%;margin-right:4px}}"""
    lg = "".join(f'<span><i style="background:rgb(var(--c-{c}))"></i>{k}</span>' for k, c in CONF_COLOR.items())
    body = (f'<div class="card" style="position:relative;padding:0;overflow:hidden"><div class="lg">'
            f'{lg}<span><i style="border:2px solid rgb(var(--c-accent))"></i>cited in report</span></div>'
            f'<svg id="g"></svg><div id="tip"></div></div>')
    return _page(body, css, _GRAPH_JS.replace("__DATA__", data.replace("</", "<\\/")))

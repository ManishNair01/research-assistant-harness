"""Self-contained HTML widgets (no CDN, no JS deps) for st.components.v1.html.
Pattern borrowed from MedEvolv Mentor: StepTrace (timeline), LocalGraph (force graph, drag/hover),
verdict meter. Every widget takes plain data from state.json / notes.jsonl; nothing is invented."""
import html, json, re
from ui.theme import BASE_CSS

_e = html.escape
CITE = re.compile(r"\[(note-\d+)\]")


def _page(body, css="", js=""):
    return (f"<!doctype html><meta charset=utf-8><style>{BASE_CSS}{css}</style>{body}"
            f"<script>{js}</script>")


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
               "synthesize": "Write cited draft", "verify": "Verify every citation",
               "panel": "Persona panel critique", "recommend": "Recommend next action"}


def timeline(order, done, live=None, detail=None):
    """Vertical step trace: done = check, `live` = pulsing dot, rest = hollow."""
    detail = detail or {}
    rows = []
    for i, s in enumerate(order):
        st = "done" if s in done else "live" if s == live else "todo"
        icon = {"done": "&#10003;", "live": '<i class="pulse"></i>', "todo": ""}[st]
        line = '<span class="line"></span>' if i < len(order) - 1 else ""
        d = f'<div class="det">{_e(detail[s])}</div>' if detail.get(s) else ""
        rows.append(f'<li class="{st}" style="animation-delay:{i*70}ms">{line}<span class="dot">{icon}</span>'
                    f'<div><b>{_e(STAGE_LABEL.get(s, s))}</b><div class="mono">{s}</div>{d}</div></li>')
    css = """ol{list-style:none;margin:0;padding:0}li{position:relative;display:flex;gap:12px;padding-bottom:14px;
    animation:fade-up .35s both}.dot{z-index:1;flex:none;width:24px;height:24px;border-radius:50%;display:grid;
    place-items:center;font-size:.8rem;border:1.5px solid rgb(var(--c-border));color:rgb(var(--c-muted))}
    .done .dot{background:rgb(var(--c-accent-soft));color:rgb(var(--c-accent));border-color:transparent}
    .live .dot{background:rgb(var(--c-accent-soft));border-color:transparent}.todo{opacity:.55}
    .line{position:absolute;left:11px;top:24px;bottom:0;width:2px;background:rgb(var(--c-border))}
    .done .line{background:rgb(var(--c-accent)/.45)}
    .pulse{width:8px;height:8px;border-radius:50%;background:rgb(var(--c-accent));animation:pulse-dot 1.1s infinite}
    .det{font-size:.82rem;color:rgb(var(--c-muted))}"""
    return _page(f'<div class="card"><ol>{"".join(rows)}</ol></div>', css)


# ---------------------------------------------------------------- trust ring + verdict meter
def trust_meter(stats):
    """Ring = % fully verified; stacked bar = supported / partial / removed / unverified counts."""
    t = max(stats.get("total", 0), 1)
    parts = [("supported", "good"), ("partial", "warn"), ("unsupported", "bad"), ("unverified", "muted")]
    pct = round(100 * stats.get("supported", 0) / t)
    segs = "".join(f'<span class="seg" style="--w:{100*stats.get(k,0)/t}%;background:rgb(var(--c-{c}))" '
                   f'title="{k}: {stats.get(k,0)}"></span>' for k, c in parts if stats.get(k, 0))
    legend = "".join(f'<span><i style="background:rgb(var(--c-{c}))"></i>{k} {stats.get(k,0)}</span>'
                     for k, c in parts)
    css = f""".w{{display:flex;gap:18px;align-items:center}}.ring{{--p:0;width:92px;height:92px;border-radius:50%;
    flex:none;display:grid;place-items:center;background:conic-gradient(rgb(var(--c-good)) calc(var(--p)*1%),
    rgb(var(--c-surface2)) 0);animation:ring 1.1s ease-out forwards}}
    @property --p{{syntax:'<number>';inherits:false;initial-value:0}}
    @keyframes ring{{to{{--p:{pct}}}}}
    .ring b{{width:70px;height:70px;border-radius:50%;background:rgb(var(--c-surface));display:grid;
    place-items:center;font-size:1.3rem}}.bar{{display:flex;height:12px;border-radius:99px;overflow:hidden;
    background:rgb(var(--c-surface2));margin:8px 0}}.seg{{width:0;animation:grow .9s ease-out forwards}}
    @keyframes grow{{to{{width:var(--w)}}}}.lg{{display:flex;flex-wrap:wrap;gap:4px 14px;font-size:.8rem;
    color:rgb(var(--c-muted))}}.lg i{{display:inline-block;width:9px;height:9px;border-radius:50%;margin-right:5px}}"""
    body = (f'<div class="card w"><div class="ring"><b>{pct}%</b></div><div style="flex:1">'
            f'<div class="mono">Citation trust</div><div>{_e(stats.get("trust",""))}</div>'
            f'<div class="bar">{segs}</div><div class="lg">{legend}</div></div></div>')
    return _page(body, css)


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
    th{font-weight:600;text-align:center;color:rgb(var(--c-muted));padding:2px 6px}th.d{text-align:left;color:inherit}
    td{text-align:center}tr.win th.d{color:rgb(var(--c-accent))}tr.win .t{color:rgb(var(--c-accent));font-weight:700}
    .s{display:inline-grid;place-items:center;width:34px;height:34px;border-radius:9px;font-weight:700;
    background:rgb(var(--c-surface2));animation:fade-up .4s both;cursor:help}
    .s1,.s2{background:rgb(var(--c-bad-soft));color:rgb(var(--c-bad))}
    .s3{background:rgb(var(--c-warn-soft));color:rgb(var(--c-warn))}
    .s4,.s5{background:rgb(var(--c-good-soft));color:rgb(var(--c-good))}.t{font-weight:600}"""
    return _page(f'<div class="card"><table><tr><th></th>{head}<th>Total</th></tr>{"".join(rows)}</table>'
                 f'<div class="mono" style="margin-top:6px">hover a score for the objection and strength</div></div>',
                 css)


# ---------------------------------------------------------------- evidence graph
CONF_COLOR = {"high": "good", "medium": "warn", "low": "bad"}

_GRAPH_JS = r"""
const D=__DATA__,NS='http://www.w3.org/2000/svg',svg=document.getElementById('g'),tip=document.getElementById('tip');
const reduce=matchMedia('(prefers-reduced-motion: reduce)').matches;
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

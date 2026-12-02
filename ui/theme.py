"""Deep-space observatory theme: near-black navy, cyan/teal lead, amber for warnings and
contradictions. Space Grotesk for text, JetBrains Mono for numbers/ids. Dark only.
Used by app.py and the iframe widgets in ui/widgets.py (not by pages/constellation.py)."""

FONTS_URL = ("https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@400;500;600"
             "&family=Space+Grotesk:wght@400;500;600;700&display=swap")

# RGB channels so CSS can do rgb(var(--c-x)/alpha).
PALETTE = dict(bg="5,10,20", surface="12,24,42", surface2="18,34,56", ink="217,230,240",
               muted="124,144,166", border="126,214,230", accent="70,217,230", accent_soft="14,46,60",
               good="34,184,166", good_soft="10,48,50", warn="244,176,76", warn_soft="52,38,16",
               bad="232,115,126", bad_soft="56,22,30")

SANS = "'Space Grotesk',system-ui,sans-serif"
MONO = "'JetBrains Mono',ui-monospace,Consolas,monospace"
SPRING = "cubic-bezier(.34,1.56,.64,1)"


def _vars(p):
    # Space-separated channels so rgb(var(--c-x)/.5) is valid modern syntax.
    return "".join(f"--c-{k.replace('_', '-')}:{v.replace(',', ' ')};" for k, v in p.items())


# Shared by the Streamlit page and every iframe widget.
BASE_CSS = f"""
@import url('{FONTS_URL}');
:root{{{_vars(PALETTE)}color-scheme:dark}}
*{{box-sizing:border-box}}
body{{margin:0;background:transparent;color:rgb(var(--c-ink));font:15px/1.55 {SANS}}}
.mono{{font:500 .72rem/1.4 {MONO};letter-spacing:.02em;color:rgb(var(--c-muted))}}
.num{{font-family:{MONO};font-variant-numeric:tabular-nums}}
.card{{background:rgb(var(--c-surface)/.55);backdrop-filter:blur(14px);-webkit-backdrop-filter:blur(14px);
  border:1px solid rgb(var(--c-border)/.13);border-radius:16px;padding:20px 22px}}
@keyframes pulse-dot{{0%,100%{{transform:scale(.7);opacity:.6}}50%{{transform:scale(1.15);opacity:1}}}}
@keyframes pop{{0%{{transform:scale(.4);opacity:0}}100%{{transform:scale(1);opacity:1}}}}
@media (prefers-reduced-motion:reduce){{*,*::before,*::after{{animation-duration:.001ms!important;
  animation-iteration-count:1!important;transition-duration:.001ms!important}}}}
"""

# Extra CSS injected into the Streamlit page itself (st.markdown). Overrides Streamlit chrome so the
# page is dark whatever the viewer's OS theme.
PAGE_CSS = BASE_CSS + f"""
.stApp{{background:radial-gradient(1200px 600px at 70% -10%,rgb(var(--c-accent)/.07),transparent 60%),
  rgb(var(--c-bg));color:rgb(var(--c-ink))}}
.stApp,.stApp button,.stApp input,.stApp textarea{{font-family:{SANS}}}
header[data-testid="stHeader"]{{background:transparent}}
.block-container{{max-width:62rem;padding-top:2.5rem;padding-bottom:5rem;position:relative;z-index:1}}
h1,h2,h3,h4{{font-family:{SANS}!important;color:rgb(var(--c-ink))!important;letter-spacing:-.015em}}
[data-testid="stCaptionContainer"],.stCaption{{color:rgb(var(--c-muted))!important}}
[data-testid="stMarkdownContainer"] a{{color:rgb(var(--c-accent))}}
code{{font-family:{MONO}!important;background:rgb(var(--c-surface2))!important;color:rgb(var(--c-accent))!important}}
hr{{border-color:rgb(var(--c-border)/.13)!important}}

/* Ambient aurora: two blurred fields drifting slowly, transform-only, off for reduced motion. */
.stApp::before{{content:'';position:fixed;inset:-20%;z-index:0;pointer-events:none;opacity:.32;
  background:radial-gradient(40% 30% at 25% 20%,rgb(var(--c-accent)/.28),transparent 70%),
             radial-gradient(35% 28% at 75% 65%,rgb(var(--c-good)/.22),transparent 70%);
  filter:blur(60px);will-change:transform;animation:aurora 38s ease-in-out infinite alternate}}
@keyframes aurora{{from{{transform:translate3d(-4%,-2%,0) rotate(0deg)}}to{{transform:translate3d(4%,3%,0) rotate(8deg)}}}}
@media (prefers-reduced-motion:reduce){{.stApp::before{{animation:none;display:none}}}}

/* Sidebar + select */
[data-testid="stSidebar"]{{background:rgb(var(--c-surface)/.7);border-right:1px solid rgb(var(--c-border)/.13)}}
[data-testid="stSidebar"] *{{color:rgb(var(--c-ink))}}
[data-baseweb="select"]>div{{background:rgb(var(--c-surface2)/.8)!important;border:1px solid rgb(var(--c-border)/.18)!important;
  border-radius:10px!important;color:rgb(var(--c-ink))!important;font-family:{MONO}}}
[data-baseweb="popover"] ul,[data-baseweb="menu"]{{background:rgb(var(--c-surface))!important}}
[data-baseweb="popover"] li{{color:rgb(var(--c-ink))!important;font-family:{MONO}}}

/* Tabs */
[role="tablist"]{{gap:.25rem;border-bottom:1px solid rgb(var(--c-border)/.13)}}
[data-testid="stTab"]{{color:rgb(var(--c-muted))!important;padding:.6rem .9rem!important}}
[data-testid="stTab"]:hover,[data-testid="stTab"][aria-selected="true"]{{color:rgb(var(--c-ink))!important}}
[data-testid="stTab"] p{{font-size:.95rem;font-weight:500;color:inherit!important}}
.react-aria-SelectionIndicator{{background:rgb(var(--c-accent))!important;border-color:rgb(var(--c-accent))!important;
  box-shadow:0 0 12px rgb(var(--c-accent)/.7)}}
[role="tabpanel"]{{padding-top:1.5rem}}

/* Alerts, buttons, expanders */
[data-testid="stAlertContainer"]{{background:rgb(var(--c-surface)/.55)!important;border:1px solid rgb(var(--c-border)/.13);
  color:rgb(var(--c-ink))!important;border-radius:12px}}
[data-testid="stAlertContentWarning"]{{color:rgb(var(--c-warn))}}
.stDownloadButton button,.stButton button{{background:rgb(var(--c-accent-soft));color:rgb(var(--c-accent));
  border:1px solid rgb(var(--c-accent)/.35);border-radius:10px;font-weight:500}}
.stDownloadButton button:hover,.stButton button:hover{{border-color:rgb(var(--c-accent));color:rgb(var(--c-ink))}}
:focus-visible{{outline:2px solid rgb(var(--c-accent))!important;outline-offset:2px}}
[data-testid="stExpander"] details{{background:rgb(var(--c-surface)/.55);border:1px solid rgb(var(--c-border)/.13)!important;
  border-radius:14px;backdrop-filter:blur(14px)}}
[data-testid="stExpander"] summary{{color:rgb(var(--c-ink))}}
[data-testid="stExpander"] summary:hover{{color:rgb(var(--c-accent))}}
[data-testid="stIFrame"],iframe{{color-scheme:dark}}

/* Spotlight cards: hover lift + a 1px border lit where the pointer is (--mx/--my set by widgets.SPOT_JS). */
.spot,[data-testid="stExpander"]{{position:relative;transition:transform .25s ease}}
.spot::before,[data-testid="stExpander"]::before{{content:'';position:absolute;inset:0;border-radius:inherit;
  padding:1px;pointer-events:none;opacity:0;transition:opacity .25s;
  background:radial-gradient(220px circle at var(--mx,50%) var(--my,0%),rgb(var(--c-accent)/.75),transparent 65%);
  -webkit-mask:linear-gradient(#000 0 0) content-box,linear-gradient(#000 0 0);-webkit-mask-composite:xor;
  mask:linear-gradient(#000 0 0) content-box exclude,linear-gradient(#000 0 0)}}
[data-testid="stExpander"]::before{{border-radius:14px}}
.spot:hover,[data-testid="stExpander"]:hover{{transform:translateY(-2px)}}
.spot:hover::before,[data-testid="stExpander"]:hover::before{{opacity:1}}

/* Headline: one-time word reveal (replays only when the run, so the question, changes). */
.q-head{{font:600 clamp(1.6rem,3.2vw,2.25rem)/1.18 {SANS};letter-spacing:-.025em;margin:.25rem 0 .6rem;
  max-width:48ch;color:rgb(var(--c-ink))}}
.q-head .w{{display:inline-block;opacity:0;filter:blur(6px);transform:translateY(.35em);
  animation:word .7s cubic-bezier(.2,.7,.2,1) forwards}}
@keyframes word{{to{{opacity:1;filter:none;transform:none}}}}
.q-meta{{font:400 .85rem {SANS};color:rgb(var(--c-muted))}}
.q-meta .num{{color:rgb(var(--c-ink))}}

/* Counters: CSS-only CountUp via an animated integer custom property. */
@property --n{{syntax:'<integer>';inherits:false;initial-value:0}}
.stats{{display:flex;flex-wrap:wrap;gap:0;margin:1.4rem 0 .5rem;border:1px solid rgb(var(--c-border)/.13);
  border-radius:16px;background:rgb(var(--c-surface)/.45);backdrop-filter:blur(14px)}}
.stat{{flex:1 1 9rem;padding:14px 20px;border-left:1px solid rgb(var(--c-border)/.1)}}
.stat:first-child{{border-left:0}}
.stat .v{{display:block;font:600 1.7rem/1.1 {MONO};font-variant-numeric:tabular-nums;color:rgb(var(--c-accent))}}
.stat .v.cnt::before{{counter-reset:n var(--n);content:counter(n);animation:count 1.4s cubic-bezier(.16,1,.3,1) forwards}}
@keyframes count{{to{{--n:var(--to)}}}}
.stat .v.warn{{color:rgb(var(--c-warn))}}
.stat .v.quiet{{color:rgb(var(--c-muted))}}
.stat .l{{font-size:.8rem;color:rgb(var(--c-muted))}}

/* Citation chips + note cards */
.cite-chip{{display:inline-flex;align-items:center;justify-content:center;min-width:1.4rem;height:1.35rem;
  padding:0 .35rem;margin:0 .1rem;transform:translateY(-.08em);font:600 .7rem {MONO};
  color:rgb(var(--c-accent));background:rgb(var(--c-accent-soft));border:1px solid rgb(var(--c-accent)/.3);
  border-radius:6px;transition:background .15s,color .15s}}
.cite-chip:hover{{background:rgb(var(--c-accent));color:rgb(var(--c-bg))}}
.cite-chip.bad{{color:rgb(var(--c-bad));background:rgb(var(--c-bad-soft));border-color:rgb(var(--c-bad)/.3)}}
.note-card{{background:rgb(var(--c-surface)/.55);border:1px solid rgb(var(--c-border)/.13);border-radius:14px;
  padding:16px 20px;margin:0 0 12px;backdrop-filter:blur(14px)}}
.note-card b{{font-weight:500}}
.note-card q{{display:block;margin:.5rem 0;color:rgb(var(--c-muted));font-size:.92rem;quotes:'\\201C' '\\201D'}}
.note-card .src{{font-size:.82rem}}
.note-card .tag{{font:500 .72rem {MONO};color:rgb(var(--c-muted));margin-left:.4rem}}
.note-card.contradicts{{border-color:rgb(var(--c-warn)/.35)}}
.note-card.contradicts .tag{{color:rgb(var(--c-warn))}}

/* Decision: animated gradient border (StarBorder-style), slow conic sweep. */
@property --a{{syntax:'<angle>';inherits:false;initial-value:0deg}}
.star{{position:relative;border-radius:20px;padding:1px;margin:.5rem 0 1.5rem;
  background:conic-gradient(from var(--a),rgb(var(--c-border)/.12) 0 62%,rgb(var(--c-accent)/.9) 75%,
    rgb(var(--c-good)/.7) 82%,rgb(var(--c-border)/.12) 92%);animation:sweep 9s linear infinite}}
@keyframes sweep{{to{{--a:360deg}}}}
.star>.in{{border-radius:19px;background:rgb(var(--c-bg)/.92);padding:26px 28px}}
.star h3{{margin:.2rem 0 .4rem;font-size:1.45rem}}
.star .score{{font:500 .8rem {MONO};color:rgb(var(--c-accent))}}
.star h4{{font-size:.95rem;margin:1.2rem 0 .3rem;color:rgb(var(--c-muted))!important;font-weight:500}}
.star ul{{margin:0;padding-left:1.1rem}}
.star li{{margin:.25rem 0}}
.star .caveat li::marker{{color:rgb(var(--c-warn))}}
.star [data-testid="stHeaderActionElements"],.star h3 a,.star h4 a{{display:none!important}}
"""

"""Palette + CSS adapted from MedEvolv Mentor (apps/web globals.css): teal accent, pill citation
chips, pulsing live dot, fade-up steps, skeleton shimmer. Light and dark channels."""

LIGHT = dict(bg="244,247,247", surface="255,255,255", surface2="238,243,244", ink="21,35,42",
             muted="90,107,114", border="215,224,226", accent="15,107,116", accent_soft="226,240,241",
             good="29,122,70", good_soft="227,243,234", warn="154,98,0", warn_soft="251,240,219",
             bad="176,50,58", bad_soft="248,227,228")
DARK = dict(bg="13,24,29", surface="20,35,42", surface2="26,45,53", ink="230,238,240",
            muted="159,178,184", border="43,61,67", accent="79,179,189", accent_soft="23,52,58",
            good="111,211,155", good_soft="23,51,36", warn="232,178,90", warn_soft="58,45,18",
            bad="240,138,144", bad_soft="61,26,29")


def _vars(p):
    return "".join(f"--c-{k.replace('_', '-')}:{v};" for k, v in p.items())


# Shared by the Streamlit page and every iframe widget (iframes follow prefers-color-scheme).
BASE_CSS = f"""
:root{{{_vars(LIGHT)}}}
@media (prefers-color-scheme:dark){{:root{{{_vars(DARK)}}}}}
*{{box-sizing:border-box}}
body{{margin:0;background:transparent;color:rgb(var(--c-ink));
  font:15px/1.5 -apple-system,BlinkMacSystemFont,'Segoe UI',Inter,sans-serif}}
.mono{{font:600 .68rem ui-monospace,Consolas,monospace;letter-spacing:.08em;text-transform:uppercase;
  color:rgb(var(--c-muted))}}
.card{{background:rgb(var(--c-surface));border:1px solid rgb(var(--c-border));border-radius:14px;
  box-shadow:0 1px 2px rgb(var(--c-ink)/.05);padding:14px 16px}}
@keyframes pulse-dot{{0%,100%{{transform:scale(.7);opacity:.6}}50%{{transform:scale(1.15);opacity:1}}}}
@keyframes fade-up{{from{{opacity:0;transform:translateY(6px)}}to{{opacity:1;transform:none}}}}
@keyframes shimmer{{to{{transform:translateX(100%)}}}}
@media (prefers-reduced-motion:reduce){{*,*::before,*::after{{animation-duration:.001ms!important;
  animation-iteration-count:1!important;transition-duration:.001ms!important}}}}
"""

# Extra CSS injected into the Streamlit page itself (st.markdown).
PAGE_CSS = BASE_CSS + """
.stApp{background:rgb(var(--c-bg))}
.block-container{max-width:60rem;padding-top:2rem}
h1,h2,h3{letter-spacing:-.01em}
.cite-chip{display:inline-flex;align-items:center;justify-content:center;min-width:1.35rem;height:1.35rem;
  padding:0 .35rem;margin:0 .1rem;transform:translateY(-.08em);font:600 .72rem ui-monospace,Consolas,monospace;
  color:rgb(var(--c-accent));background:rgb(var(--c-accent-soft));border:1px solid rgb(var(--c-accent)/.3);
  border-radius:999px;transition:background .15s,color .15s}
.cite-chip:hover{background:rgb(var(--c-accent));color:#fff}
.cite-chip.bad{color:rgb(var(--c-bad));background:rgb(var(--c-bad-soft));border-color:rgb(var(--c-bad)/.3)}
.note-card{border-left:3px solid rgb(var(--c-accent)/.5);padding:.2rem .85rem;margin:.4rem 0;
  animation:fade-up .3s both}
.note-card q{color:rgb(var(--c-muted))}
.skeleton{position:relative;overflow:hidden;background:rgb(var(--c-surface2));border-radius:8px;height:1rem}
.skeleton::after{content:'';position:absolute;inset:0;transform:translateX(-100%);
  background:linear-gradient(90deg,transparent,rgb(var(--c-ink)/.06),transparent);animation:shimmer 1.4s infinite}
"""

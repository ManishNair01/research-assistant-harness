"""Console output that cannot crash a run."""
import sys


def safe_output(*streams):
    """Print in UTF-8. On Windows, redirected or piped output uses the local code page, and a
    character it lacks (a model's "\u2265" in a search query) raises UnicodeEncodeError."""
    for s in streams or (sys.stdout, sys.stderr):
        if hasattr(s, "reconfigure"):
            s.reconfigure(encoding="utf-8", errors="replace")

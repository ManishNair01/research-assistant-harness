"""Usage: python main.py "<question>" [papers|products] [resume_run_dir]"""
import sys, yaml
from harness.console import safe_output
from harness.state import Run
from harness.stages.pipeline import STAGES
from harness.report import build_report
from harness.recommend import format_recommendation

if __name__ == "__main__":
    safe_output()
    question = sys.argv[1]
    mode_name = sys.argv[2] if len(sys.argv) > 2 else "papers"
    resume = sys.argv[3] if len(sys.argv) > 3 else None
    with open(f"modes/{mode_name}.yaml", encoding="utf-8") as f:
        mode = yaml.safe_load(f)
    run = Run.resume(resume) if resume else Run(question, mode_name)
    for stage in STAGES:
        if run.data.get("abstain"):
            break  # too little evidence: hard stop, no synthesis
        if run.has(stage.__name__):
            continue  # resume support
        print(f"== {stage.__name__}")
        stage(run, mode)
    out = build_report(run)  # abstain report, or final + recommendation + run notes + sources
    (run.dir / "report.md").write_text(out, encoding="utf-8")
    print(f"Done -> {run.dir}/report.md")

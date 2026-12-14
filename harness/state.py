"""Run state on disk: notes + a checkpoint after every stage."""
import json, time
from pathlib import Path


class Run:
    def __init__(self, question, mode, run_dir=None):
        self.question, self.mode = question, mode
        self.dir = Path(run_dir or f"runs/{int(time.time())}")
        self.dir.mkdir(parents=True, exist_ok=True)
        self.data = {"question": question, "mode": mode, "done": []}
        self.notes_path = self.dir / "notes.jsonl"

    # --- checkpoints ---
    def checkpoint(self, stage, **artifacts):
        self.data["done"].append(stage)
        self.data.update(artifacts)
        self.save()
        print(f"[checkpoint] {stage}")

    def save(self):
        """Persist run.data without marking a stage done (e.g. feed swipes)."""
        (self.dir / "state.json").write_text(json.dumps(self.data, indent=2), encoding="utf-8")

    def has(self, stage):
        return stage in self.data["done"]

    @classmethod
    def resume(cls, run_dir):
        d = json.loads((Path(run_dir) / "state.json").read_text(encoding="utf-8"))
        r = cls(d["question"], d["mode"], run_dir)
        r.data = d
        return r

    # --- notes ---
    def add_note(self, claim, quote, source_url, source_title, confidence):
        notes = self.notes()
        for n in notes:  # a resumed gather reruns and meets the same quotes again
            if n["quote"] == quote and n["source_url"] == source_url:
                return n
        note = {"id": f"note-{len(notes)+1}", "claim": claim, "quote": quote,
                "source_url": source_url, "source_title": source_title,
                "confidence": confidence}
        with self.notes_path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(note) + "\n")
        return note

    def notes(self):
        if not self.notes_path.exists():
            return []
        return [json.loads(l) for l in self.notes_path.read_text(encoding="utf-8").splitlines() if l]

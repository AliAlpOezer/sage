"""Parse a hand-filled worksheet into the eval set of that version.

The worksheet (built by label_helper) has one `**A[id]:** ...` line per candidate.
You write the ground-truth answer after the colon in your own words; a blank line
means "drop this question" (that is your curation down to 30-50). This script reads
those answers, joins them back to the candidate metadata, and writes the versioned
eval set. It never invents an answer — blank stays dropped (labeling is not delegated).

A later version adds to the one before: v2 is every v1 triple plus the newly labeled ones.

Run:  uv run python -m sage.evals.build_ragset v2
Out:  evals/ragset_v2.jsonl   (v1 + the candidates with a non-blank A[id]: line)
"""

import argparse
import json
import re
from pathlib import Path

# `**A[e001]:** the answer text` — capture id and the rest of that one line.
ANSWER_RE = re.compile(r"^\*\*A\[(?P<id>[^\]]+)\]:\*\*\s*(?P<ans>.*)$")


def parse_answers(worksheet: Path) -> dict[str, str]:
    answers: dict[str, str] = {}
    for line in worksheet.read_text(encoding="utf-8").splitlines():
        m = ANSWER_RE.match(line.strip())
        if not m:
            continue
        ans = m.group("ans").strip()
        # strip a stray placeholder if the line was never touched
        if ans and ans not in {"_", "...", "TODO", "TBD"}:
            answers[m.group("id")] = ans
    return answers


def earlier_triples(version: str) -> list[str]:
    """The lines of the version before this one; none for v1."""
    number = int(version.removeprefix("v"))
    if number == 1:
        return []
    text = Path(f"evals/ragset_v{number - 1}.jsonl").read_text(encoding="utf-8")
    return [line for line in text.splitlines() if line.strip()]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("version", help="which worksheet to read, e.g. v2")
    version = parser.parse_args().version
    worksheet = Path(f"evals/ragset_{version}.worksheet.md")
    out = Path(f"evals/ragset_{version}.jsonl")
    if not worksheet.exists():
        raise FileNotFoundError(
            f"{worksheet} not found - run: uv run python -m sage.evals.label_helper {version}"
        )
    earlier = earlier_triples(version)
    candidates = {
        json.loads(line)["id"]: json.loads(line)
        for line in Path(f"evals/candidates_{version}.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    }
    answers = parse_answers(worksheet)

    unknown = sorted(set(answers) - set(candidates))
    if unknown:
        raise ValueError(f"worksheet has answers for unknown ids: {unknown}")

    kept = [cid for cid in candidates if cid in answers]  # preserve candidate order
    with out.open("w", encoding="utf-8") as f:
        f.writelines(f"{line}\n" for line in earlier)
        for cid in kept:
            c = candidates[cid]
            rec = {
                "id": cid,
                "question": c["question"],
                "ground_truth": answers[cid],
                "source_urls": c.get("source_urls", []),
                "category": c.get("category", "easy"),
                "notes": c.get("notes", ""),
            }
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")

    by_cat: dict[str, int] = {}
    for cid in kept:
        cat = candidates[cid].get("category", "easy")
        by_cat[cat] = by_cat.get(cat, 0) + 1
    dropped = len(candidates) - len(kept)
    print(f"wrote {out}: {len(earlier)} earlier + {len(kept)} new triples ({dropped} dropped)")
    print("by category: " + ", ".join(f"{k}={v}" for k, v in sorted(by_cat.items())))


if __name__ == "__main__":
    main()

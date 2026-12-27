"""Build a hand-labeling worksheet: each candidate + excerpts of its suggested pages.

The excerpts come from the frozen eval snapshot, so you label the same text the arms
search. It deliberately does NOT write ground_truth - labeling is never delegated - and it
refuses to replace a worksheet that already exists, since that may hold your answers.

Run:  uv run python -m sage.evals.label_helper v2
Out:  evals/ragset_v2.worksheet.md
"""

import argparse
import json
from collections import defaultdict
from pathlib import Path

from sage.adapters.lexical import tokenize
from sage.evals.dataset import EVAL_SNAPSHOT
from sage.graph.markdown import parse_sections
from sage.snapshot import load_snapshot

EXCERPT_CHARS = 900  # keep the worksheet readable
EXCERPTS_PER_PAGE = 2


def excerpts(markdown: str, question: str) -> list[str]:
    """The page's sections that share the most words with the question, in page order."""
    asked = set(tokenize(question))
    sections = parse_sections(markdown)
    shared = [len(asked & set(tokenize(section.text))) for section in sections]
    best = sorted(range(len(sections)), key=lambda i: -shared[i])[:EXCERPTS_PER_PAGE]
    return [sections[i].text.strip()[:EXCERPT_CHARS] for i in sorted(best)]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("version", help="which candidates to label, e.g. v2")
    version = parser.parse_args().version
    candidates = Path(f"evals/candidates_{version}.jsonl")
    worksheet = Path(f"evals/ragset_{version}.worksheet.md")
    if worksheet.exists():
        raise SystemExit(f"{worksheet} exists and may hold your answers: move it away first")

    corpus = {page.url: page.markdown for page in load_snapshot(EVAL_SNAPSHOT)}
    cands = [
        json.loads(line)
        for line in candidates.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]

    out: list[str] = []
    out.append(f"# Hand-labeling worksheet - ragset {version}")
    out.append("")
    out.append("For each question you want to keep: read the excerpt(s), then **write the")
    out.append("answer in your own words** on its `A[id]:` line. Leave the line blank to")
    out.append("DROP that question (blank = not kept — this blank/filled choice IS your")
    out.append("curation). Excerpts are the sections of each suggested page closest to the")
    out.append("question; they are reading aids, not answers. If the answer is on other pages, fix")
    out.append(f"`source_urls` in `{candidates}`. For `unanswerable` questions the correct")
    out.append("ground_truth is a refusal, e.g. `Not covered in the corpus.`")
    out.append("")
    out.append(f"When done: `uv run python -m sage.evals.build_ragset {version}`")
    out.append("")
    by_cat: dict[str, int] = defaultdict(int)
    for c in cands:
        by_cat[c["category"]] += 1
    out.append("Counts: " + ", ".join(f"{k}={v}" for k, v in sorted(by_cat.items())))
    out.append("")

    for c in cands:
        out.append(f"## {c['id']} · {c['category']}")
        out.append(f"**Q:** {c['question']}")
        if c.get("notes"):
            out.append(f"_notes: {c['notes']}_")
        if not c.get("source_urls"):
            unanswerable = c["category"] == "unanswerable"
            out.append("> (expected: decline)" if unanswerable else "> (no page suggested)")
        for url in c.get("source_urls", []):
            text = corpus.get(url, "")
            short = url.replace("https://docs.langchain.com/oss/python/", "")
            if not text:
                out.append(f"- **{short}** — not in the snapshot (fix source_urls?)")
                continue
            out.append(f"- **{short}** ({url.removesuffix('.md')}):")
            for excerpt in excerpts(text, c["question"]):
                out.append("  > " + excerpt.replace("\n\n", "\n").replace("\n", "\n  > "))
                out.append("")
        # The fill-in line: everything after the colon (this line only) is parsed
        # by build_ragset. Leave blank to drop the question.
        out.append(f"**A[{c['id']}]:** ")
        out.append("")

    worksheet.write_text("\n".join(out), encoding="utf-8")
    missing = sum(
        1
        for c in cands
        for u in c.get("source_urls", [])
        if not corpus.get(u)
    )
    print(f"wrote {worksheet} - {len(cands)} candidates, {missing} source_urls not in the snapshot")


if __name__ == "__main__":
    main()

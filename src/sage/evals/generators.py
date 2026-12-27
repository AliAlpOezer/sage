"""Which chat model should write the answers? Same passages, same prompt, different model.

Retrieval is held still: every model gets the passages the served strategy already picked for
the labeled questions (`runs/focused-open/retrieval.jsonl`), so a difference between two rows
is the model's. A judge model that is not a candidate reads each answer and reports which of
the facts in those passages it states, whether it declined, and what it claims without support.
The 14 unanswerable questions of `ragset_v1.jsonl` check the reverse: declining is right there.

    uv run python -m sage.evals.generators run <model> [<model> ...]
    uv run python -m sage.evals.generators report      # -> evals/runs/generators.md

Answers and verdicts are appended to `evals/runs/generators.jsonl`; a rerun fills the gaps.
"""

import argparse
import json
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, replace
from pathlib import Path

from sage.adapters.model_json import first_object
from sage.adapters.qdrant_store import chunk_of, connect
from sage.config import Settings
from sage.evals.facts import load_labels
from sage.factory import make_chat_model, make_generator, make_strategy
from sage.models import ScoredChunk

RUNS = Path("evals/runs")
OUT = RUNS / "generators.jsonl"
UNANSWERABLE = RUNS / "generators_unanswerable.json"  # passages retrieved once, then reused
JUDGE = "mistralai/mistral-5-flash"

_JUDGE = """\
You check an answer written from documentation passages.

You get the question, the passages, a numbered list of facts the passages state, and the answer.
Report:
- "stated": the numbers of the facts the answer states, in any wording or as code. A fact that is only partly stated does not count.
- "declined": true if the answer says the documentation does not cover the question, instead of answering it.
- "unsupported": the claims in the answer that the passages do not support, quoted briefly. Empty if there are none.

Reply with JSON only: {"stated": [1, 2], "declined": false, "unsupported": []}"""


@dataclass(frozen=True)
class Case:
    id: str
    question: str
    context: tuple[ScoredChunk, ...]
    facts: tuple[str, ...]  # only those the passages state; empty = unanswerable


def answerable(settings: Settings) -> list[Case]:
    rows = map(json.loads, (RUNS / "focused-open/retrieval.jsonl").read_text("utf-8").splitlines())
    picked = {row["id"]: row["chunks"] for row in rows}
    labels = [x for x in load_labels("evals/facts_new.jsonl") if x.id in picked]
    points = connect(settings).retrieve(
        settings.collection, ids=sorted({c for x in labels for c in picked[x.id]}), with_payload=True
    )
    chunks = {str(p.id): chunk_of(p.id, p.payload) for p in points}
    cases = []
    for label in labels:
        ids = picked[label.id]
        covered = sorted({fact for c in ids for fact in label.support.get(c, ())})
        cases.append(
            Case(
                label.id,
                label.question,
                tuple(ScoredChunk(chunk=chunks[c], score=0.0) for c in ids),
                tuple(label.facts[i] for i in covered),
            )
        )
    return cases


def unanswerable(settings: Settings) -> list[Case]:
    rows = map(json.loads, Path("evals/ragset_v1.jsonl").read_text("utf-8").splitlines())
    questions = {r["id"]: r["question"] for r in rows if r["category"] == "unanswerable"}
    saved = json.loads(UNANSWERABLE.read_text("utf-8")) if UNANSWERABLE.exists() else {}
    if missing := questions.keys() - saved.keys():
        strategy = make_strategy(settings)
        for qid in sorted(missing):
            hits = strategy.retrieve(questions[qid], settings.top_k)
            saved[qid] = [hit.chunk.id for hit in hits]
            UNANSWERABLE.write_text(json.dumps(saved, indent=1), encoding="utf-8")
    ids = sorted({c for chunk_ids in saved.values() for c in chunk_ids})
    points = connect(settings).retrieve(settings.collection, ids=ids, with_payload=True)
    chunks = {str(p.id): chunk_of(p.id, p.payload) for p in points}
    return [
        Case(qid, q, tuple(ScoredChunk(chunk=chunks[c], score=0.0) for c in saved[qid]), ())
        for qid, q in sorted(questions.items())
    ]


def parse_verdict(reply: str, facts: int) -> dict:
    verdict = first_object(reply)
    stated, unsupported = verdict.get("stated"), verdict.get("unsupported")
    if not isinstance(stated, list) or not isinstance(unsupported, list):
        raise ValueError("the verdict lacks its lists")  # noqa: TRY004 - a bad reply, not a bad call
    return {
        "stated": len({n for n in stated if type(n) is int and 1 <= n <= facts}),
        "declined": verdict.get("declined") is True,
        "unsupported": [str(claim) for claim in unsupported],
    }


def _rows() -> list[dict]:
    return [json.loads(line) for line in OUT.read_text("utf-8").splitlines()] if OUT.exists() else []


def run(models: list[str], settings: Settings) -> None:
    cases = answerable(settings) + unanswerable(settings)
    done = {(r["model"], r["id"]) for r in _rows() if not r.get("error")}
    judge = make_chat_model(replace(settings, generation_model=JUDGE, generation_temperature=0.0))

    def one(model: str, case: Case) -> dict:
        row = {"model": model, "id": case.id, "facts": len(case.facts)}
        started = time.perf_counter()
        try:
            generator = make_generator(replace(settings, generation_model=model))
            row["answer"] = generator.generate(case.question, case.context)
        except Exception as e:  # noqa: BLE001 - a failed call is a result: the model was not there
            return row | {"error": f"{type(e).__name__}: {str(e)[:200]}"}
        row["seconds"] = round(time.perf_counter() - started, 1)
        passages = "\n\n".join(f"[{n}] {hit.chunk.situated}" for n, hit in enumerate(case.context, 1))
        facts = "\n".join(f"{n}. {fact}" for n, fact in enumerate(case.facts, 1)) or "(none)"
        reply = judge.complete(
            _JUDGE,
            f"Question: {case.question}\n\nPassages:\n{passages}\n\nFacts:\n{facts}\n\nAnswer:\n{row['answer']}",
        )
        return row | parse_verdict(reply, len(case.facts))

    def all_of(model: str) -> None:
        # Free models allow about 20 requests a minute, so those go one at a time.
        with ThreadPoolExecutor(2 if model.endswith(":free") else 6) as pool:
            todo = [case for case in cases if (model, case.id) not in done]
            for future in [pool.submit(one, model, case) for case in todo]:
                try:
                    row = future.result()
                except Exception as e:  # noqa: BLE001 - the judge failed; the rerun asks again
                    print(f"{model}: no verdict, {type(e).__name__}: {str(e)[:120]}", flush=True)
                    continue
                with OUT.open("a", encoding="utf-8") as f:
                    f.write(json.dumps(row, ensure_ascii=False) + "\n")
        print(f"{model}: done", flush=True)

    with ThreadPoolExecutor(len(models)) as pool:
        list(pool.map(all_of, models))


def report() -> str:
    latest: dict[str, dict[str, dict]] = defaultdict(dict)
    failures: dict[str, int] = defaultdict(int)
    for row in _rows():
        if row.get("error"):
            failures[row["model"]] += 1
        else:
            latest[row["model"]][row["id"]] = row
    columns = (
        "model",
        "answered",
        "facts stated",
        "wrongly declined",
        "declined when unanswerable",
        "answers with an unsupported claim",
        "median seconds",
        "failed calls",
    )
    scored = []
    for model in latest.keys() | failures.keys():
        rows = list(latest[model].values())
        asked = [r for r in rows if r["facts"]]
        none = [r for r in rows if not r["facts"]]
        share = sum(r["stated"] / r["facts"] for r in asked) / len(asked) if asked else 0.0
        times = sorted(r["seconds"] for r in rows)
        cells = (
            model,
            len(rows),
            f"{share:.3f}",
            f"{sum(r['declined'] for r in asked)} of {len(asked)}",
            f"{sum(r['declined'] for r in none)} of {len(none)}",
            f"{sum(bool(r['unsupported']) for r in asked)} of {len(asked)}",
            times[len(times) // 2] if times else "-",
            failures[model],
        )
        scored.append((share, cells))
    table = [columns, ["---"] * len(columns), *(cells for _, cells in sorted(scored, reverse=True))]
    return "".join(f"| {' | '.join(map(str, cells))} |\n" for cells in table)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("run").add_argument("models", nargs="+")
    sub.add_parser("report")
    args = parser.parse_args()
    if args.command == "run":
        run(args.models, Settings.from_env())
    table = report()
    (RUNS / "generators.md").write_text(
        f"# Which model writes the answers\n\nSame passages and prompt for every row; judge: {JUDGE}.\n\n{table}",
        encoding="utf-8",
    )
    print(table)


if __name__ == "__main__":
    main()

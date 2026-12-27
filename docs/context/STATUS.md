# Status - sage

Last updated: 2026-12-27

## Current focus

Turning sage into a showcase (decided 2026-11-09): hybrid retrieval (BM25 sparse + HNSW
dense in Qdrant) plus GraphRAG on Neo4j, fused with the hand-written RRF. **Since 2026-12-27
Alp wants it hosted on Cloudflare**, Atlas in front and sage behind it (`hosting.md`). Every
retrieval change has to be scored to count.

Alp, 2026-11-10: tired of the project stalling on the baseline score since August. Evals
run in the background and must not block feature work. Same day he decided the corpus
grows to four doc sites (LangChain, Langfuse, Qdrant, Neo4j).

Alp, 2026-11-15: keep hybrid and rerank (the app now serves both, see `decisions.md`);
W6 merged to master. Next is the knowledge-graph design. Framing: a portfolio of
retrieval strategies that need not interact or be fused; each is shown on its own with
when it pays off. Every design fork is recorded with the chosen path and why, as a
learning trail.

## State (verified 2026-11-09)

- Golden set `evals/ragset_v1.jsonl` is done: 36 hand-labeled triples (17 easy,
  14 unanswerable, 4 multi-hop, 1 hard). Empty `source_urls` on u001-u014 is correct.
- The July-August W6 work (reranker port, BM25 + RRF hybrid, contextual retrieval,
  OmniRoute generator) and the 2026-11-09 OpenRouter key rotation are committed on
  branch `w6-hybrid-rerank-contextual` (2026-11-09; not pushed, not merged; it also
  carries the 4 unmerged commits of `add-context-pack`). 34 tests pass, ruff clean.
  Still to do: a separate repo-wide `ruff format` commit (23 of 36 files do not match
  the global ruff config; the repo has no `[tool.ruff]`).
- Multi-source corpus (2026-11-10, uncommitted on this branch): `src/sage/sources.py`
  registry + per-source loader + batched ingest (512 chunks per round). Collection
  `tech-docs` holds 19,401 vectors from all 1,106 pages (192 LangChain incl. 37 LangGraph,
  326 Langfuse, 360 Qdrant, 228 Neo4j). The harness pins evals to the frozen
  `langchain-docs` collection (`EVAL_CORPUS`). 49 tests pass, ruff clean. Verified with a
  real `sage.ask` question per new site. No golden questions exist for the three new
  sites. The collection sits at embedded Qdrant's ~20k-point comfort limit: more sources
  (candidates offered to Alp: neo4j-graphrag-python, Neo4j GDS, RAGAS, OpenRouter; no
  pick yet) need the Qdrant server/cloud move first.
- OpenRouter is the working route (2026-11-09): `$10` credit bought on the account of
  `OPENROUTER_API_KEY_2` (total_credits 10, so 1,000 free-model requests/day). `.env` has
  `SAGE_GENERATOR=openrouter`, `SAGE_JUDGE_PROVIDER=openrouter`, the nemotron judge model,
  `SAGE_COLLECTION=tech-docs` and all four `SAGE_SOURCES` (set 2026-11-10; on 2026-11-09
  the file had silently gone back to omniroute, see `gotchas.md`). Paid query embeddings
  402 on the other keys and rotate to key 2 (own `embeddings` key pointer); chat calls use
  `:free` models and walk keys 1..8, so credit is only spent on embeddings (cents).
  Verified with a real `sage.ask` question end to end.
- Superseded by the 2026-11-15 evals below. Hybrid vs baseline, same judge (`nvidia/nemotron-3.5-super-vl:free`, 2026-11-10, n=36,
  `evals/runs/compare.md`): baseline faithfulness 0.849, answer_relevancy 0.610,
  context_precision 0.501, context_recall 0.611; hybrid 0.887 / 0.537 / 0.501 / 0.630.
  Retrieval is a tie (precision equal, recall +0.019 is noise at n=36), so BM25 + RRF
  shows no measurable gain on this set. The two generation metrics are not attributable
  to retrieval: the cached answers came from different generators (hybrid 2026-08-04,
  baseline 2026-08-12) and `answers.jsonl` does not record which. One baseline sample has
  no faithfulness/relevancy score. The judge needs `SAGE_JUDGE_MAX_TOKENS=16000`: at
  4000 it truncated 20 calls in one pass (not yet in `.env`).

- Why the means look poor (2026-11-10, per-category from `details.csv`): the 14 unanswerable
  questions score answer_relevancy ~0.26, precision ~0.15, recall ~0.41 by construction
  (RAGAS rates a correct refusal as irrelevant; there is no context to find). Answerable
  only (n=22): baseline 0.864 / 0.841 / 0.720 / 0.727, hybrid 0.971 / 0.722 / 0.727 / 0.780.
  Real defects: baseline e030 answer is `<unk>` garbage from the free generator; baseline
  e001, e024, e027 have zero context recall. Open: score unanswerables with an
  abstention check instead of RAGAS, record the generator model in `answers.jsonl`,
  regenerate both arms with one generator.
- Qdrant Cloud move (Alp 2026-11-10: yes if free; OpenRouter docs not wanted): free tier
  is 1 GB RAM / 4 GB disk, no card, suspended after 1 week unused, deleted after 4 weeks
  inactive (Qdrant docs, checked 2026-11-10). Code is ready: `SAGE_QDRANT_URL` +
  `QDRANT_API_KEY` switch `QdrantStore` to a remote cluster; evals stay on the local
  store. Waiting on Alp to create the cluster. Then add neo4j-graphrag-python, Neo4j GDS
  and RAGAS docs as sources (their markdown access is unprobed).

- Authorized by Alp 2026-11-10 ("do all those suggestions", and do his side via Chrome
  where possible): (1) score unanswerables by abstention check, RAGAS on answerable only;
  (2) record generator model in `answers.jsonl`, regenerate baseline + hybrid with one
  generator; (3) score `rerank-cohere`; (4) inspect zero-recall e001/e024/e027 by hand;
  (5) create the free Qdrant Cloud cluster, put `SAGE_QDRANT_URL`/`QDRANT_API_KEY` in
  `.env`, re-ingest there; (6) add neo4j-graphrag-python, Neo4j GDS, RAGAS docs. Labeling
  more questions stays Alp's. Nothing committed yet; commits were not requested.

- State 2026-11-10 ~16:30 local, all uncommitted on this branch:
  - Harness: unanswerables scored by abstention (`evals/abstention.py`), RAGAS means on
    answerable only, judge-free `source page retrieved` line, `generator` recorded in
    `answers.jsonl`, scores bound to the answer by hash, `SAGE_JUDGE_MAX_TOKENS=16000`.
  - baseline, hybrid, rerank-cohere each have 36 answers from
    `nvidia/nemotron-3.5-super-vl:free`. Scoring was started in the background (log:
    session scratchpad `evals4.log`); if it died, resume per variant with
    `uv run python -m sage.evals.harness run <variant> --phase score`, then `compare`.
    Free-model quota (resets 00:00 UTC) may run out mid-way; the phase resumes.
  - Labeled source page in top 5 (answerable n=22): baseline 17, hybrid 16,
    rerank-cohere 17. Missed by all three: e002, e005, h002 (check labels/chunking).
  - Corpus in the cluster (page counts checked 2026-11-10): 24,218 vectors, 1,361 pages:
    LangChain 192, Langfuse 326, Qdrant 360, RAGAS 133 (11 of 144 have no `/index.md`),
    Neo4j Cypher 162, getting-started 42, Python driver 14, GenAI plugin 10, GraphRAG
    package 7 (all complete), Graph Data Science 115 of 189. Only GDS is incomplete:
    Neo4j's request budget (see `gotchas.md`) lets about 75 pages through per run now.
    The loader caches pages in `data/pages` and stops at a sustained refusal, so repeat
    `SAGE_SOURCES=neo4j uv run python -m sage.ingest` a few times, spaced apart, until it
    reports 417 of 417. `.env` `SAGE_SOURCES` lists all six sources. 55 tests pass.
  - Qdrant Cloud is live (2026-11-10): Alp created a free AWS cluster; `.env` has
    `SAGE_QDRANT_URL` + `QDRANT_API_KEY` (he first saved them as `QDRANT_API_ENDPOINT` /
    `QDRANT_SECRET`; renamed). The local `tech-docs` collection was copied point for
    point (24,216 vectors, no re-embedding) and retrieval against the cluster verified.
    The app and `sage.ingest` now use the cluster; evals still use local `langchain-docs`.
    `qdrant-client` upgraded 1.18 -> 1.20 to match the server (`uv.lock`). Free clusters
    suspend after 1 week unused and are deleted after 4 weeks inactive.
  - Evals complete 2026-11-15 (`evals/runs/compare.md`), one generator and judge
    (nemotron free), answerable n=22, faithfulness / answer_relevancy /
    context_precision / context_recall / source page in top 5:
    baseline 0.967 / 0.781 / 0.656 / 0.720 / 0.773;
    hybrid 0.951 / 0.734 / 0.797 / 0.735 / 0.727;
    rerank-cohere 0.961 / 0.723 / 0.896 / 0.759 / 0.773. All three declined 14/14
    unanswerable. Reranking gives the clearest gain (precision +0.240); hybrid +0.141
    precision but finds the labeled page less often. n=22, so treat deltas under ~0.05
    as noise. Answer relevancy drops on both arms; not yet inspected.
  - Committed 2026-11-15: `7d55d15` (six sources + Qdrant Cloud), `459ce8c` (abstention
    scoring, generator pinning), plus the eval runs and this file. Not pushed.
  - `docs/wiki/` still describes the single-site loader; needs a `/document` pass.

## State 2026-11-16 (branch `graph-design`, all uncommitted; commits were not requested)

- Alp's calls today: he hand-writes none of the graph pieces ("build it all"); G9 freeze
  and rebuild; he created the AuraDB Free instance himself (`NEO4J_*` in `.env`).
- Frozen snapshot `langchain-2026-11-16` (192 pages, id `3533e57389f9`). The eval
  collection of that name was ingested from it into the local store (4,797 vectors) and
  the harness is pinned to it (`EVAL_SNAPSHOT`). Structural graph built from it in
  AuraDB: 9,986 nodes, 19,143 relationships. Details and decisions G16-G19: `graph.md`.
- 98 tests pass, ruff clean. New deps: `neo4j`, `certifi`.
- **Every vector-arm score is now stale**: `evals/runs/*` and `compare.md` are from the
  July crawl. Not re-scored yet. Run in a plain terminal, not from Claude Code (long
  background jobs get killed here, `gotchas.md`); arms run one after another because
  embedded Qdrant allows one process:
  `foreach ($v in 'baseline','rerank-cohere','hybrid','hybrid-rerank') { uv run python -m sage.evals.harness run $v }; uv run python -m sage.evals.harness compare`
  Each `run` discards the July answers, regenerates 36 and scores them; it resumes if
  the free quota (resets 00:00 UTC) runs out. Stop condition: `compare.md` shows the
  four rows with snapshot `langchain-2026-11-16`.
- `structural`, `contextual` and `chunk-fixed` now point at `langchain-2026-11-16-*`
  collections that do not exist yet: `harness ingest <variant>` before running them.
- Needs Alp: relabel e011 (its page moved, `gotchas.md`); G15 labeling as before.
- 2026-11-18: `graph-local` strategy built (`adapters/graph_local.py`, ranking decision
  G20 in `graph.md`) with eval variant `graph-local`; 108 tests pass, ruff clean; one
  real answer verified against AuraDB. Not scored yet: add it to the plain-terminal
  eval loop above (`... 'hybrid-rerank','graph-local' ...`); AuraDB must be running.
- 2026-11-18: `text2cypher` strategy built (`adapters/text2cypher.py`; guard G12, context
  G21, correction G22, model G23 in `graph.md`) with eval variant `text2cypher`; 148
  tests pass, ruff clean; live queries and one full answer verified against AuraDB.
  Not scored yet: the eval loop becomes
  `... 'hybrid-rerank','graph-local','text2cypher' ...`. On the current golden set it
  is expected to lose (it answers passage questions with keyword `CONTAINS`); its claim
  needs G15's aggregate questions. "Source page retrieved" reads none for it (G21).
- Next build step: `graph-entity` (G10: LLM extraction into its own namespace, G11, G13).
- 2026-11-18: graph work committed (`e604113`), README rewritten for newcomers, graph
  knobs added to `.env.example`; branch `graph-design` pushed, PR #3 open to master; repo made public (Alp, 2026-11-18).
  PR #3 merged to master (checked 2026-11-29).

## State 2026-11-29 (branch `graph-entity`, from master)

- `graph-entity` built (decisions G24-G29 in `graph.md`): `python -m sage.graph.extract`
  (resumable LLM extraction into `data/extractions.jsonl`), `python -m sage.graph.build
  extracted` (loads it into the `Extracted` namespace), strategy and eval variant
  `graph-entity`. 175 tests pass, ruff clean on every touched file.
- Live: 3 extraction calls (11 of 4,797 chunks) with the nemotron free model, output
  checked by hand. Loader and strategy queries are not yet run live: **AuraDB's host
  does not resolve (NXDOMAIN) on 2026-11-29**: Alp confirmed it was paused (a paused Aura
  instance's host stops resolving); resumed 2026-11-29, structural graph intact.
  Verified live: `sage.graph.build extracted --partial` (10.6 min, almost all embedding
  4,797 passages; Build node records 11 of 4,797 extracted, 79 HAS_ENTITY, 53 RELATED)
  and one `graph-entity` query with `SAGE_GRAPH_ENTITY_PARTIAL=1` (3.3 s, sensible
  top 5). That partial build stays in AuraDB; the strategy refuses it without the flag.
  Nothing committed yet.
  Needs Alp: resume it at https://console.neo4j.io, or recreate it (then
  `SAGE_SNAPSHOT=langchain-2026-11-16 uv run python -m sage.graph.build` again).
  `graph-local` and `text2cypher` cannot be scored until then either.
- Extraction needs about 1,200 more calls (~35 s each, two at a time): run it in a plain
  terminal, repeat until it says complete. It shares the free daily request quota with
  the eval loop, so run it after the evals or on another day:
  `$env:SAGE_SNAPSHOT='langchain-2026-11-16'; uv run python -m sage.graph.extract`
  then `uv run python -m sage.graph.build extracted`, then add `'graph-entity'` to the
  eval loop.

## State 2026-12-25 (branch `cloud-hybrid` from `served-prompt`, pushed)

- Two laptops: sage is not part of the 10-minute `agent-sync` (dotfiles and agent-memory
  only). It travels by pushing a branch to the public GitHub repo; `.env` and `data/` are
  per machine.
- Alp: **everything runs on Qdrant Cloud and Neo4j AuraDB**, nothing that costs memory or
  storage on the Mac (rejects local Neo4j/Qdrant servers and local models, although this
  M1 Max with 64 GB could hold them). He approved the order in `retrieval-evidence.md`.
- **Qdrant Cloud is live**: `tech-docs-hybrid` (24,218 points, served) and
  `langchain-2026-11-16` (4,797, evals) both hold keyword vectors; `tech-docs` is the old
  dense-only collection. The app and the evals read only from the cloud. A suspended free
  cluster shows up as "connection reset by peer", not as an HTTP error.
- **AuraDB is live and connected from the Mac** (29bd9238; structural build of 2026-11-16
  intact, plus the 11-chunk extraction). `graph-local` and `agent-graph` are scored:
  `retrieval-evidence.md`. The Windows `dev/sage/.env` has no `NEO4J_*` lines (checked
  2026-12-25); the values come from the credentials `.txt` Aura gave when the instance was
  created. A bare `GraphDatabase.driver(NEO4J_URI)` fails on macOS too ("Unable to retrieve
  routing information" hides a certificate error): use `neo4j_store.connect`.
- `data/qdrant` was deleted from the Mac on 2026-12-25 with Alp's yes; the cloud is the only
  copy, and the snapshots rebuild it.
- Answer model: asked "What does create_agent return?" twice with the same excerpts, the
  free nemotron model declined once and answered correctly once. Retrieval is fixed for
  this question; the generator is the next weak spot.
- Built and tested (212 tests, ruff clean): BM25 as sparse vectors in Qdrant, title and
  heading path for the reranker, `copy_collection`, `harness retrieval` (P/R/F1 with
  intervals, no judge), the `agent` strategy (G30), versioned labeling tools. On Qdrant Cloud,
  `baseline`, `hybrid`, `graph-local`, `agent-graph` and the served app have run; the
  `rerank-cohere`, `hybrid-rerank` and `agent` rows come from an earlier local store.
- `.env` now sets hybrid + rerank and `SAGE_COLLECTION=tech-docs-hybrid`; before, this Mac
  served plain dense search.
- **Alp's target, 2026-12-25: retrieval F1 of at least 0.9 at the lowest cost.** The new
  `focused` strategy gets 0.938 on the tuning half and 0.898 [0.828, 0.958] on 30 held-out
  questions; the setup served before gets 0.767 and 0.686. Details: `retrieval-evidence.md`.
- **Claude labels the eval questions** (Alp, 2026-12-25; replaces "labeling is never
  delegated"). `evals/facts_v2.jsonl`: 64 questions, facts and passages, blind-checked. The
  held-out half is spent: tuning further needs new held-out questions.
- **Served since 2026-12-25: `focused` on free models, without Cohere.** F1 0.930 [0.871, 0.978]
  on 36 unseen questions over all six sites, so the 0.9 target is met. No monthly limit is left;
  the daily one is OpenRouter's 1,000 free calls, about 330 questions. Only the query embedding
  costs credit, a tiny fraction of a cent.
- The Mac's `.env`: `SAGE_STRATEGY=focused`, `SAGE_RERANKER=none`, `SAGE_TOP_K=8`,
  `SAGE_FOCUS_MODEL=particle-ai/particle-1:free,nvidia/nemotron-3.5-super-vl:free`. The Windows
  `.env` needs the same lines.
- All 148 labeled questions have now been scored. A later change needs new ones for a clean check.
- **Only the embeddings cover all six sites.** The Neo4j graph holds the 192 LangChain pages,
  and entity extraction has run on 11 passages in total (checked in the databases 2026-12-25).
  The other five sites have no snapshot in `data/snapshots` to build a graph from.
- **The graph does not raise F1**: it holds none of the 34 facts (of 255) the served search
  misses, and 26 of those were found but not picked (`retrieval-evidence.md`). Its use is
  questions about the documentation itself (counts, links, "which pages"), through
  `text2cypher`, not scored yet. More F1 has to come from the picking step.
- **Alp, 2026-12-25: no graph work, no questions about the documentation itself.** The goal is
  finding the information in the pages. The Neo4j instance stays as it is, unused by the app.
  The picking step is done; what is left to measure is the written answers.
- Not measured yet: faithfulness and answer relevancy of the answers written from it.
- Extraction still 11 of 4,797 chunks (about 1,200 calls, estimated $2 on a small paid
  model). Not needed for the 0.9 target: the text pipeline
  already finds 99.7% of the facts on the tuning half.
- RAGAS scores (faithfulness, relevancy) were not re-run: every arm needs about 290 LLM
  calls under answer-v2. `compare.md` still shows July-corpus rows.

## State 2026-12-27

- `cloud-hybrid` (which contains `served-prompt`) goes to master with the README rewritten
  around the served `focused` strategy. `.env.example` now sets up that same stack; before, it
  switched on Cohere reranking and failed without a Cohere key.
- PR #5 (`langfuse-tracing`) stays open. It is based on `graph-entity` and has to be rebased on
  the new master.
- The live app was checked with two questions against Qdrant Cloud: cited answers in 10 to 14 s.
- Answers are now written by INTELLECT-4 (free) with DeepSeek V4.1 Flash as paid backup
  (`decisions.md`). The Windows `.env` needs the same `SAGE_GENERATION_MODEL` line.
- **Live since 2026-12-27**: Atlas on Cloudflare (https://atlas.alialp.workers.dev), sage on the
  Ubuntu box behind a private tunnel, with limits per visitor and day (`hosting.md`).

## Alp's goals, 2026-11-29 (in this order)

1. Eval loop: started 2026-11-29 by Claude in a separate minimized pwsh window (survives
   Claude Code), all six arms on snapshot `langchain-2026-11-16`, log
   `data/eval-loop-2026-11-29.log`. Done when `evals/runs/compare.md` shows six rows
   with that snapshot. If it died, rerun the same loop; each arm resumes.
2. Graph over the other doc sources (RAGAS, Neo4j, Langfuse, Qdrant, ...) for the
   GraphRAG showcase. Open design forks (need graph.md nodes before code): a new
   multi-source snapshot vs extending G8's LangChain-only one (evals must stay pinned
   to `langchain-2026-11-16`); whether LLM extraction covers all ~24k chunks (about 6,000
   free calls, a week of quota) or structural only for the new sites; AuraDB Free
   limits (200k nodes, 400k relationships; today ~15k nodes).
   Alp, 2026-11-29 (later): if the multi-source graph is built, it is ONE structural
   graph at a time, rebuilt to swap between the eval snapshot and the showcase snapshot
   (strategies already refuse a mismatched Build node). Rejected: a second label-isolated
   graph (big refactor), one shared graph with eval filters (text2cypher cannot be
   filtered, hub-symbol weights shift). Extraction scope for new sites: undecided.
   Then deprioritized: the showcase may be LangChain-only for now; no big LLM-call jobs
   without telling Alp the call count first.
3. Showcase setup of sage + atlas (`../atlas`, Next.js UI over `POST /ask`): served
   strategy choice, run instructions, demo flow.
4. Atlas frontend: a slowly revolving 3D sphere behind/around the question box so the
   page does not look empty. Atlas is its own repo: read its AGENTS.md first.

- 2026-11-29: Qdrant Cloud cluster unreachable (no HTTP reply; likely suspended after a
  week idle), so the served vector strategies fail; graph-local (AuraDB) serves fine.
  Alp resumed it the same day (24,218 points, green); vector serving verified via atlas.
  Atlas `.env.local` now holds `OPENROUTER_API_KEY` (= sage key 2; key 1 is out of free
  daily requests) and `SAGE_API_URL`; atlas chat verified with a calculator tool call.

- 2026-11-29: answer prompt fixed for off-topic/meta questions (Alp: "what is the sun"
  got an essay about emojis in the excerpts). Uncommitted, in worktree `../sage-served`
  (branch `served-prompt`), kept out of this tree so the running eval loop's remaining
  arms keep one prompt. Prompt `answer-v2`: names the corpus scope (snapshot's sources,
  else `SAGE_SOURCES`, via new `DocSource.title`), one-line decline, brief redirect with
  example questions for chit-chat; the harness answer cache now keys on
  `<model> (answer-v2)`, so merging it makes every arm regenerate. 178 tests pass.

- 2026-12-01: the answer-v1 eval loop had stopped on 2026-11-29 at 22:32 (no process
  left): baseline, hybrid, rerank-cohere fully scored; hybrid-rerank scored, no
  scorecard; graph-local 14 of 36 scores. Outputs committed as the last v1 record.
  `served-prompt` committed and rebased onto master; worktrees `../sage-served` and
  `../sage-langfuse` removed (`langfuse-tracing` stays a branch, PR #5 open). One
  checkout again. Next: merge `served-prompt`, re-run evals under answer-v2 (tell Alp
  the LLM call count first).

## Blocked

- `rerank-bge` stays segfault-blocked (`gotchas.md`).

## Next up

1. `hybrid-rerank` (the served stack) scored 2026-11-15, answerable n=22: faithfulness 0.891, relevancy 0.708, precision 0.842, recall 0.800, source page 0.818. Mixed vs `rerank-cohere` (0.961 / 0.723 / 0.896 / 0.759 / 0.773): best recall and source-page hit, but lower precision and faithfulness. This trips the revisit-if in `decisions.md`; keep/drop BM25 in the served stack is Alp's call. Graph design explainer for Alp: https://claude.ai/artifact/XJr9DH9Ktz8xjNZWj3yTBo (private; built from `graph.md`).
2. Score the contextual arms against the same generator and judge.
3. Alp labels ~20 more multi-hop questions: with 4 of 36, a GraphRAG win cannot show up
   in the scorecard. (Labeling is never delegated, see `decisions.md`.)
4. Done 2026-12-25: native hybrid in Qdrant (sparse vectors with IDF + dense in one
   collection).
5. Neo4j graph from doc structure first (page links, heading tree, class mentions,
   zero LLM cost), LLM entity extraction as the paid comparison arm; each graph strategy
   stands alone (fusion with RRF optional). Design record: `graph.md` (decision nodes G1-G15).
   Built 2026-11-15 on branch `graph-design`: the `RetrievalStrategy` port, with today's
   flow as the `vector` strategy (`SAGE_STRATEGY`); 62 tests pass, real `sage.ask` verified.
   Built 2026-11-16 (same branch, uncommitted): frozen snapshot, `GraphStore` port +
   Neo4j adapter, structural builder; the graph is live in AuraDB (see below).
6. Machine limit: 3.6 GB RAM, Docker not running. Local Neo4j + Qdrant server will not
   fit; the free managed tiers (AuraDB Free, Qdrant Cloud free) are the realistic
   "free" option, and both pause when idle.

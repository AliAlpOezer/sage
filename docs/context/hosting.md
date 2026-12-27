---
topic: hosting
updated: 2026-12-27
---

# Hosting - sage behind Atlas on Cloudflare

Alp, 2026-12-27: stop running it locally; put it on Cloudflare with Atlas as the frontend and
sage as the backend. This ends the deferral of 2026-11-09. Limits and prices below are from
Cloudflare's docs, read 2026-12-27.

## Sage needs the Workers Paid plan ($5 a month), whichever way it is hosted there

- **Container** (recommended): the FastAPI app runs unchanged in a Docker image behind a small
  Worker. Containers do not exist on the free plan. The $5 include 25 GiB-hours of memory and
  375 vCPU-minutes a month, billed only while an instance is awake.
- **Python Worker**: also not free in practice. The free plan allows 10 ms of CPU per request
  and 50 outgoing requests; a warm question took 51 ms of CPU on the M1 Max (measured
  2026-12-27, 198 MB resident). `threading` does not work there, and the synchronous httpx and
  qdrant-client calls would need a rewrite.
- **Cloudflare Tunnel to the Mac**: free, but the Mac has to stay on, which is what Alp wants
  to get away from.

`wrangler deploy` builds the image with a local Docker, and this Mac has none. Build it in CI
(Workers Builds or GitHub Actions) instead of installing Docker here.

## Atlas

- Cloudflare's docs recommend `vinext` (beta) for Next.js on Workers; OpenNext is the older way.
- The checkout `../atlas` shows about 50 modified files. That is CRLF line endings, except
  `CLAUDE.md`, now an import of the untracked `AGENTS.md`, and small edits in two docs. Work
  in a separate worktree so they stay untouched. Its branch `add-context-pack` is not pushed.
- Atlas's chat defaults to Claude Haiku, but `.env.local` has no Anthropic key.

## A public page spends the free model quota

One question costs about three of OpenRouter's 1,000 free calls a day. Keep sage reachable only
from Atlas (service binding, `workers_dev: false`) and put a rate limit on Atlas's API routes.

## State

Nothing is deployed. `wrangler` 4.177.0 is installed on the Mac and not logged in; Alp has to
run `wrangler login` and choose the plan.

---
topic: hosting
updated: 2026-12-27
---

# Hosting - sage behind Atlas on Cloudflare

Alp, 2026-12-27: stop running it locally; put it on Cloudflare with Atlas as the frontend and
sage as the backend. This ends the deferral of 2026-11-09. Limits and prices below are from
Cloudflare's docs, read 2026-12-27.

## Decided 2026-12-27 (Alp): sage runs on the Ubuntu box, Atlas on Cloudflare

- **Box**: `alpiclawd`, on the tailnet. sage runs as `sage.service`, bound to 127.0.0.1:8000.
  `sh deploy/deploy.sh alpiclawd` installs or updates it from this checkout.
- **Atlas to sage**: a Cloudflare Tunnel from the box, reached through a Workers VPC binding named
  `SAGE`. No open port, no public address, no domain needed. Workers VPC is in beta and free on
  every plan (docs, 2026-12-27).
- **Limits** (Alp wants these kept), in Atlas `lib/rate-limit.ts`: 5 questions a minute and 20 a day
  per visitor, 250 a day for everyone; chat 10 a minute, 10 a day, 50 for everyone. They fit
  OpenRouter's 1,000 free calls a day. All counts live in a Durable Object: Cloudflare's rate limiting
  binding let 8 simultaneous questions through a limit of 5 on the live site.
- Consequence accepted: when the box is off, asleep or offline, `/ask` shows an error.
- Rejected: the paid plan for a sage container (next section); Tailscale Funnel (gives sage a
  public address).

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
  in a separate worktree so they stay untouched. Atlas's `main` is the deployed version.
- The chat offers only models whose key is set; deployed, that is OpenRouter's free ones.

## State, 2026-12-27: live

- Atlas: https://atlas.alialp.workers.dev (Worker `atlas`, free plan). A real question went from the
  browser through the tunnel to the box and back with sources in about 14 s.
- Box `alpiclawd` (Ubuntu 24.04, 7.7 GB RAM): `sage.service` and `sage-tunnel.service`, both enabled
  at boot. Code in `/opt/sage/app`, settings in `/etc/sage/sage.env`, tunnel token in
  `/etc/sage/tunnel.token` (root only). `cloudflared` comes from Cloudflare's apt repository.
- Cloudflare: tunnel `sage-box`, VPC service `sage` (127.0.0.1:8000 on the box), Worker secret
  `OPENROUTER_API_KEY`.
- Update sage: `sh deploy/deploy.sh alpiclawd` sends this checkout, no push needed. The tunnel unit
  is installed by hand from `deploy/sage-tunnel.service`; the script does not touch it.
- Update Atlas: `pnpm run deploy` in its checkout.
- When `/ask` fails: is the box online, then `journalctl -u sage` and `journalctl -u sage-tunnel`.

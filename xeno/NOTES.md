# Xeno bridge notes (known issues + app chat route)

## App chat route (added 18 Dec 2026)

POST /v1/chat/completions  (alias: /chat/completions)

- Header: `X-Token: <value of XENO_APP_TOKEN>` (kept in `~/.xeno_api.env` on the studio only.
  It is deliberately NOT in this repo, not in studio.txt, and not in go.html).
- Body: `{"messages":[{"role":"user","content":"..."}]}`. The last 12 messages are kept.
  The system prompt is the bot's own (`xr.P` + `xr.CAP`), so answers match the Telegram bot.
- Reply: OpenAI shape — `choices[0].message.content`, plus `usage`.
- `max_tokens` defaults to 800 (capped at 1200). The Telegram handler still uses 160.
- Speed on this CPU studio: about 4 tokens/second. ~100 tokens ≈ 25-30 s, ~220 tokens ≈ 57 s.

## Known bug (found 18 Dec 2026, left unfixed on purpose)

`POST /put` reads the request body twice: once in `do_POST`, then again inside `_put`.
With a normal `Content-Length` upload the second read blocks forever and the request hangs.
Chunked uploads (`Transfer-Encoding: chunked`) work, because the first read gets 0 bytes.
Fix: pass the bytes already read in `do_POST` into `_put` instead of reading again.

## Address

`xeno/studio.txt` in this repo holds the tunnel URL. It changes on every studio wake
(the free plan restarts the studio every ~4 hours), so always read it with a cache-buster
(`?x=<timestamp>`): GitHub raw serves a stale copy for a few minutes.
Stable human link: https://muslimlifeapp.github.io/zeno-uploads-privacy/xeno/go.html
## Tunnel publishers (18 Dec 2026)

Two supervisors run side by side: `bridge_up.sh` (cloudflare quick tunnel) and
`pg_up.sh` (pinggy, silent fallback). Before this date both wrote studio.txt, so
the published address flapped: cloudflare would publish a quick-tunnel URL whose
hostname had no DNS record yet, pinggy saw the published address fail and wrote
its own URL back.

Rules now:

- `bridge_up.sh` publishes a cloudflare URL only after `curl <url>/health` returns
  200 from the internet (two tries), not just the local :8098 check.
- `pg_up.sh` publishes pinggy only when the cloudflare URL fails two checks in a
  row AND the currently published address is dead. Pinggy stays installed and
  silent otherwise. Its free tunnels still expire after 60 minutes, so it is a
  fallback, never the primary.
- Backups: `bridge_up.sh.bak-cfonly`, `pg_up.sh.bak-cfonly`.
- Revert: copy the backups back, then
  `pkill -f xeno/bridge_up.sh; pkill -f xeno/pg_up.sh; cd ~/xeno;
   setsid nohup bash bridge_up.sh >> pub/bridge_sup.log 2>&1 &
   setsid nohup bash pg_up.sh >> pub/pg.log 2>&1 &`
  Restarting the supervisors does not touch the bridge process or the tunnel.
## Tunnel order (26 Dec 2026)

Cloudflare quick tunnel is primary. `bridge_up.sh` publishes a cloudflare URL only after
`curl /health` returns 200 from the internet (two tries), not just the local :8098 check.
`pg_up.sh` keeps pinggy installed and silent: it publishes a pinggy address only when the
cloudflare URL fails two checks in a row AND the currently published address is dead. Pinggy
free tunnels still expire after 60 minutes, so pinggy is a fallback, never the primary.

Cloudflare is never put in front of Adam as a link. The address lives only in `studio.txt`,
which the app reads on every open, so he never clicks it and never sees a Cloudflare error
page. The 26 Dec "Error 1033" came from a cloudflared whose stdout pointed at a log file that
had been deleted and recreated (so the log held a stale address) plus a dead `bridge_up`
supervisor. Both were fixed; a healthy cloudflared does not produce 1033.

Supervisors: `bridge_up.sh` (cloudflare quick tunnel + api server) and `pg_up.sh` (pinggy
fallback). Backups: `bridge_up.sh.bak-cfonly`, `bridge_up.sh.bak-nocloudflare` (newest, with
the public-health gate), `pg_up.sh.bak-cfonly`. The 26 Dec cloudflare-wait patch is reverted;
do not re-apply it. Restarting the supervisors does not touch the bridge process or the tunnel.

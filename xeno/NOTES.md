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

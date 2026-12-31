# -*- coding: utf-8 -*-
"""Xeno bridge: tiny HTTP API in front of the bot, for the Android app.

GET  /health              -> status json (no token needed)
POST /chat  {"text": ".."} -> {"reply": ".."}   (needs token)
GET  /chat?text=..&t=..    -> same, for quick tests

Token comes from env XENO_API_TOKEN. Never stored in this repo.
"""
import json
import os
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

BOT = os.environ.get("XENO_DIR", os.path.expanduser("~/xeno"))
TOKEN = os.environ.get("XENO_API_TOKEN", "")
APPTOK = os.environ.get("XENO_APP_TOKEN", "")
TOOLTOK = os.environ.get("XENO_TOOL_TOKEN", "")
PORT = int(os.environ.get("XENO_API_PORT", "8098"))
MAXTEXT = 2000

sys.path.insert(0, BOT)


ETA_TXT = ("\n\nلو الطلب محتاج أكتر من خطوة (بحث أو تنزيل أو مونتاج)، ابدأ ردك بسطر واحد قصير بالمصري "
           "تقول فيه هتعمل إيه وقد إيه هياخد وقت، مثال: \"هجيب الكليب وأقصّه، ده ممكن ياخد ٤-٥ دقايق\". "
           "متكتبش السطر ده لو الرد بسيط.")


def _pgrep(pat):
    try:
        out = subprocess.run(["pgrep", "-f", pat], capture_output=True, text=True, timeout=5).stdout.split()
        return [int(x) for x in out if x.isdigit()]
    except Exception:
        return []


def health():
    d = {"ok": True, "model": "m4.gguf", "llama": False, "bot_pid": None,
         "poll_age_s": None, "reply_age_s": None, "answering": False}
    try:
        hb = json.load(open(os.path.join(BOT, "state", "heartbeat.json"), encoding="utf-8"))
        now = time.time()
        if hb.get("poll"):
            d["poll_age_s"] = int(now - hb["poll"])
        if hb.get("reply"):
            d["reply_age_s"] = int(now - hb["reply"])
        d["answering"] = d["poll_age_s"] is not None and d["poll_age_s"] <= 45
    except Exception:
        pass
    d["llama"] = bool(_pgrep("llama-server"))
    xr = _pgrep("xr.py")
    d["bot_pid"] = xr[0] if xr else None
    if not d["llama"]:
        d["ok"] = False
    return d


_MODEL_LOCK = threading.Lock()
FAIL = "حاولت أرد ومقدرتش"


def answer(text, uid="app"):
    import xr
    last = ""
    for attempt in (1, 2):
        with _MODEL_LOCK:
            try:
                last = xr._mrep(text, uid) or ""
            except Exception as e:
                last = ""
        if last and FAIL not in last:
            return last
        time.sleep(2)
    raise RuntimeError("model did not answer")


class H(BaseHTTPRequestHandler):
    server_version = "xeno-bridge/1"
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *a):
        sys.stderr.write("%s %s\n" % (time.strftime("%H:%M:%S"), fmt % a))

    def _send(self, code, obj):
        b = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(b)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(b)

    def do_GET(self):
        u = urlparse(self.path)
        if u.path == "/health":
            return self._send(200, health())
        if u.path == "/dump":
            try:
                p = os.path.expanduser("~/xeno/state/dump.json")
                obj = json.load(open(p, encoding="utf-8")) if os.path.exists(p) else {"ok": False, "error": "no dump yet"}
                return self._send(200, obj)
            except Exception as ex:
                return self._send(500, {"ok": False, "error": "dump: %s" % ex})
        if u.path == "/chat":
            q = parse_qs(u.query)
            return self._chat((q.get("text") or [""])[0], (q.get("t") or [""])[0])
        if u.path == "/commands":
            try:
                import xcat
                return self._send(200, xcat.catalog())
            except Exception as ex:
                return self._send(500, {"ok": False, "error": "catalog: %s" % ex})
        if u.path in ("/", "/index.html"):
            return self._send(200, {"ok": True, "service": "xeno-bridge", "endpoints": ["/health", "/chat", "/commands"]})
        return self._send(404, {"ok": False, "error": "not found"})

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, X-Token")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_POST(self):
        u = urlparse(self.path)
        n = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(n).decode("utf-8", "replace") if n else ""
        try:
            body = json.loads(raw) if raw.strip().startswith("{") else {}
        except Exception:
            body = {}
        if u.path == "/put":
            return self._put(u)
        if u.path in ("/v1/chat/completions", "/chat/completions"):
            return self._oai(body)
        if u.path in ("/v1/tool/chat/completions", "/tool/chat/completions"):
            return self._oai(body, tool=True)
        if u.path == "/dump":
            tok = self.headers.get("X-Dump") or self.headers.get("X-Token") or ""
            if not (APPTOK and tok == APPTOK):
                return self._send(401, {"ok": False, "error": "bad dump token"})
            if not raw or len(raw) > 4000000:
                return self._send(400, {"ok": False, "error": "bad body", "got": len(raw)})
            try:
                json.loads(raw)
            except Exception as ex:
                return self._send(400, {"ok": False, "error": "bad json: %s" % str(ex)[:80]})
            p = os.path.expanduser("~/xeno/state/dump.json")
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, "w", encoding="utf-8") as f:
                f.write(raw)
            return self._send(200, {"ok": True, "bytes": len(raw), "path": p})
        if u.path != "/chat":
            return self._send(404, {"ok": False, "error": "not found"})
        tok = self.headers.get("X-Token") or body.get("token") or ""
        return self._chat(body.get("text") or "", tok)

    def _put(self, u):
        """One-off upload for moving a file onto the Studio. Needs the token in ~/.xeno_put."""
        tok = self.headers.get("X-Put") or ""
        want = ""
        try:
            want = open(os.path.expanduser("~/.xeno_put"), encoding="utf-8").read().strip()
        except Exception:
            want = ""
        if not want or tok != want:
            return self._send(401, {"ok": False, "error": "bad put token"})
        n = int(self.headers.get("Content-Length") or 0)
        try:
            with open(os.path.expanduser("~/xeno/pub/putlog.txt"), "a") as lg:
                lg.write("%s n=%s hdrs=%s\n" % (time.strftime("%H:%M:%S"), n, dict(self.headers)))
        except Exception:
            pass
        if (self.headers.get("Transfer-Encoding") or "").lower() == "chunked":
            body = b""
            while True:
                line = self.rfile.readline().strip()
                if not line:
                    break
                try:
                    size = int(line.split(b";")[0], 16)
                except Exception:
                    break
                if size == 0:
                    self.rfile.readline()
                    break
                body += self.rfile.read(size)
                self.rfile.read(2)
            data = body
        else:
            if n <= 0 or n > 8000000:
                return self._send(400, {"ok": False, "error": "bad size", "n": n})
            data = self.rfile.read(n)
        if not data or len(data) > 8000000:
            return self._send(400, {"ok": False, "error": "bad body", "got": len(data)})
        name = (parse_qs(u.query).get("name") or ["upload.bin"])[0]
        name = os.path.basename(name)[:80] or "upload.bin"
        dest = os.path.expanduser("~/xeno/incoming")
        os.makedirs(dest, exist_ok=True)
        full = os.path.join(dest, name)
        with open(full, "wb") as f:
            f.write(data)
        return self._send(200, {"ok": True, "bytes": len(data), "path": full})

    def _chat(self, text, tok):
        if not TOKEN:
            return self._send(503, {"ok": False, "error": "no token configured on the bridge"})
        if tok != TOKEN:
            return self._send(401, {"ok": False, "error": "bad token"})
        text = (text or "").strip()[:MAXTEXT]
        if not text:
            return self._send(400, {"ok": False, "error": "empty text"})
        t0 = time.time()
        try:
            rep = answer(text)
        except Exception as e:
            return self._send(502, {"ok": False, "error": "model did not answer", "detail": str(e)[:120]})
        return self._send(200, {"ok": True, "reply": rep, "seconds": round(time.time() - t0, 2)})


    def _oai(self, body, tool=False):
        """OpenAI-shaped chat for the app: messages[] in, choices[] out.

        Needs X-Token = XENO_APP_TOKEN (separate from the /chat token).
        Same model, same system prompt (xr.P + xr.CAP) and same sampling as the
        Telegram handler, but its own max_tokens so app answers are not cut short.
        """
        tok = self.headers.get("X-Token") or body.get("token") or ""
        if tool:
            if not TOOLTOK:
                return self._send(503, {"error": {"message": "no tool token configured"}})
            if tok != TOOLTOK:
                return self._send(401, {"error": {"message": "bad tool token"}})
        else:
            if not APPTOK:
                return self._send(503, {"error": {"message": "no app token configured"}})
            if tok != APPTOK:
                return self._send(401, {"error": {"message": "bad token"}})
        msgs = body.get("messages") or []
        if not isinstance(msgs, list) or not msgs:
            return self._send(400, {"error": {"message": "messages[] required"}})
        if tool:
            try:
                _lm = msgs[-1] if isinstance(msgs[-1], dict) else {}
                self.log_message("tool-round role=%s name=%s chars=%d", str(_lm.get("role")), str(_lm.get("name") or ""), len(str(_lm.get("content") or "")))
            except Exception:
                pass
        try:
            want = int(body.get("max_tokens") or 300)  # CAP-SHORT
        except Exception:
            want = 800
        want = max(64, min(want, 1200))
        if not body.get("max_tokens"):  # CAP-SHORT
            try:
                _u = str((msgs[-1] or {}).get("content") or "")
            except Exception:
                _u = ""
            if len(_u) <= 80:
                want = 220

        if not body.get("stream"):
            want = min(want, 160)  # CAP_PLAIN 2.4tok/s
        t0 = time.time()
        try:
            import xr
            sysmsg = (getattr(xr, "P", "") or "") + (getattr(xr, "CAP", "") or "")
            conv = []
            if sysmsg:
                conv.append({"role": "system", "content": sysmsg + ETA_TXT})
            for m in msgs[-12:]:
                if not isinstance(m, dict):
                    continue
                role = str(m.get("role") or "user")
                if role not in ("user", "assistant", "system"):
                    role = "user"
                cont = str(m.get("content") or "").strip()
                if cont:
                    conv.append({"role": role, "content": cont[:MAXTEXT]})
            if not any(x["role"] == "user" for x in conv):
                return self._send(400, {"error": {"message": "no user message"}})
            try:
                _last = [x["content"] for x in conv if x["role"] == "user"][-1]
                _kb = __import__("kbhook").block(_last)
                if _kb:
                    if conv and conv[0]["role"] == "system":
                        conv[0]["content"] = conv[0]["content"] + _kb
                    else:
                        conv.insert(0, {"role": "system", "content": _kb})
            except Exception:
                pass
            if body.get("stream"):
                return self._stream_sse(conv, want)
            payload = {"messages": conv, "max_tokens": want,
                       "temperature": 0.4, "top_p": 0.85, "top_k": 20,
                       "repeat_penalty": 1.15,
                       "chat_template_kwargs": {"enable_thinking": False}}
            with xr._ASK_LOCK:
                d = xr.j("http://127.0.0.1:%d/v1/chat/completions" % xr.PORT, payload, 300)
            rep = ((d.get("choices") or [{}])[0].get("message") or {}).get("content") or ""
            us = d.get("usage", {}) or {}
        except Exception as e:
            return self._send(502, {"error": {"message": "model did not answer", "detail": str(e)[:160]}})
        return self._send(200, {
            "id": "chatcmpl-%d" % int(t0),
            "object": "chat.completion",
            "created": int(t0),
            "model": "xeno",
            "choices": [{"index": 0, "message": {"role": "assistant", "content": rep.strip()}, "finish_reason": "stop"}],
            "usage": us,
            "seconds": round(time.time() - t0, 2),
        })


    def _stream_sse(self, conv, want):  # SSE2
        """OpenAI-shaped SSE: choices[0].delta.content, ends with [DONE]."""
        import json as _json, http.client, queue as _q, threading as _th, xr as _xr
        payload = {"messages": conv, "max_tokens": want,
                   "temperature": 0.4, "top_p": 0.85, "top_k": 20,
                   "repeat_penalty": 1.15, "stream": True,
                   "chat_template_kwargs": {"enable_thinking": False}}
        try:
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream; charset=utf-8")
            self.send_header("Cache-Control", "no-cache, no-transform")
            self.send_header("X-Accel-Buffering", "no")
            self.send_header("Connection", "close")
            self.end_headers()
            self.close_connection = True
        except Exception:
            return
        w = self.wfile
        q = _q.Queue()

        def wl(txt):
            w.write(txt.encode("utf-8"))
            w.flush()

        try:
            wl(": open\n\n")
        except Exception:
            return

        def reader():
            conn = None
            try:
                conn = http.client.HTTPConnection("127.0.0.1", _xr.PORT, timeout=600)
                conn.request("POST", "/v1/chat/completions",
                             body=_json.dumps(payload),
                             headers={"Content-Type": "application/json"})
                r = conn.getresponse()
                while True:
                    raw = r.readline()
                    if not raw:
                        q.put(None)
                        break
                    q.put(raw)
            except Exception as e:
                q.put(("ERR", str(e)[:200]))
            finally:
                try:
                    if conn:
                        conn.close()
                except Exception:
                    pass

        _th.Thread(target=reader, daemon=True).start()
        done = False
        err = None
        while True:
            try:
                item = q.get(timeout=12)
            except _q.Empty:
                try:
                    wl(": ping\n\n")
                    continue
                except Exception:
                    return
            if item is None:
                break
            if isinstance(item, tuple):
                err = item[1]
                break
            line = item.decode("utf-8", "replace").rstrip("\n")
            if line.startswith("data: [DONE]"):
                done = True
            elif line.startswith("data: "):  # SSE-NULL-FIX
                try:
                    _o = _json.loads(line[6:])
                    for _c in (_o.get("choices") or []):
                        _d = _c.get("delta") or {}
                        if _d.get("content", "") is None:
                            _d["content"] = ""
                    line = "data: " + _json.dumps(_o, ensure_ascii=False)
                except Exception:
                    pass
            try:
                wl(line + "\n")
            except Exception:
                return
            if done:
                break
        if not done:
            try:
                wl("data: " + _json.dumps({"error": {"message": err or "stream ended without terminator", "type": "stream_error"}}, ensure_ascii=False) + "\n\n")
                wl("data: [DONE]\n\n")
            except Exception:
                pass


def main():
    srv = ThreadingHTTPServer(("0.0.0.0", PORT), H)
    sys.stderr.write("xeno-bridge on :%d  token=%s  bot=%s\n" % (PORT, "set" if TOKEN else "MISSING", BOT))
    srv.serve_forever()


try:
    import xeno_routes as _R
    _C = [v for k, v in list(globals().items()) if isinstance(v, type) and hasattr(v, 'do_GET')]
    if _C:
        _K = _C[-1]
        _o = _K.do_GET
        def _g(self):
            from urllib.parse import urlparse
            _u = urlparse(self.path)
            if _u.path in ('/dl', '/job'):
                return _R.handle(self, _u)
            return _o(self)
        _K.do_GET = _g
        _o2 = _K.do_POST
        def _p(self):
            from urllib.parse import urlparse, parse_qs
            _u = urlparse(self.path)
            if _u.path == '/upload':
                return _R.up(self, parse_qs(_u.query or ''))
            return _o2(self)
        _K.do_POST = _p
        print('routes wired')
except Exception as _e:
    print('wire fail', _e)

try:
    import looks_page as _LP
    _LC=[v for k,v in list(globals().items()) if isinstance(v,type) and hasattr(v,"do_GET")]
    if _LC:
        _LK=_LC[-1]; _lo=_LK.do_GET
        def _lg(self):
            from urllib.parse import urlparse
            _u=urlparse(self.path)
            if _u.path.startswith("/looks"):
                return _LP.handle(self,_u)
            return _lo(self)
        _LK.do_GET=_lg
        print("looks wired")
except Exception as _e:
    print("looks wire fail", _e)

def _warmup():  # WARMUP-XENO
    import threading as _th, time as _t
    def _run():
        for _i in range(40):
            try:
                import xr as _x, json as _j, urllib.request as _u
                _u.urlopen(_u.Request("http://127.0.0.1:%d/v1/chat/completions" % _x.PORT,
                    _j.dumps({"messages": [{"role": "user", "content": "hi"}], "max_tokens": 1,
                              "temperature": 0.0,
                              "chat_template_kwargs": {"enable_thinking": False}}).encode(),
                    {"Content-Type": "application/json"}), timeout=900).read()
                return
            except Exception:
                _t.sleep(10)
    _th.Thread(target=_run, daemon=True).start()


if __name__ == "__main__":
    _warmup()
    main()


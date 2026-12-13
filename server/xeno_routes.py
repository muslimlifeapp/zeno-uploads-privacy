import os, time
PUB = os.path.expanduser('~/xeno/pub')
_DL = {}

def _tok():
    try:
        return open(os.path.expanduser('~/.xeno_put')).read().strip()
    except Exception:
        return ''

def _bad(tok):
    w = _tok()
    return (not w) or tok != w

def handle(h, u):
    from urllib.parse import parse_qs
    q = parse_qs(u.query or '')
    if u.path == '/dl':
        dl(h, q)
        return True
    if u.path == '/job':
        job(h, q)
        return True
    return False

def dl(h, q):
    if _bad((q.get('t') or [''])[0]):
        return h._send(401, {'ok': False, 'error': 'bad token'})
    name = os.path.basename((q.get('f') or [''])[0])
    now = time.time()
    if not name or _DL.get(name, 0) > now - 300:
        return h._send(410, {'ok': False, 'error': 'bad or used name'})
    f = os.path.join(PUB, name)
    if not os.path.isfile(f):
        return h._send(404, {'ok': False, 'error': 'no file'})
    data = open(f, 'rb').read()
    _DL[name] = now
    h.send_response(200)
    h.send_header('Content-Type', 'video/mp4')
    h.send_header('Content-Length', str(len(data)))
    h.send_header('Content-Disposition', 'attachment; filename=%s' % name)
    h.send_header('Access-Control-Allow-Origin', '*')
    h.end_headers()
    h.wfile.write(data)

def job(h, q):
    if _bad((q.get('t') or [''])[0]):
        return h._send(401, {'ok': False, 'error': 'bad token'})
    want = (q.get('id') or [''])[0]
    rows = []
    try:
        for ln in open(os.path.join(PUB, 'jobs.txt'), encoding='utf-8'):
            p = ln.rstrip('\n').split('\t')
            if len(p) >= 3:
                rows.append(p)
    except Exception:
        rows = []
    out = []
    for stamp, src, dst in rows[-20:]:
        if want and stamp != want:
            continue
        ok = os.path.isfile(dst)
        out.append({'id': stamp, 'state': 'done' if ok and os.path.getsize(dst) > 1000 else 'running',
                    'out': os.path.basename(dst), 'bytes': os.path.getsize(dst) if ok else 0})
    return h._send(200, {'ok': True, 'jobs': out})

def up(h, q):
    if _bad((q.get('t') or [''])[0]):
        return h._send(401, {'ok': False, 'error': 'bad token'})
    raw = (q.get('name') or [''])[0]
    if not raw or '..' in raw or '/' in raw or chr(92) in raw or raw.startswith('.'):
        return h._send(400, {'ok': False, 'error': 'bad name'})
    name = raw
    if not name or '..' in name or name.startswith('.'):
        return h._send(400, {'ok': False, 'error': 'bad name'})
    n = int(h.headers.get('Content-Length') or 0)
    if n <= 0 or n > 40 * 1024 * 1024:
        return h._send(413, {'ok': False, 'error': 'size'})
    data = h.rfile.read(n)
    d = os.path.expanduser('~/xeno/incoming')
    os.makedirs(d, exist_ok=True)
    f = os.path.join(d, time.strftime('%H%M%S_') + name)
    open(f, 'wb').write(data)
    return h._send(200, {'ok': True, 'name': os.path.basename(f), 'bytes': len(data)})

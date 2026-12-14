"""looks_page.py - the looks studio page served by the xeno bridge at /looks."""
import os, json, time, urllib.parse

PUB = os.path.expanduser('~/xeno/pub/looks')
CHOICE = os.path.expanduser('~/xeno/looks_choice.json')

LOOKS = [
    ('none', 'بدون لوك', 'الأصل زي ما هو'),
    ('film', 'Film', 'حبيبات فيلم وفينييت'),
    ('teal_orange', 'Teal / Orange', 'تيل وبرتقالي سينمائي'),
    ('bw_high', 'B&W High', 'أبيض وأسود بتباين عالي'),
    ('vhs', 'VHS', 'شريط قديم وخطوط'),
    ('neon', 'Neon', 'ألوان مشبعة وحدة'),
    ('warm_old', 'Warm Old', 'دافي مائل للقديم'),
    ('cool_cine', 'Cool Cine', 'بارد سينمائي'),
]
NAMES = [k for k, _, _ in LOOKS]


def current():
    try:
        with open(CHOICE) as f:
            v = json.load(f).get('look', 'none')
        return v if v in NAMES else 'none'
    except Exception:
        return 'none'


def _raw(h, code, ct, body):
    h.send_response(code)
    h.send_header('Content-Type', ct)
    h.send_header('Content-Length', str(len(body)))
    h.send_header('Access-Control-Allow-Origin', '*')
    h.end_headers()
    h.wfile.write(body)

CSS = """
*{box-sizing:border-box}body{margin:0;padding:18px 14px 40px;background:#0d0f12;color:#e8ecf1;
font-family:system-ui,-apple-system,'Segoe UI',Tahoma,sans-serif}
h1{font-size:20px;margin:0 0 4px}p.sub{margin:0 0 16px;color:#8d97a5;font-size:13px}
.g{display:grid;grid-template-columns:repeat(auto-fill,minmax(150px,1fr));gap:12px}
a.c{display:block;text-decoration:none;color:inherit;background:#161a20;border:2px solid #222a33;
border-radius:12px;overflow:hidden;padding-bottom:8px}
a.c.sel{border-color:#35c07a;box-shadow:0 0 0 3px rgba(53,192,122,.18)}
video{width:100%;display:block;aspect-ratio:16/9;object-fit:cover;background:#000}
b{display:block;font-size:14px;padding:8px 10px 0}
span{display:block;font-size:11px;color:#8d97a5;padding:2px 10px 0;line-height:1.35}
i{display:block;font-size:11px;color:#35c07a;padding:4px 10px 0;font-style:normal}
"""


def _html():
    cur = current()
    cards = []
    for k, ar, desc in LOOKS:
        sel = ' sel' if k == cur else ''
        tag = '<i>المختار دلوقتي</i>' if k == cur else ''
        cards.append(
            '<a class="c%s" href="/looks/pick?name=%s">'
            '<video src="/looks/v/%s.mp4#t=0.6" autoplay muted loop playsinline preload="metadata"></video>'
            '<b>%s</b><span>%s</span>%s</a>' % (sel, k, k, ar, desc, tag)
        )
    return (
        '<!doctype html><html lang="ar" dir="rtl"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        '<title>اللوكس</title><style>%s</style></head><body>'
        '<h1>لوك الفيديو الجاي</h1>'
        '<p class="sub">دوس على أي لوك يتحفظ كاختيار للمونتاج الجاي. المعاينة من كليب حقيقي.</p>'
        '<div class="g">%s</div></body></html>' % (CSS, ''.join(cards))
    )


def handle(h, u):
    if u.path in ('/looks', '/looks/'):
        return _raw(h, 200, 'text/html; charset=utf-8', _html().encode('utf-8'))
    if u.path == '/looks/choice':
        return _raw(h, 200, 'application/json; charset=utf-8',
                    json.dumps({'look': current()}).encode('utf-8'))
    if u.path.startswith('/looks/v/'):
        name = u.path[len('/looks/v/'):]
        if name.endswith('.mp4'):
            name = name[:-4]
        if name not in NAMES:
            return _raw(h, 404, 'text/plain; charset=utf-8', b'unknown look')
        p = os.path.join(PUB, name + '.mp4')
        if not os.path.exists(p):
            return _raw(h, 404, 'text/plain; charset=utf-8', b'preview missing')
        with open(p, 'rb') as f:
            return _raw(h, 200, 'video/mp4', f.read())
    if u.path == '/looks/pick':
        q = urllib.parse.parse_qs(u.query)
        n = (q.get('name') or ['none'])[0]
        if n not in NAMES:
            n = 'none'
        try:
            with open(CHOICE, 'w') as f:
                json.dump({'look': n, 'ts': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}, f)
        except Exception as ex:
            return _raw(h, 500, 'text/plain; charset=utf-8', str(ex).encode('utf-8'))
        h.send_response(303)
        h.send_header('Location', '/looks')
        h.send_header('Content-Length', '0')
        h.end_headers()
        return None
    return _raw(h, 404, 'text/plain; charset=utf-8', b'not found')

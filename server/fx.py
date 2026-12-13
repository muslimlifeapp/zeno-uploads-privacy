p='xeno_routes.py'
s=open(p).read()
old="    name = (q.get('name') or [''])[0].replace('\\\\', '/').split('/')[-1]\n"
if 'raw = (q.get' in s:
    print('already')
else:
    assert s.count(old)==1, s.count(old)
    new=("    raw = (q.get('name') or [''])[0]\n"
         "    if not raw or '..' in raw or '/' in raw or chr(92) in raw or raw.startswith('.'):\n"
         "        return h._send(400, {'ok': False, 'error': 'bad name'})\n"
         "    name = raw\n")
    open(p,'w').write(s.replace(old,new))
    print('fixed')

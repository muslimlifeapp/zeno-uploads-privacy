p='xeno_api.py'
s=open(p).read()
if '_R.up(' in s:
    print('already')
else:
    a='        _K.do_GET = _g\n'
    assert s.count(a)==1, s.count(a)
    w=("        _o2 = _K.do_POST\n"
       "        def _p(self):\n            from urllib.parse import urlparse, parse_qs\n"
       "            _u = urlparse(self.path)\n"
       "            if _u.path == '/upload':\n                return _R.up(self, parse_qs(_u.query or ''))\n"
       "            return _o2(self)\n"
       "        _K.do_POST = _p\n")
    open(p,'w').write(s.replace(a, a+w))
    print('post wired')

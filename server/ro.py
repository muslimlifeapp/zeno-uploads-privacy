p='xeno_api.py'
s=open(p).read()
i=s.find('\ntry:\n    import xeno_routes')
if i>0:
    s=s[:i]+'\n'
old='if __name__ == "__main__":\n    main()\n'
assert s.count(old)==1, s.count(old)
w=("try:\n    import xeno_routes as _R\n"
   "    _C = [v for k, v in list(globals().items()) if isinstance(v, type) and hasattr(v, 'do_GET')]\n"
   "    if _C:\n        _K = _C[-1]\n        _o = _K.do_GET\n"
   "        def _g(self):\n            from urllib.parse import urlparse\n            _u = urlparse(self.path)\n"
   "            if _u.path in ('/dl', '/job'):\n                return _R.handle(self, _u)\n            return _o(self)\n"
   "        _K.do_GET = _g\n        print('routes wired')\nexcept Exception as _e:\n    print('wire fail', _e)\n\n")
open(p,'w').write(s.replace(old, w+old))
print('reordered')

# -*- coding: utf-8 -*-
"""FIX26: test klienta AI bez pakietu requests."""
from __future__ import annotations
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))
from core.ai.ai_router import AIRouter
from core.ai.ollama_helper import get_ollama_models
from core.ai.openai_client import OpenAIClient


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass

    def _send(self, obj, status=200):
        raw=json.dumps(obj).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type','application/json; charset=utf-8')
        self.send_header('Content-Length',str(len(raw)))
        self.end_headers(); self.wfile.write(raw)

    def do_GET(self):
        if self.path == '/api/tags':
            return self._send({'models':[{'name':'llama3.2:latest'},{'name':'qwen2.5:7b'}]})
        return self._send({'error':'not found'},404)

    def do_POST(self):
        n=int(self.headers.get('Content-Length','0') or 0)
        data=json.loads(self.rfile.read(n) or b'{}')
        if self.path == '/api/generate':
            return self._send({'response':'LOCAL OK: '+data.get('prompt','')})
        if self.path == '/v1/chat/completions':
            return self._send({'choices':[{'message':{'content':'ONLINE OK'}}]})
        return self._send({'error':'not found'},404)


def main():
    srv=ThreadingHTTPServer(('127.0.0.1',0),Handler)
    th=threading.Thread(target=srv.serve_forever,daemon=True); th.start()
    host=f'http://127.0.0.1:{srv.server_address[1]}'
    try:
        models=get_ollama_models(host)
        assert models == ['llama3.2:latest','qwen2.5:7b'], models

        r=AIRouter({'ollama_url':host+'/api/generate','ollama_model':'llama3.2:latest','local_ai_mode':'ollama'}).send('test',provider='LOCAL')
        assert r.ok and 'LOCAL OK' in r.text, r

        # Patch endpoint only for local regression test.
        from core.ai import engine as oc
        old=oc.post_json
        def fake_post(url,payload,headers=None,timeout=90):
            return old(host+'/v1/chat/completions',payload,headers=headers,timeout=timeout)
        oc.post_json=fake_post
        try:
            o=OpenAIClient('dummy','gpt-5.4-mini').send('x')
            assert o.ok and o.text == 'ONLINE OK', o
        finally:
            oc.post_json=old
        print('FIX26 PASS - AI HTTP działa bez requests')
    finally:
        srv.shutdown(); srv.server_close()

if __name__=='__main__':
    main()

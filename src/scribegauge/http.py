"""Run the installed optical station over a small local HTTP interface."""
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
import json
from urllib.parse import urlsplit
from scribegauge.dispatch import CounterDesk
from scribegauge.journal import Refusal,fields,wire
from scribegauge.optical import Bench
from scribegauge.release import DutyDesk,Release
from scribegauge.signal import Auditor


class Station(BaseHTTPRequestHandler):
    def log_message(self,*_):
        pass

    def send_json(self,status,value):
        buf = (wire(value)+'\n').encode()
        self.send_response(status)
        self.send_header('Content-Type','application/json; charset=utf-8')
        self.send_header('Content-Length',str(len(buf)))
        self.end_headers()
        self.wfile.write(buf)

    def do_GET(self):
        route,*args = urlsplit(self.path).path.strip('/').split('/')
        root = self.server.root
        routes = {('healthz',0):lambda:{'status':'ready'},('audit',1):lambda:Auditor(root).audit(*args),
                  ('duty',1):lambda:DutyDesk(root).plan(*args),
                  ('station',1):lambda:CounterDesk(root).state(*args),('window',2):lambda:CounterDesk(root).window(*args),
                  ('receipt',2):lambda:CounterDesk(root).receipt(*args),('passport',1):lambda:Release(root).info(*args),
                  ('exposure',2):lambda:Bench(root).exposure(*args)}
        view = routes.get((route,len(args)))
        if view is None:
            self.send_json(404,{'error':'unknown station route'})
            return
        try:
            self.send_json(200,view())
        except Refusal as fault:
            self.send_json(422,{'error':str(fault)})

    def do_POST(self):
        route = urlsplit(self.path).path.strip('/')
        if route not in ('seal','gap','capture'):
            self.send_json(404,{'error':'unknown station action'})
            return
        try:
            length = int(self.headers.get('Content-Length',''))
            if not 0<length<=32768:
                raise Refusal('invalid request length')
            body = json.loads(self.rfile.read(length))
            if route=='capture':
                fields(body,'shift','ref','reading')
                answer = Bench(self.server.root).ingest(body['shift'],body['ref'],body['reading'])
            else:
                answer = CounterDesk(self.server.root).act(route,body)
            self.send_json(200,answer)
        except (ValueError,UnicodeError) as fault:
            self.send_json(422,{'error':str(fault)})


def server(room,listen='127.0.0.1',port=23342):
    listening = ThreadingHTTPServer((listen,port),Station)
    listening.root = room
    return listening


def serve(room,listen,port):
    with server(room,listen,port) as listening:
        print(wire({'port':listening.server_port}),flush=True)
        listening.serve_forever(poll_interval=.01)

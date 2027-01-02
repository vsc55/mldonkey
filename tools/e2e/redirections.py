"""HTTP: the Referer after a redirection, and the requests to trackers by a proxy of this host"""
import http.server, threading
from core import *

one_host()
core = Core('core', files={
    'donkey.ini': {'update_server_list_server': 'false'},
    'bittorrent.ini': {'dht_port': '0', 'use_trackers': 'true'}})
core.start()

class Moved(http.server.BaseHTTPRequestHandler):
    """/other goes to another host, and /same to this one"""
    got = []
    def do_GET(self):
        host = self.headers['Host'].split(':')[0]
        self.got.append((host, self.path, self.headers.get('Referer')))
        to = {'/other/a': 'http://%s:8098/end' % OTHER_IP, '/same/a': '/end'}.get(self.path)
        self.send_response(302 if to else 404)
        if to:
            self.send_header('Location', to)
        self.end_headers()
    do_HEAD = do_GET
    def log_message(self, *args):
        pass
ip('addr', 'add', OTHER_IP + '/32', 'dev', 'lo')
threading.Thread(target=http.server.ThreadingHTTPServer(('', 8098), Moved).serve_forever, daemon=True).start()
for path, host, referer in (('/same/a', IP, 'http://%s:8098/same/a' % IP), ('/other/a', OTHER_IP, 'http://%s:8098/' % IP)):
    Moved.got.clear()
    core.admin('dllink http://%s:8098%s' % (IP, path))
    check('a redirection of %s: the Referer' % path, until(lambda: (host, '/end', referer) in Moved.got, 25), Moved.got)

asked = []
class Proxy(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        asked.append(self.path)
        self.send_error(404)
    do_HEAD = do_GET
    def log_message(self, *args):
        pass
threading.Thread(target=http.server.ThreadingHTTPServer(('127.0.0.1', 8097), Proxy).serve_forever, daemon=True).start()
core.admin('set http_proxy_server 127.0.0.1', 'set http_proxy_port 8097')
for name, tracker in (('here.bin', 'http://127.0.0.1/here'), ('away.bin', 'http://192.0.2.1/away')):
    core.admin('startbt ' + torrent(core.path(name + '.torrent'), name, announce=tracker))
check('a proxy of this host gets the requests to the trackers', until(
    lambda: [a for a in asked if a.startswith('http://192.0.2.1/away?')], 15), asked)
check('but not to a tracker of this host', not [a for a in asked if '/here' in a], asked)
core.stop()
finish()

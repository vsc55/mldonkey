"""What can't be done without TLS: https addresses get no connection and a clear error, also after a
redirection, and a torrent with only https trackers gives a warning"""
import http.server, threading
from core import *

one_host()
PORT = 8443
arrived, asked = [], []
listener = socket.create_server((IP, PORT))
def accept():
    while True:
        c, _ = listener.accept()
        c.settimeout(2)
        try:
            arrived.append(c.recv(200))
        except OSError as e:
            arrived.append(e)
        c.close()
threading.Thread(target=accept, daemon=True).start()

class Site(http.server.BaseHTTPRequestHandler):
    """moves everything to https, and as a proxy it only takes note"""
    def do_GET(self):
        asked.append(self.path)
        self.send_response(404 if self.path.startswith('https:') else 308 if 'd.met' in self.path else 301)
        self.send_header('Location', 'https://%s:%d%s' % (IP, PORT, self.path))
        self.end_headers()
    do_HEAD = do_GET
    def log_message(self, *args):
        pass
threading.Thread(target=http.server.ThreadingHTTPServer((IP, 8099), Site).serve_forever, daemon=True).start()

core = Core('core', files={
    'donkey.ini': {'update_server_list_server': 'false'},
    'bittorrent.ini': {'dht_port': '0', 'use_trackers': 'true'}})
core.start()
HTTPS, HTTP = 'https://%s:%d' % (IP, PORT), 'http://%s:8099' % IP
REASON = 'https addresses are not supported'
downloads = lambda: re.findall(r'\[\w+ *(\d+) *\]', core.admin('vd'))

for command in ('dllink %s/a.torrent', 'startbt %s/a.torrent', 'http %s/a.iso', 'urladd server.met %s/server.met',
                'servers %s/server.met'):
    for site in HTTPS, 'https://%s' % IP:
        answer = core.admin(command % site)
        check('%s: says why not' % (command % site),
              REASON in answer or 'Unknown URL protocol [https]' in answer, answer)
check('no downloads are left', not downloads(), core.admin('vd'))
check('nor lists', 'https' not in core.admin('vwi'), core.admin('vwi'))

gui = core.gui('admin')
answers = gui.send(gui_message(8, string(HTTPS + '/a.torrent')), expect=60)
check('GUI: a refusal', [r[4] for r in refusals(answers) if REASON in r[4]], answers[-3:])
texts = [console(gui.send(gui_message(8, string(HTTP + '/a.torrent'))))]
def redirected():
    texts.append(console(gui.read(.3)))
    return 'redirects to https: ' + REASON in ''.join(texts)
check('GUI: the redirection of a link', until(redirected, 10, .1), texts)

for what, command in (('link', 'dllink %s/b.torrent'), ('torrent', 'startbt %s/c.torrent'),
                      ('list', 'urladd server.met %s/d.met')):
    before = core.log().count('redirects to')
    core.admin(command % HTTP)
    check('%s: a redirection is in the log' % what,
          until(lambda: core.log().count('redirects to') > before and REASON in core.log(), 10), core.log()[-600:])
check('and leaves no download', until(lambda: not downloads(), 5), core.admin('vd'))

def answer_to(name, trackers, **info):
    file = torrent(core.path(name + '.torrent'), name, announce=trackers[0],
                   **{'announce-list': [[t] for t in trackers]})
    if info:
        with open(file, 'rb') as f:
            t = bdecode(f.read())[0]
        t[b'info'].update((k.encode(), v) for k, v in info.items())
        with open(file, 'wb') as f:
            f.write(bencode(t))
    return core.admin('startbt ' + file)
WARNING = 'all its trackers are https'
answer = answer_to('only.bin', [HTTPS + '/announce', 'HTTPS://tracker.example/announce'])
check('only https trackers: a warning', WARNING in answer and 'DHT is off' in answer, answer)
texts = []
def in_gui():
    texts.append(console(gui.read(.3)))
    return re.search(r'\nWARNING: download \d+ \(only.bin\): ' + WARNING, ''.join(texts))
check('also in the GUIs', until(in_gui, 10, .1), texts)
check('and in the log', WARNING in core.log(), core.log()[-600:])
answer = answer_to('private.bin', [HTTPS + '/announce'], private=1)
check('a private torrent', WARNING in answer and 'It is private' in answer, answer)
answer = answer_to('other.bin', [HTTPS + '/announce', 'wss://tracker.example'])
check('https and other trackers', 'none of its trackers is http or udp' in answer, answer)
for name, trackers in (('one.bin', [HTTPS + '/announce', 'http://192.0.2.1/a']), ('udp.bin', ['udp://192.0.2.1:80'])):
    answer = answer_to(name, trackers)
    check('%s: a tracker that works, no warning' % name, 'loaded file' in answer and 'WARNING' not in answer, answer)
magnet = 'dllink magnet:?xt=urn:btih:%s&tr=%s'
answer = core.admin(magnet % ('a' * 40, HTTPS + '/announce'))
check('magnet link: the warning', WARNING in answer, answer)
answer = core.admin(magnet % ('b' * 40, 'http://192.0.2.1/a'))
check('and without https, nothing', 'Added link' in answer and 'WARNING' not in answer, answer)
num = downloads()[0]
answer = core.admin('tracker %s %s/other' % (num, HTTPS))
check('add an https tracker', 'only http and udp trackers are used' in answer, answer)
time.sleep(1)
answer = core.admin('vd ' + num)
check('vd: why the tracker is not used', '/other, disabled: https is not supported' in answer, answer)
core.admin('http %s/a.iso' % HTTP)
check('a download that is redirected: paused, with the reason in the log',
      until(lambda: re.search(r'Pausing file .*a.iso \(' + REASON, core.log()), 10), core.log()[-600:])
check('nothing went to the https address', not arrived, arrived)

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
    check('a redirection of %s: the Referer' % path, until(lambda: (host, '/end', referer) in Moved.got, 10), Moved.got)

asked.clear()
core.admin('set http_proxy_server ' + IP, 'set http_proxy_port 8099', 'dllink %s/p.torrent' % HTTPS)
check('a proxy still gets the https addresses', until(lambda: HTTPS + '/p.torrent' in asked, 10), asked)
threading.Thread(target=http.server.ThreadingHTTPServer(('127.0.0.1', 8097), Site).serve_forever, daemon=True).start()
asked.clear()
core.admin('set http_proxy_server 127.0.0.1', 'set http_proxy_port 8097')
for name, tracker in (('here.bin', 'http://127.0.0.1/here'), ('away.bin', 'http://192.0.2.1/away')):
    answer_to(name, [tracker])
check('a proxy of this host gets the requests to the trackers', until(
    lambda: [a for a in asked if a.startswith('http://192.0.2.1/away?')], 15), asked)
check('but not to a tracker of this host', not [a for a in asked if '/here' in a], asked)
core.stop()
finish()

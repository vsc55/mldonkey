"""FileTP: two downloads at the same time from the same web server. They arrive one after the
other, by the same connection if the server keeps it, and a cut one continues"""
import http.server, threading
from core import *

one_host()
SIZE = 3 << 20

class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        s = self.server
        data = s.data[self.path]
        # the core knows the size of the first file when it has asked for the second one, and
        # before the answer: then it can ask for the first one in the middle of that answer
        if self.command == 'HEAD':
            if self.path == list(s.data)[0]:
                until(lambda: s.asked, 15, .1)
            s.sizes.add(self.path)
        else:
            s.asked.append((self.path, self.headers.get('Range'), self.client_address[1]))
            if len(s.asked) == 1:
                until(lambda: len(s.sizes) == 2, 15, .1)
                time.sleep(.5)
        part = s.ranges and re.match(r'bytes=(\d+)-(\d+)$', self.headers.get('Range', ''))
        first, last = (int(part[1]), min(int(part[2]), SIZE - 1)) if part else (0, SIZE - 1)
        self.send_response(206 if part else 200)
        if part:
            self.send_header('Content-Range', 'bytes %d-%d/%d' % (first, last, SIZE))
        self.send_header('Content-Length', str(last + 1 - first))
        self.end_headers()
        if self.command == 'HEAD':
            return
        cut, s.cut = s.cut, False
        try:
            for i in range(first, last + 1, 65536):
                if cut and i >= SIZE // 2:
                    self.close_connection = True
                    return
                self.wfile.write(data[i:min(i + 65536, last + 1)])
                time.sleep(.01)
                if i + 65536 <= last:
                    try:
                        if self.connection.recv(1, socket.MSG_PEEK | socket.MSG_DONTWAIT):
                            s.early.append((self.path, i))
                    except BlockingIOError:
                        pass
        except OSError as e:
            s.broken.append((self.path, i, e))

    do_HEAD = do_GET

    def log_message(self, *args):
        pass

class Server(http.server.ThreadingHTTPServer):
    """keep: the connection stays open after an answer. ranges: it can send a part of a file.
    cut: the first answer ends in the middle"""
    daemon_threads = True

    def __init__(self, port, keep, ranges, cut=False):
        self.ranges, self.cut = ranges, cut
        self.data = {'/%d-%s.bin' % (port, n): os.urandom(SIZE) for n in ('one', 'two')}
        self.asked, self.early, self.broken, self.sizes = [], [], [], set()
        super().__init__((IP, port), type('H', (Handler,), {
            'protocol_version': 'HTTP/1.1' if keep else 'HTTP/1.0'}))
        threading.Thread(target=self.serve_forever, daemon=True).start()

def download(core, servers):
    start = time.monotonic()
    core.admin(*['http http://%s:%d%s' % (IP, s.server_port, name) for s in servers.values() for name in s.data])

    def arrived(s, name):
        try:
            with open(core.path('incoming/files' + name), 'rb') as f:
                return f.read() == s.data[name]
        except OSError:
            return False

    end = time.monotonic() + 90
    for what, s in servers.items():
        for name in s.data:
            check('%s: %s arrives' % (what, name),
                  until(lambda: arrived(s, name), max(1, end - time.monotonic()), .2), s.asked)
        print('     %s: %.0f s' % (what, time.monotonic() - start))
        check('%s: no request in the middle of an answer' % what, not s.early, s.early)
        check('%s: the core reads the answers until the end' % what, not s.broken, s.broken)

core = Core('core', auto_commit='true').start()
whole = {'ranges': Server(8001, False, True), 'no ranges': Server(8002, False, False),
         'connection kept': Server(8003, True, True)}
cut = {'ranges, cut': Server(8004, False, True, True), 'no ranges, cut': Server(8005, False, False, True)}
download(core, dict(whole, **cut))
for what, s in whole.items():
    check('%s: each file is asked once' % what, len(s.asked) == 2, s.asked)
kept = whole['connection kept'].asked
check('connection kept: only one connection', len({port for _, _, port in kept}) == 1, kept)
for what, s in cut.items():
    check('%s: the core asks only for the rest' % what, len(s.asked) == 3
          and sum(not r.startswith('bytes=0-') for _, r, _ in s.asked) == 1, s.asked)
core.stop()

core = Core('chunks', auto_commit='true', files={'fileTP.ini': {'chunk_size': '1048576'}}).start()
chunks = {'chunks, connection kept': Server(8006, True, True), 'chunks': Server(8007, False, True)}
download(core, chunks)
for what, s in chunks.items():
    check('%s: it asks for each chunk' % what, len(s.asked) == 6, s.asked)
core.stop()
finish()

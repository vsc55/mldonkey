"""A torrent that is finished and shared is sent again, in all the ways: nothing starts, and the user knows why."""
import http.server, threading
from core import *

one_host()
core = Core('core', files={'bittorrent.ini': {'dht_port': '0'}})
data = b'z' * 1000
with open(core.path('incoming/files/done.bin'), 'wb') as f:
    f.write(data)
os.makedirs(core.path('torrents/seeded'))
done = torrent(core.path('torrents/seeded/done.bin.torrent'), 'done.bin', data=data)
with open(done, 'rb') as f:
    raw = f.read()
info_hash = hashlib.sha1(bencode(bdecode(raw)[0][b'info'])).hexdigest()
copy = core.path('copy.torrent')
with open(copy, 'wb') as f:
    f.write(raw)

class Site(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header('Content-Type', 'application/x-bittorrent')
        self.send_header('Content-Length', str(len(raw)))
        self.end_headers()
        if self.command == 'GET':
            self.wfile.write(raw)
    do_HEAD = do_GET
    def log_message(self, *args):
        pass
threading.Thread(target=http.server.ThreadingHTTPServer((IP, 8099), Site).serve_forever, daemon=True).start()

core.start()
network = int(re.search(r'(\d+)\s*[^\n]*BitTorrent', core.admin('networks')).group(1))
core.admin('reshare_torrents')
TEXT = 'Torrent done.bin is already downloaded, and this core shares it'
downloads = lambda: re.findall(r'\[\w+ *(\d+) *\]', core.admin('vd'))
def left():
    """what a torrent that was not started must not leave"""
    return downloads() + os.listdir(core.path('torrents/downloads'))

def send(gui, torrent):
    return gui.send(gui_message(63, int32(network), struct.pack('<H', len(torrent) + 2) + b'\0\0' + torrent), expect=19)
MAGNET = 'magnet:?xt=urn:btih:%s&dn=done.bin' % info_hash

for version in 42, 44:
    gui = core.gui('admin', version)
    for time_ in 'first', 'second':
        messages = send(gui, raw)
        check('GUI %d, %s time' % (version, time_), 'Failure: ' + TEXT in console(messages) and 'started' not in console(messages)
              and refusals(messages) == ([(63, 0, -1, '', TEXT)] if version == 44 else []), messages)
    messages = gui.send(gui_message(8, string(MAGNET)), expect=19)
    check('GUI %d: magnet link' % version, 'Failure: ' + TEXT in console(messages)
          and refusals(messages) == ([(8, 0, -1, '', TEXT)] if version == 44 else []), messages)
    check('GUI %d: nothing is left' % version, not left(), left())
for command in 'dllink ' + copy, 'startbt ' + copy, 'dllink ' + MAGNET, 'startbt ' + copy:
    answer = core.admin(command)
    check(command.split(':')[0], TEXT in answer and 'loaded file' not in answer and 'Added link' not in answer, answer)
    check('nothing is left', not left(), left())
gui.read()
texts = [console(gui.send(gui_message(8, string('http://%s:8099/again.torrent' % IP))))]
def told():
    texts.append(console(gui.read(.3)))
    return re.search(r'WARNING: download \d+ \(again.torrent\): ' + TEXT, ''.join(texts))
check('from a web site', until(told, 10, .1), texts)
check('nothing is left', until(lambda: not left(), 5), left())
check('its file is still shared', 'done.bin' in core.admin('upstats'), core.admin('upstats'))

with open(torrent(core.path('new.torrent'), 'new.bin', data=b'n' * 1000), 'rb') as f:
    new = f.read()
messages = send(gui, new)
check('a new one starts', 'Info: Torrent new.bin started' in console(messages) and len(downloads()) == 1, messages)
messages = send(gui, new)
check('and only once', 'Torrent new.bin is already in download queue' in console(messages) and len(downloads()) == 1, messages)
gui.sock.close()
core.stop()
finish()

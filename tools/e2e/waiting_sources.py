"""BitTorrent: the sources that don't fit in the limit of connections are tried later, when there is room"""
import hashlib, http.server, socket, threading
from core import *

one_host()
TRACKER, PORT = 7100, 7101
LIMIT = 50                  # the core does not accept less
# one address for each client: the core takes one port of each address
SOURCES = ['10.99.0.%d' % n for n in range(11, 81)]
info = {'name': 'waiting.bin', 'piece length': 1 << 18, 'length': 40 << 18, 'pieces': os.urandom(20 * 40)}
info_hash = hashlib.sha1(bencode(info)).digest()

connected = {}          # address: the connection of the core, it stays open
def listen(address):
    server = socket.create_server((address, PORT))
    def accept():
        while True:
            sock = server.accept()[0]
            sock.sendall(b'\x13BitTorrent protocol' + bytes(8) + info_hash + b'-XX0001-' + os.urandom(12))
            connected[address] = sock
    threading.Thread(target=accept, daemon=True).start()
for a in SOURCES:
    ip('addr', 'add', a + '/32', 'dev', 'lo')
    listen(a)

asked = []
class Tracker(http.server.BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass
    def do_GET(self):
        asked.append(self.path)
        answer = bencode({'interval': 1800, 'peers': compact_peers([(a, PORT) for a in SOURCES])})
        self.send_response(200)
        self.send_header('Content-Length', str(len(answer)))
        self.end_headers()
        self.wfile.write(answer)
threading.Thread(target=http.server.ThreadingHTTPServer((IP, TRACKER), Tracker).serve_forever, daemon=True).start()

core = Core('core', files={'bittorrent.ini': {'dht_port': '0', 'client_port': '6882'}}).start()
with open(core.path('waiting.torrent'), 'wb') as f:
    f.write(bencode({'announce': 'http://%s:%d/announce' % (IP, TRACKER), 'info': info}))
core.admin('set max_opened_connections %d' % LIMIT, 'set max_connections_per_second 40',
           'startbt ' + core.path('waiting.torrent'))
check('the core connects with some sources', until(lambda: connected, 20), core.log()[-500:])
time.sleep(5)
first = len(connected)
check('not with more than the limit', 0 < first <= LIMIT, first)
core.admin('set max_opened_connections 100')
check('with room, it connects with the others', until(lambda: len(connected) == len(SOURCES), 75), len(connected))
check('the tracker was asked only once', len(asked) == 1, asked)
core.stop()
finish()

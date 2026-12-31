"""BitTorrent: the start of a connection, and uploads to clients that read slowly"""
import glob, hashlib, http.server, os, re, socket, struct, sys, threading, time
from core import *

one_host()
SIZE, PART = 8000000, 16384
core = Core('core', files={'bittorrent.ini': {'enable_dht': 'false', 'client_port': '6882'}})
data = os.urandom(SIZE)
with open(core.path('incoming/files/slow.bin'), 'wb') as f:
    f.write(data)
core.start()
core.admin('compute_torrent incoming/files/slow.bin')
seeded = until(lambda: glob.glob(core.path('torrents/seeded/*slow*.torrent')), 20)
check('the torrent is there', bool(seeded), core.log()[-300:])
with open(seeded[0], 'rb') as f:
    info = bdecode(f.read())[0][b'info']
info_hash, piece_size = hashlib.sha1(bencode(info)).digest(), info[b'piece length']

def receive(sock, n):
    parts = b''
    while len(parts) < n:
        more = sock.recv(n - len(parts))
        if not more:
            raise EOFError('connection closed')
        parts += more
    return parts

def start(*parts):
    """what the core answers in 5 seconds, b'' if it closes the connection"""
    with socket.create_connection((IP, 6882), 5) as sock:
        try:
            for p in parts:
                sock.sendall(p)
                time.sleep(.3)
            return sock.recv(68)
        except socket.timeout:
            return 'nothing'
        except OSError:
            return b''
HANDSHAKE = b'\x13BitTorrent protocol' + bytes(8) + info_hash + b'-XX0003-' + bytes(12)
# the first byte was taken as a length
for first in 0, 0x13, 0xff:
    answer = start(bytes([first]) + os.urandom(100))
    check('an encrypted start, 0x%02x, is closed at once' % first, answer == b'', answer)
for parts in [HANDSHAKE], [HANDSHAKE[:1], HANDSHAKE[1:]], [HANDSHAKE[:30], HANDSHAKE[30:48], HANDSHAKE[48:]]:
    answer = start(*parts)
    check('a handshake in %d parts is answered' % len(parts), answer[:20] == HANDSHAKE[:20], answer)

# clients that close a connection of the core at once, the first time or always
TRACKER, FIRST, ALWAYS = 7100, 7101, 7102
connections = {FIRST: [], ALWAYS: []}
def listen(port):
    server = socket.create_server((IP, port))
    while True:
        sock = server.accept()[0]
        connections[port].append(time.monotonic())
        if port == FIRST and len(connections[port]) > 1:
            open_connections.append(sock)
        else:
            sock.close()
open_connections = []
class Tracker(http.server.BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass
    def do_GET(self):
        answer = bencode({'interval': 600, 'peers': compact_peers([(IP, FIRST), (IP, ALWAYS)])})
        self.send_response(200)
        self.send_header('Content-Length', str(len(answer)))
        self.end_headers()
        self.wfile.write(answer)
for port in FIRST, ALWAYS:
    threading.Thread(target=listen, args=(port,), daemon=True).start()
threading.Thread(target=http.server.ThreadingHTTPServer((IP, TRACKER), Tracker).serve_forever,
                 daemon=True).start()
core.admin('startbt ' + torrent(core.path('again.torrent'), 'again.bin',
                                'http://%s:%d/announce' % (IP, TRACKER)))
check('it connects to the clients of the tracker', until(lambda: all(connections.values()), 20), connections)

results = {}
def download(name, wait):
    """ask for everything, and wait before reading the answers"""
    try:
        sock = socket.socket()
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 65536)
        sock.settimeout(60)
        sock.connect((IP, 6882))
        sock.sendall(b'\x13BitTorrent protocol' + bytes(8) + info_hash +
                     b'-XX0003-' + os.urandom(12) + struct.pack('>IB', 1, 2))   # interested
        receive(sock, 68)
        def message():
            while True:
                m = receive(sock, struct.unpack('>I', receive(sock, 4))[0])
                if m:
                    return m
        while message()[0] != 1:        # unchoke
            pass
        wanted = {}
        for pos in range(0, SIZE, PART):
            size = min(PART, SIZE - pos)
            wanted[pos] = size
            sock.sendall(struct.pack('>IBIII', 13, 6, pos // piece_size, pos % piece_size, size))
        time.sleep(wait)
        start = time.monotonic()
        while wanted:
            m = message()
            if m[0] == 7:
                piece, begin = struct.unpack('>II', m[1:9])
                pos = piece * piece_size + begin
                if wanted.pop(pos) != len(m) - 9 or m[9:] != data[pos:pos + len(m) - 9]:
                    raise ValueError('wrong data at %d' % pos)
        results[name] = 'ok', start, time.monotonic()
    except Exception as e:
        results[name] = repr(e), 0, time.monotonic()

threads = [threading.Thread(target=download, args=a) for a in
           [('slow', 12), ('another slow', 12), ('fast', 0)]]
for t in threads:
    t.start()
for t in threads:
    t.join()
for name in results:
    check('%s client: everything arrives' % name, results[name][0] == 'ok', results)
check('the slow ones do not stop the fast one', results['fast'][2] < results['slow'][1], results)
check('no buffer overflow', 'OVERFLOW' not in core.log(), re.findall('.*OVERFLOW.*', core.log())[:3])
def after(port):
    return [round(t - connections[port][0]) for t in connections[port][1:]]
check('closed the first time: it tries again some seconds later', len(after(FIRST)) == 1
      and 4 <= after(FIRST)[0] <= 8, after(FIRST))
check('and only once', len(after(ALWAYS)) == 1, after(ALWAYS))
core.stop()
finish()

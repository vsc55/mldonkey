"""The torrent of a magnet link: one client sends false data, and the other the good one"""
import hashlib, http.server, os, re, socket, struct, threading, time
from core import *

one_host()
TRACKER, FALSE, GOOD = 7100, 7101, 7102
PIECE = 16384
info = bencode({'name': 'magnet-ok.bin', 'piece length': PIECE, 'length': PIECE * 1000,
                'pieces': os.urandom(20 * 1000)})
info_hash = hashlib.sha1(info).digest()
asked = {FALSE: [], GOOD: []}

def receive(sock, n):
    data = b''
    while len(data) < n:
        d = sock.recv(n - len(data))
        if not d:
            raise EOFError
        data += d
    return data

def client(sock, port):
    def extended(n, payload):
        sock.sendall(struct.pack('>IBB', len(payload) + 2, 20, n) + payload)
    try:
        receive(sock, 68)
        # the false one is always the first
        time.sleep(.3 if port == GOOD else 0)
        sock.sendall(b'\x13BitTorrent protocol\0\0\0\0\0\x10\0\0' + info_hash +
                     b'-XX0001-' + os.urandom(12))
        extended(0, bencode({'m': {'ut_metadata': 3}, 'metadata_size': len(info)}))
        while True:
            n = struct.unpack('>I', receive(sock, 4))[0]
            message = receive(sock, n)
            if message[:2] == b'\x14\x03':
                piece = int(re.search(rb'piecei(\d+)e', message).group(1))
                asked[port].append(piece)
                data = info[piece * PIECE:(piece + 1) * PIECE]
                if port == FALSE:
                    data = os.urandom(len(data))
                extended(1, bencode({'msg_type': 1, 'piece': piece,
                                     'total_size': len(info)}) + data)
    except (EOFError, OSError):
        pass

def listen(port):
    server = socket.create_server((IP, port))
    while True:
        threading.Thread(target=client, args=(server.accept()[0], port), daemon=True).start()

class Tracker(http.server.BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass
    def do_GET(self):
        answer = bencode({'interval': 30, 'min interval': 30,
                          'peers': compact_peers([(IP, FALSE), (IP, GOOD)])})
        self.send_response(200)
        self.send_header('Content-Length', str(len(answer)))
        self.end_headers()
        self.wfile.write(answer)

for port in FALSE, GOOD:
    threading.Thread(target=listen, args=(port,), daemon=True).start()
threading.Thread(target=http.server.ThreadingHTTPServer((IP, TRACKER), Tracker).serve_forever,
                 daemon=True).start()

core = Core('core', files={'bittorrent.ini': {'enable_dht': 'false',
                                              'min_tracker_reask_interval': '30'}}).start()
core.admin('dllink magnet:?xt=urn:btih:%s&dn=wrong-name&tr=http://%s:%d/announce'
           % (info_hash.hex(), IP, TRACKER))
found = until(lambda: 'magnet-ok.bin' in core.admin('vd'), 120, 2)
check('the torrent arrives', found, (asked, core.log()[-300:]))
check('the false client was asked too', asked[FALSE], asked)
check('its data is refused', 'does not match the info hash' in core.log(), core.log()[-600:])
core.stop()
finish()

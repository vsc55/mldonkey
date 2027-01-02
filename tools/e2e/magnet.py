"""The torrent of a magnet link: one client sends false data, and the other the good one.
Then this core gives it to others"""
import hashlib, http.server, os, re, socket, struct, threading, time
from core import *

one_host()
TRACKER, FALSE, GOOD = 7100, 7101, 7102
PIECE = 16384
info = bencode({'name': 'magnet-ok.bin', 'piece length': PIECE, 'length': PIECE * 1000,
                'pieces': os.urandom(20 * 1000)})
info_hash = hashlib.sha1(info).digest()
asked = {FALSE: [], GOOD: []}
connections = {FALSE: [], GOOD: []}      # [start, end]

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
    times = [time.monotonic(), None]
    connections[port].append(times)
    try:
        receive(sock, 68)
        if port == GOOD:
            # the false one is always the first: it gives the last piece before
            until(lambda: (len(info) - 1) // PIECE in asked[FALSE], 20, .05)
            time.sleep(.3)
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
    times[1] = time.monotonic()

def listen(port):
    server = socket.create_server((IP, port))
    while True:
        threading.Thread(target=client, args=(server.accept()[0], port), daemon=True).start()

class Tracker(http.server.BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass
    peers = [(IP, FALSE), (IP, GOOD)]
    def do_GET(self):
        answer = bencode({'interval': 30, 'min interval': 30, 'peers': compact_peers(Tracker.peers)})
        self.send_response(200)
        self.send_header('Content-Length', str(len(answer)))
        self.end_headers()
        self.wfile.write(answer)

for port in FALSE, GOOD:
    threading.Thread(target=listen, args=(port,), daemon=True).start()
threading.Thread(target=http.server.ThreadingHTTPServer((IP, TRACKER), Tracker).serve_forever,
                 daemon=True).start()

core = Core('core', files={'bittorrent.ini': {'dht_port': '0', 'client_port': '6882',
                                              'min_tracker_reask_interval': '30'}}).start()
# of a user who is not an admin
core.admin('groupadd g false', 'useradd ann pw g')
core.passwords['ann'] = 'pw'
LINK = 'dllink magnet:?xt=urn:btih:%s&dn=wrong-name&tr=http://%s:%d/announce' % (info_hash.hex(), IP, TRACKER)
core.telnet('ann', LINK)
found = until(lambda: 'magnet-ok.bin' in core.admin('vd'), 120, 2)
check('the torrent arrives', found, (asked, core.log()[-300:]))
check('it is of the user of the link', re.search(r' ann +g +magnet-ok\.bin', core.admin('vd')), core.admin('vd'))
number = int(re.search(r'\[\w+ *(\d+) *\][^\n]*magnet-ok', core.admin('vd')).group(1)) if found else 0
messages = core.gui('ann', 46).send(gui_message(85, struct.pack('<h', 0), int32(number)), expect=69)
answer = Fields(next((d for op, d in messages if op == 69), struct.pack('<hih', 0, 0, -1)))
fields = [answer.number('h'), answer.number('i'), answer.number('h')]
check('a GUI can save it', fields == [0, number, 0] and answer.number('b') == 0 and answer.text().endswith('.torrent')
      and answer.number('i') == len(answer.rest()) and bencode(bdecode(answer.rest())[0][b'info']) == info,
      (fields, answer.data[:200]))
check('the false client was asked too', asked[FALSE], asked)
check('its data is refused', 'does not match the info hash' in core.log(), core.log()[-600:])
until(lambda: len(connections[GOOD]) > 1, 20)
again = connections[GOOD][1][0] - connections[GOOD][0][1] if len(connections[GOOD]) > 1 else 0
# a client that still has the other connection refuses this one
check('some seconds later it connects again to the good one', 3 < again < 10, connections)
check('with the tracker of the link', 'http://%s:%d/announce' % (IP, TRACKER) in
      open(core.path('bittorrent.ini')).read() or
      '%s:%d' % (IP, TRACKER) in core.admin('vd %s' % re.search(
          r'\[\w+ *(\d+) *\]', [l for l in core.admin('vd').splitlines()
                                  if 'magnet-ok' in l][0]).group(1)), core.admin('vd'))

class Peer:
    """a client that connects to the core, and asks for the torrent"""
    def __init__(self, hash):
        self.sock = socket.create_connection((IP, 6882), 5)
        self.sock.sendall(b'\x13BitTorrent protocol\0\0\0\0\0\x10\0\0' + hash +
                          b'-XX0002-' + os.urandom(12))
        receive(self.sock, 68)
        self.handshake = self.extended()
    def extended(self):
        """the next extended message: the number, and its data"""
        while True:
            message = receive(self.sock, struct.unpack('>I', receive(self.sock, 4))[0])
            if message[:1] == b'\x14':
                return message[1], message[2:]
    def send(self, n, payload):
        self.sock.sendall(struct.pack('>IBB', len(payload) + 2, 20, n) + payload)
    def ask(self, piece):
        self.send(1, bencode({'msg_type': 0, 'piece': piece}))
        n, data = self.extended()
        return n, int(re.search(rb'8:msg_typei(\d)e', data).group(1)), data

print('--- as the one that has the torrent')
peer = Peer(info_hash)
check('it says that it has the torrent', peer.handshake[0] == 0
      and b'13:metadata_sizei%de' % len(info) in peer.handshake[1], peer.handshake)
peer.send(0, b'not a dictionary')
peer.send(0, bencode({'m': {'ut_metadata': 7}}))
a, b = peer.ask(0), peer.ask(1)
check('the torrent is the good one', a[2][-PIECE:] + b[2][-(len(info) - PIECE):] == info
      and (a[:2], b[:2]) == ((7, 1), (7, 1)), (a, b))
check('after the end: refused', [peer.ask(n)[:2] for n in (2, -1, 2 ** 60)] == [(7, 2)] * 3)
answers = [peer.ask(n % 2)[1] for n in range(6)]
check('twice in each connection', answers == [1, 1, 2, 2, 2, 2], answers)
peer = Peer(info_hash)
peer.send(0, bencode({'m': {'ut_metadata': 3}}))
check('again in another one', peer.ask(1)[:2] == (3, 1))
def empty_message():
    """Transmission 4.0 needs it to read what arrived with the handshake"""
    try:
        while True:
            size = struct.unpack('>I', receive(peer.sock, 4))[0]
            if size == 0:
                return True
            receive(peer.sock, size)
    except OSError:
        return False
peer.sock.settimeout(6)
check('an empty message after the first ones', empty_message())

private = {'name': 'private.bin', 'piece length': PIECE, 'length': PIECE, 'pieces': os.urandom(20),
           'private': 1}
with open(core.path('private.torrent'), 'wb') as f:
    f.write(bencode({'announce': 'http://%s:%d/announce' % (IP, TRACKER), 'info': private}))
core.admin('startbt ' + core.path('private.torrent'))
check('a private torrent', until(lambda: 'private.bin' in core.admin('vd'), 10), core.admin('vd'))
peer = Peer(hashlib.sha1(bencode(private)).digest())
check('it does not say that it has it', b'metadata' not in peer.handshake[1], peer.handshake)
peer.send(0, bencode({'m': {'ut_metadata': 3}}))
check('it does not give it', peer.ask(0)[:2] == (3, 2))
core.stop()

print('--- a restart before the torrent arrives')
Tracker.peers = []
core = Core('restart', files={'bittorrent.ini': {'dht_port': '0', 'client_port': '6882',
                                                 'min_tracker_reask_interval': '30'}}).start()
core.admin(LINK)
def torrent_of_1():
    """the result of the message 69 for the first download"""
    messages = core.gui('admin', 46).send(gui_message(85, struct.pack('<h', 0), int32(1)), expect=69)
    return [struct.unpack('<hih', d[:8])[2] for op, d in messages if op == 69]
check('it has no torrent', torrent_of_1() == [2], torrent_of_1())
core.stop()
core.start()
check('after a restart it has no torrent yet', torrent_of_1() == [2], torrent_of_1())
core.stop()
# what an older core saved after its first restart
with open(core.path('files.ini')) as f:
    saved = f.read()
old = re.sub(r'file_torrent_name = ""', 'file_torrent_name = "torrents/downloads/x.torrent"', saved)
check('the list is the one of an older core', old != saved, saved[-1500:])
with open(core.path('files.ini'), 'w') as f:
    f.write(old)
Tracker.peers = [(IP, GOOD)]
core.start()
check('it asks for the torrent again, and gets it', until(lambda: 'magnet-ok.bin' in core.admin('vd'), 60), core.admin('vd'))
check('only once', len(re.findall(r'^\[B', core.admin('vd'), re.M)) == 1, core.admin('vd'))
core.stop()

print('--- a small buffer, and a client that asks for everything and reads later')
core = Core('small_buffer', client_buffer_size='50000',
            files={'bittorrent.ini': {'dht_port': '0', 'client_port': '6882'}}).start()
big = {'name': 'big.bin', 'piece length': PIECE, 'length': PIECE * 400000, 'pieces': os.urandom(20 * 400000)}
with open(core.path('big.torrent'), 'wb') as f:
    f.write(bencode({'announce': 'http://192.0.2.1/a', 'info': big}))
core.admin('startbt ' + core.path('big.torrent'))
check('the torrent is there', until(lambda: 'big.bin' in core.admin('vd'), 20), core.admin('vd'))
peer = Peer(hashlib.sha1(bencode(big)).digest())
peer.send(0, bencode({'m': {'ut_metadata': 3}}))
pieces = (len(bencode(big)) - 1) // PIECE + 1
for n in range(pieces):
    peer.send(1, bencode({'msg_type': 0, 'piece': n}))
time.sleep(3)
sent, closed = [], False
peer.sock.settimeout(3)
try:
    while True:
        sent.append(int(re.search(rb'8:msg_typei(\d)e', peer.extended()[1]).group(1)))
except socket.timeout:
    pass
except (EOFError, OSError) as e:
    closed = repr(e)
check('the connection stays', not closed, (closed, len(sent)))
check('it gets some pieces', 1 in sent, sent)
check('and the log has no overflow', 'OVERFLOW' not in core.log(), core.log()[-600:])
peer.sock.settimeout(20)
check('later it gets another one', peer.ask(pieces - 1)[:2] == (3, 1))
core.stop()

print('--- a torrent that can not start')
core = Core('same_name', files={'bittorrent.ini': {'dht_port': '0', 'client_port': '6882'}})
os.makedirs(core.path('torrents/downloads'))
open(core.path('torrents/downloads/magnet-ok.bin.torrent'), 'w').close()
core.start()
core.admin('groupadd g false', 'useradd ann pw g')
core.passwords['ann'] = 'pw'
gui = core.gui('ann')
core.telnet('ann', LINK)
text = "can't start the torrent of the magnet link: a torrent with this name is already in the download queue"
got = []
def told():
    got.extend(gui.read(.1))
    return text in console(got)
check('the user knows why', until(told, 120), (console(got), core.log()[-800:]))
check('the log too', text in core.log(), core.log()[-800:])
core.stop()
finish()

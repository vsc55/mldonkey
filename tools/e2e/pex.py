"""BitTorrent: the exchange of peers (PEX) with simulated clients. The tracker knows only one of them"""
import hashlib, http.server, socket, struct, threading, urllib.parse
from core import *

one_host()
TRACKER, PORT = 7100, 7101
# one address for each client: the core takes one port of each address
KNOWN, FROM_PEX, TOO_EARLY, COMES, PRIVATE, NOT_IN_PRIVATE, SENDER, NEXT, AGAIN, LOW = [
    '10.99.0.%d' % n for n in range(11, 21)]
LATE_PORT = 7106            # where the one that comes accepts connections
for a in KNOWN, FROM_PEX, TOO_EARLY, COMES, PRIVATE, NOT_IN_PRIVATE, SENDER, NEXT, AGAIN, LOW:
    ip('addr', 'add', a + '/32', 'dev', 'lo')

def torrent_file(name, **fields):
    info = dict({'name': name, 'piece length': 1 << 18, 'length': 40 << 18, 'pieces': os.urandom(20 * 40)}, **fields)
    return hashlib.sha1(bencode(info)).digest(), bencode({
        'announce': 'http://%s:%d/announce' % (IP, TRACKER), 'info': info})
public, public_torrent = torrent_file('public.bin')
private, private_torrent = torrent_file('private.bin', private=1)

def receive(sock, n):
    data = b''
    while len(data) < n:
        d = sock.recv(n - len(data))
        if not d:
            raise EOFError
        data += d
    return data

def peers(compact):
    return {(socket.inet_ntoa(compact[i:i + 4]), struct.unpack('>H', compact[i + 4:i + 6])[0])
            for i in range(0, len(compact), 6)}

class Client:
    """a connection with the core, in any direction"""
    def __init__(self, sock, torrent, send=(), listen=None, first=False):
        self.sock, self.closed = sock, False
        self.handshake, self.messages = None, []    # the messages of peers: time, dictionary
        hello = b'\x13BitTorrent protocol\0\0\0\0\0\x10\0\0' + torrent + b'-XX0001-' + os.urandom(12)
        if first:
            sock.sendall(hello)
        receive(sock, 68)
        if not first:
            sock.sendall(hello)
        self.extended(0, bencode(dict({'m': {'ut_pex': 9}}, **({'p': listen} if listen else {}))))
        threading.Thread(target=self.read, args=(send,), daemon=True).start()

    def extended(self, n, payload):
        self.sock.sendall(struct.pack('>IBB', len(payload) + 2, 20, n) + payload)

    def read(self, send):
        try:
            while True:
                message = receive(self.sock, struct.unpack('>I', receive(self.sock, 4))[0])
                if message[:2] == b'\x14\0':
                    self.handshake = bdecode(message[2:])[0]
                    for p in send:
                        self.extended(2, p)
                elif message[:2] == b'\x14\x09':
                    self.messages.append((time.monotonic(), bdecode(message[2:])[0]))
                elif not message:
                    self.sock.sendall(bytes(4))
        except (EOFError, OSError):
            self.closed = True

def pex(*added):
    return bencode({'added': compact_peers(added), 'added.f': bytes(len(added)), 'dropped': b''})

clients = {}            # (address, port): the connections of the core
def listen(address, port, torrent, send=()):
    server = socket.create_server((address, port))
    clients[address, port] = []
    def accept():
        while True:
            sock = server.accept()[0]
            clients[address, port].append(None)
            try:
                clients[address, port][-1] = Client(sock, torrent, send)
            except (EOFError, OSError):
                pass
    threading.Thread(target=accept, daemon=True).start()

listen(FROM_PEX, PORT, public)
listen(FROM_PEX, PORT + 1, public)
listen('127.0.0.1', PORT, public)
listen(TOO_EARLY, PORT, public)
listen(NEXT, PORT, public)
listen(AGAIN, PORT, public)
listen(LOW, 80, public)
listen(NOT_IN_PRIVATE, PORT, private)
listen(KNOWN, PORT, public, [pex((FROM_PEX, PORT), (FROM_PEX, PORT + 1), ('127.0.0.1', PORT), (LOW, 80)), pex((TOO_EARLY, PORT))])
listen(PRIVATE, PORT, private, [pex((NOT_IN_PRIVATE, PORT))])

class Tracker(http.server.BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass
    def do_GET(self):
        query = urllib.parse.parse_qs(self.path.split('?')[1], encoding='latin-1')
        known = KNOWN if query['info_hash'][0].encode('latin-1') == public else PRIVATE
        answer = bencode({'interval': 1800, 'peers': compact_peers([(known, PORT)])})
        self.send_response(200)
        self.send_header('Content-Length', str(len(answer)))
        self.end_headers()
        self.wfile.write(answer)
threading.Thread(target=http.server.ThreadingHTTPServer((IP, TRACKER), Tracker).serve_forever, daemon=True).start()

core = Core('core', files={'bittorrent.ini': {'dht_port': '0', 'client_port': '6882'}}).start()
for name, data in ('public', public_torrent), ('private', private_torrent):
    with open(core.path(name + '.torrent'), 'wb') as f:
        f.write(data)

def connected(address, port=PORT, seconds=30):
    return until(lambda: clients[address, port] and clients[address, port][-1]
                 and clients[address, port][-1].handshake and clients[address, port][-1], seconds, .1)
def come(torrent, address=COMES, listen=LATE_PORT, send=()):
    sock = socket.create_connection((IP, 6882), 10, (address, 0))
    sock.settimeout(None)
    c = Client(sock, torrent, send, listen=listen, first=True)
    until(lambda: c.handshake, 10, .1)
    return c

core.admin('startbt %s' % core.path('public.torrent'), 'startbt %s' % core.path('private.torrent'))
known = connected(KNOWN)
if not check('the core connects with the client of the tracker', known, core.log()[-500:]):
    sys.exit(finish())
check('its handshake has the exchange of peers and its port',
      known.handshake[b'm'].get(b'ut_pex') == 2 and known.handshake.get(b'p') == 6882, known.handshake)
comes = come(public)
found = connected(FROM_PEX)
check('the core connects with the one that the first one sends', found, core.log()[-500:])

def news(client, n, seconds):
    until(lambda: len(client.messages) > n, seconds, .1)
    if len(client.messages) <= n:
        return None, {}, set()
    t, d = client.messages[n]
    added = d[b'added']
    return t, dict(zip([(socket.inet_ntoa(added[i:i + 4]), struct.unpack('>H', added[i + 4:i + 6])[0])
                        for i in range(0, len(added), 6)], d[b'added.f'])), peers(d[b'dropped'])
if found:
    # the one that comes accepts connections in the port that it says, not in the one of this connection
    first, added, dropped = news(found, 0, 20)
    check('it gets the others, and not itself', added == {(KNOWN, PORT): 0x10, (COMES, LATE_PORT): 0}
          and not dropped, (added, dropped))
    comes.sock.shutdown(socket.SHUT_RDWR)
check('only one port of an address', not clients[FROM_PEX, PORT + 1])
check('not this host', not clients['127.0.0.1', PORT])
check('a second message before a minute is ignored', not clients[TOO_EARLY, PORT])

closed = connected(PRIVATE)
if check('the core connects with the client of the private torrent', closed, core.log()[-500:]):
    check('there is no exchange in it', b'ut_pex' not in closed.handshake[b'm'], closed.handshake)
    other = come(private, NOT_IN_PRIVATE)
    time.sleep(12)
    check('and it sends nothing', not closed.messages and not other.messages, (closed.messages, other.messages))
    check('nor connects with the one that it gets', not clients[NOT_IN_PRIVATE, PORT])
if found:
    second, added, dropped = news(found, 1, 75)
    check('a minute later it knows who left', dropped == {(COMES, LATE_PORT)} and not added, (added, dropped))
    check('not before', second and second - first > 58, (first, second))

sender = come(public, SENDER, send=[pex((FROM_PEX, PORT + 1), (NEXT, PORT))])
check('another client can send its list', connected(NEXT), core.log()[-500:])
sender.sock.shutdown(socket.SHUT_RDWR)
come(public, SENDER, send=[pex((AGAIN, PORT))])
time.sleep(5)
check('but not two in a minute, also if it connects again', not clients[AGAIN, PORT])
check('another port of an address that is there is ignored', not clients[FROM_PEX, PORT + 1])
check('a port below 1024 is ignored', not clients[LOW, 80])
core.admin('set BT-pex_low_ports true')
come(public, AGAIN, send=[pex((LOW, 80))])
check('with the option it is used', connected(LOW, 80), core.log()[-500:])

core.admin('set BT-use_pex false')
off = come(public)
check('without the option there is no exchange', off.handshake and b'ut_pex' not in off.handshake[b'm'], off.handshake)
core.stop()
finish()

"""Two cores in Gnutella2, each one with its own hub. The hubs are simulated; they only pass the
packets, as the real ones do."""
import hashlib, os, re, socket, threading, time
from core import *
from g2 import *

inside, other_host = two_hosts()
HUBS, PORT, CORE_PORT = ['10.99.0.8', '10.99.0.9'], 6346, 6347
for a in HUBS:
    ip('addr', 'add', a + '/24', 'dev', 'mld0')
MB = 1048576

class Leaf:
    """a client that is connected to a hub"""
    def __init__(self, hub, sock):
        self.hub, self.sock, self.guid, self.table, self.lock = hub, sock, None, [], threading.Lock()
    def send(self, data):
        with self.lock:
            self.sock.sendall(data)
    def has(self, query):
        """whether its table has what this query looks for: a hub only sends it those ones"""
        names = [w for c in query[2].get('DN', []) for w in re.findall(r'\w+', c[1].decode())]
        for c in query[2].get('URN', []):
            if c[1].startswith(b'sha1\0'):
                names.append(urn(c[1][5:25]))
            elif c[1].startswith(b'bp\0'):
                names.append(urn(c[1][3:23]))
        found = table_words(self.table, *names)
        return bool(names and found and all(x == 1 for x in found))

leaves, asked, passed = {}, {}, []  # by hub; who made each query; (packet, hub, how it came)

def route(hub, p, raw, leaf=None):
    name, payload, children = p
    how = 'tcp' if leaf else 'udp'
    if name == 'LNI' and leaf:
        leaf.guid = children['GU'][0][1]
    elif name == 'QHT' and leaf:
        leaf.table.append(payload)
    elif name == 'PI' and leaf:
        leaf.send(packet('PO'))
    elif name == 'Q2' and leaf:
        asked[payload[:16]] = leaf
        for other in list(leaves.values()):
            if other is not leaf and other.has(p):
                passed.append(('Q2', hub, how))
                other.send(raw)
    elif name == 'QH2' and payload[1:17] in asked:
        passed.append(('QH2', hub, how))
        asked[payload[1:17]].send(raw)
    elif name == 'PUSH' and hub in leaves and leaves[hub].guid == children['TO'][0][1]:
        # only for its own leaf: who asks for the push has to find the right hub
        passed.append(('PUSH', hub, how))
        leaves[hub].send(raw)

def serve(hub, s):
    leaf = Leaf(hub, s)
    try:
        data = b''
        while b'\r\n\r\n' not in data:
            data += s.recv(65536)
        s.sendall(b'GNUTELLA/0.6 200 OK\r\nUser-Agent: test\r\nX-Ultrapeer: True\r\n'
                  b'Accept: application/x-gnutella2\r\nContent-Type: application/x-gnutella2\r\n\r\n')
        data = b''
        while b'\r\n\r\n' not in data:
            data += s.recv(65536)
        data = data.split(b'\r\n\r\n', 1)[1]
        leaves[hub] = leaf
        leaf.send(packet('PI'))
        while True:
            while data:
                p, rest = parse(data)
                if not p:
                    break
                raw, data = data[:len(data) - len(rest)], rest
                route(hub, p, raw, leaf)
            d = s.recv(65536)
            if not d:
                break
            data += d
    except OSError:
        pass
    if leaves.get(hub) is leaf:
        del leaves[hub]

def listen(hub):
    tcp = socket.create_server((hub, PORT))
    while True:
        s, _ = tcp.accept()
        threading.Thread(target=serve, args=(hub, s), daemon=True).start()

def listen_udp(hub):
    s, done = socket.socket(socket.AF_INET, socket.SOCK_DGRAM), set()
    s.bind((hub, PORT))
    while True:
        data, sender = s.recvfrom(65536)
        if data[:3] == b'GND' and data[7]:
            s.sendto(b'GND\0' + data[4:7] + b'\0', sender)
            # the same message can come again
            if not data[3] & 1 and data[7] == 1 and (sender, data[4:6]) not in done:
                done.add((sender, data[4:6]))
                route(hub, parse(data[8:])[0], data[8:])

for h in HUBS:
    threading.Thread(target=listen, args=(h,), daemon=True).start()
    threading.Thread(target=listen_udp, args=(h,), daemon=True).start()

def core(name, address, hub, inside=()):
    return Core(name, address, inside, client_ip='"%s"' % address, force_client_ip='true',
                allowed_ips='["%s";]' % IP, auto_commit='true', enable_gnutella='false',
                enable_gnutella2='true', enable_donkey='false', enable_bittorrent='false', save_progress_delay='5.0',
                files={'gnutella2.ini': {'client_port': str(CORE_PORT), 'hostfiles': '[]', 'redirectors': '[]',
                                         'cache': '{\n ultrapeers = [("%s", %d);]\n}' % (hub, PORT)}})
one, two = core('one', IP, HUBS[0]), core('two', OTHER_IP, HUBS[1], inside)


def start(shared, back={}):
    """both cores, with the files that each one shares: {name: content}"""
    for c, files in (one, shared), (two, back):
        for name, content in files.items():
            with open(c.path('incoming/files/%s-between.bin' % name), 'wb') as f:
                f.write(content)
    one.start()
    two.start()
    def known(hub, files):
        """whether the hub has all these files, with their hashes, in the table of its client"""
        words = [w for name, content in files.items() for w in (name, urn(hashlib.sha1(content).digest()))]
        return hub in leaves and (not words or table_words(leaves[hub].table, *words) == [1] * len(words))
    # the first connection is one minute after the start, and the table is sent each minute
    if not check('each core is in its hub, that knows its files', until(
            lambda: known(HUBS[0], shared) and known(HUBS[1], back), 200),
            (list(leaves), one.log()[-700:], two.log()[-700:])):
        finish()

def download(c, *names):
    """what a user does: search, and download the result"""
    for name in names:
        number = lambda: re.search(r'\[ *(\d+)\][^\n]*%s-between' % name, c.admin('vr'))
        c.admin('s %s between' % name)
        if check('%s is found' % name, until(number, 15), (c.admin('vr'), passed[-5:])):
            c.telnet('admin', 'vr', 'd ' + number().group(1))

def arrived(c, name, content):
    try:
        with open(c.path('incoming/files/%s-between.bin' % name), 'rb') as f:
            return f.read() == content
    except OSError:
        return False

def compare(c, files, seconds):
    began = time.monotonic()
    until(lambda: all(arrived(c, *f) for f in files.items()), seconds)
    for name, content in files.items():
        check('%s: the same %d bytes arrive' % (name, len(content)), arrived(c, name, content),
              (c.admin('vd')[-700:], c.log()[-500:]))
    print('     in %d s' % (time.monotonic() - began))

def stop():
    one.stop()
    two.stop()
    other_host.stdin.close()
    finish()

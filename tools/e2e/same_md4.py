"""eDonkey clients with the MD4 of another one that is connected"""
import hashlib, os, random, socket, struct, time
from core import *

one_host()
ED2K, EMULE = 0xe3, 0xc5
HELLO, HELLO_REPLY, QUERY_FILE, NO_SUCH_FILE = 0x01, 0x4c, 0x58, 0x48
KEY, SIGNATURE, IDENTITY = 0x85, 0x86, 0x87     # of eMule

# the RSA of eMule: 384 bits, PKCS #1 with SHA-1
def prime(bits):
    while True:
        n = random.getrandbits(bits) | 3 << (bits - 2) | 1
        if n % 17 != 1 and all(pow(a, n - 1, n) == 1 for a in (2, 3, 5, 7, 11, 13)):
            return n

def der(tag, data):
    assert len(data) < 128
    return bytes([tag, len(data)]) + data

class Rsa:
    def __init__(self):
        p, q = prime(192), prime(192)
        self.n, self.d = p * q, pow(17, -1, (p - 1) * (q - 1))
        numbers = der(0x30, der(2, b'\0' + self.n.to_bytes(48, 'big')) + der(2, b'\x11'))
        algorithm = der(0x30, der(6, bytes.fromhex('2a864886f70d010101')) + der(5, b''))
        self.public = der(0x30, algorithm + der(3, b'\0' + numbers))
    def sign(self, message):
        digest = bytes.fromhex('3021300906052b0e03021a05000414') + hashlib.sha1(message).digest()
        padded = b'\0\1' + b'\xff' * (45 - len(digest)) + b'\0' + digest
        return pow(int.from_bytes(padded, 'big'), self.d, self.n).to_bytes(48, 'big')

addresses = 10
def new_address():
    global addresses
    addresses += 1
    address = '10.99.0.%d' % addresses
    ip('addr', 'add', address + '/32', 'dev', 'lo')
    return address

class Peer:
    def __init__(self, md4, key=None, sock=None, wrong=False):
        """[key]: it proves its identity with it; [wrong]: with a wrong signature"""
        self.key, self.data, self.got, self.closed = key, b'', [], False
        self.core_key = self.challenge = None
        self.wrong = wrong
        tags = (struct.pack('<I', 2) + b'\2' + string('\1') + string('peer') +
                b'\3' + struct.pack('<H', 1) + b'\xfa' +
                struct.pack('<I', (1 if key else 0) << 16))
        hello = md4 + socket.inet_aton(IP) + struct.pack('<H', 4662) + tags + bytes(6)
        if sock:            # the core has connected
            self.sock = sock
            self.send(ED2K, HELLO_REPLY, hello)
        else:
            self.sock = socket.create_connection((IP, 4662), 5, (new_address(), 0))
            self.send(ED2K, HELLO, b'\x10' + hello)
        if key:
            self.send(EMULE, IDENTITY, b'\2' + struct.pack('<I', 12345))
    def send(self, protocol, opcode, data=b''):
        try:
            self.sock.sendall(struct.pack('<BIB', protocol, len(data) + 1, opcode) + data)
        except OSError:
            self.closed = True
    def query(self):
        """something that the core answers"""
        self.got = [m for m in self.got if m != NO_SUCH_FILE]
        self.send(ED2K, QUERY_FILE, os.urandom(16))
        return self
    def read(self):
        """what has arrived, and prove the identity"""
        self.sock.settimeout(.01)
        while not self.closed:
            try:
                d = self.sock.recv(65536)
            except socket.timeout:
                break
            except OSError:
                d = b''
            self.closed = not d
            self.data += d
        while len(self.data) >= 5:
            size = 5 + struct.unpack('<I', self.data[1:5])[0]
            if len(self.data) < size:
                break
            protocol, opcode, body = self.data[0], self.data[5], self.data[6:size]
            self.data = self.data[size:]
            self.got.append(opcode)
            if (protocol, opcode) == (EMULE, KEY):
                self.core_key = body[1:1 + body[0]]
            elif (protocol, opcode) == (EMULE, IDENTITY):
                self.challenge = body[1:5]
            if self.key and self.core_key and self.challenge:
                signature = self.key.sign(self.core_key + (b'nono' if self.wrong else self.challenge))
                self.challenge = None
                self.send(EMULE, KEY, bytes([len(self.key.public)]) + self.key.public)
                self.send(EMULE, SIGNATURE, bytes([len(signature)]) + signature)
                self.proved = True
    proved = False
    def answered(self):
        self.read()
        return NO_SUCH_FILE in self.got and not self.closed
    def is_closed(self):
        self.read()
        return self.closed
    def ready(self):
        self.read()
        return self.proved if self.key else HELLO_REPLY in self.got

def works(peer):
    peer.query()
    return until(peer.answered, 5, .05)

def pair(name, first, second, **options):
    """the first one is connected, and then the second one with its MD4"""
    md4 = os.urandom(16)
    a = Peer(md4, first)
    until(a.ready, 5, .05)
    check(name + ': the first one works', works(a), a.got)
    return a, Peer(md4, second, **options).query()

core = Core('core', client_ip='"%s"' % IP, force_client_ip='true',
            files={'donkey.ini': {'port': '4662', 'update_server_list_server': 'false'}}).start()
mine, other = Rsa(), Rsa()

# these two need time: the others are done while they wait
silent = pair('nobody proves it', None, None)
old_md4 = os.urandom(16)
old = Peer(old_md4)
check('a client without identity works', works(old), old.got)
old_since = time.monotonic()    # later than its connection: the core counts 30 s from that
a, b = pair('the first one leaves', None, None)
time.sleep(1)
check('the first one leaves: the second one waits', not b.answered() and not b.closed, b.got)
a.sock.close()
left = b

a, b = pair('the same client again', mine, mine)
check('the same client again: the new one works', until(b.answered, 5, .05), b.got)
check('the same client again: the old one is closed', until(a.is_closed, 5, .05), a.got)

for name, first, second, options in (('both prove it', mine, other, {}),
                                     ('wrong signature', mine, mine, {'wrong': True}),
                                     ('the first one has just arrived', None, mine, {})):
    a, b = pair(name, first, second, **options)
    check(name + ': the second one is closed', until(b.is_closed, 5, .05), b.got)
    check(name + ': without an answer', NO_SUCH_FILE not in b.got, b.got)
    check(name + ': the first one stays', works(a), a.got)

md4 = os.urandom(16)
a = Peer(md4, mine)
until(a.ready, 5, .05)
check('the owner works', works(a), a.got)
a.sock.close()
time.sleep(1)
thief = Peer(md4, other)
until(thief.ready, 5, .05)
check('without the owner, another client can use its MD4', works(thief), thief.got)
a = Peer(md4, mine).query()
check('the owner gets its MD4 again', until(a.answered, 5, .05), a.got)
check('and the other one is closed', until(thief.is_closed, 5, .05), thief.got)

md4 = os.urandom(16)
a = Peer(md4, mine)
until(a.ready, 5, .05)
check('before a connection of the core', works(a), a.got)
source = new_address()
server = socket.create_server((source, 4700))
server.settimeout(60)
core.admin('dllink ed2k://|file|x.bin|20000000|%s|/|sources,%s:4700|/' % ('0123456789abcdef' * 2, source))
b = Peer(md4, mine, server.accept()[0])
check('connection of the core: it asks for the file', until(
    lambda: b.read() or QUERY_FILE in b.got or 0x92 in b.got, 10, .05), b.got)
check('connection of the core: the old one is closed', until(a.is_closed, 5, .05), a.got)

check('the first one left: the second one works', until(left.answered, 30, .1), left.got)
a, b = silent
check('nobody proves it: the second one is closed', until(b.is_closed, 30, .1), b.got)
check('nobody proves it: the first one stays', works(a), a.got)
time.sleep(max(0, old_since + 33 - time.monotonic()))
new = Peer(old_md4, mine).query()
check('a client that proves it, and an old one that does not: the new one works',
      until(new.answered, 5, .05), new.got)
check('and the old one is closed', until(old.is_closed, 5, .05), old.got)

# the keys are saved: after a restart, the MD4 is still of its owner
md4 = os.urandom(16)
a = Peer(md4, mine)
until(a.ready, 5, .05)
check('before the restart: the owner works', works(a), a.got)
core.stop()
with open(core.path('client_keys.ini')) as f:
    saved = f.read().lower()
check('the key of the owner is saved', md4.hex() in saved and mine.public.hex() in saved, saved)
check('not the one that used the MD4 of another client', other.public.hex() not in saved, saved)
core.start()
thief = Peer(md4, other)
until(thief.ready, 5, .05)
check('after the restart: another client connects first', works(thief), thief.got)
a = Peer(md4, mine).query()
check('after the restart: the owner gets its MD4 again', until(a.answered, 5, .05), a.got)
check('after the restart: the other one is closed', until(thief.is_closed, 5, .05), thief.got)
core.stop()

# a file with lines that are not right. The core counts the seconds from 1000000000
with open(core.path('client_keys.ini'), 'w') as f:
    f.write('client_keys = [("%s", "zz", 1); ("%s", "%s", %d)]\n' % (
        'ab' * 16, md4.hex(), mine.public.hex(), time.time() - 1000000000 - 200 * 86400))
core.start()
core.stop()
with open(core.path('client_keys.ini')) as f:
    saved = f.read().lower()
check('wrong and old keys are forgotten', 'ab' * 16 not in saved and md4.hex() not in saved, saved)
finish()

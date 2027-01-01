"""Gnutella2 with a simulated hub: searches, and downloads in both directions with clients that
can't receive connections (push). The core needs --enable-gnutella2."""
import base64, hashlib, os, re, socket, struct, threading, time
from core import *
from g2 import *

one_host()
HUB, OTHER_HUB, CLOSED, PORT, CORE_PORT = '10.99.0.9', '10.99.0.8', '10.99.0.7', 6346, 6347
for a in HUB, OTHER_HUB, CLOSED:
    ip('addr', 'add', a + '/32', 'dev', 'lo')

received = []  # (how, packet)
def named(name, *how):
    return [p for h, p in list(received) if p[0] == name and h in how]
def pushes(guid, *how):
    return [p for p in named('PUSH', *how) if [c[1] for c in p[2].get('TO', [])] == [guid]]

acks = []  # (number of the message, part)
def udp(how, host):
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.bind((host, PORT))
    def run():
        while True:
            data, sender = s.recvfrom(65536)
            if data[:3] == b'GND' and data[7]:
                s.sendto(b'GND\0' + data[4:7] + b'\0', sender)
                if not data[3] & 1:
                    received.append((how, parse(data[8:])[0]))
            elif data[:3] == b'GND':
                acks.append((int.from_bytes(data[4:6], 'little'), data[6]))
    threading.Thread(target=run, daemon=True).start()
    return s
def words(*names):
    """whether our core has each of these words, in the last table that it sent to the hub"""
    return table_words([p[1] for p in named('QHT', 'hub')], *names)

hub_udp = udp('hub udp', HUB)
udp('other hub', OTHER_HUB)

links = []
def hub(listener):
    while True:
        s, _ = listener.accept()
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
            links.append(s)
            s.sendall(packet('PI'))
            while True:
                while data:
                    p, data = parse(data)
                    if not p:
                        break
                    received.append(('hub', p))
                    if p[0] == 'PI':
                        s.sendall(packet('PO'))
                    elif p[0] == 'Q2':
                        answer(s, p)
                d = s.recv(65536)
                if not d:
                    break
                data += d
        except OSError:
            pass
threading.Thread(target=hub, args=(socket.create_server((HUB, PORT)),), daemon=True).start()

class Source:
    def __init__(self, name, *where):
        self.name, self.where, self.guid = name, where, os.urandom(16)
        self.data = os.urandom(3000000)
        self.sha1 = hashlib.sha1(self.data).digest()
        self.hash = None
    def hit(self, query):
        return packet('QH2', b'\0' + query, packet('GU', self.guid), packet('NH', address(OTHER_HUB, PORT)),
                      packet('V', b'TEST'), *self.where,
                      packet('H', b'', packet('URN', self.hash or b'sha1\0' + self.sha1), packet('URL'),
                             packet('DN', struct.pack('<I', len(self.data)) + self.name.encode())))
    def connect(self):
        """what a client does when it gets the push"""
        s = socket.create_connection((IP, CORE_PORT), 5)
        s.sendall(b'GIV 0:%s/\n\n' % self.guid.hex().upper().encode())
        threading.Thread(target=self.serve, args=(s,), daemon=True).start()
    def serve(self, s):
        data = b''
        while True:
            while b'\r\n\r\n' not in data:
                d = s.recv(65536)
                if not d:
                    return
                data += d
            head, data = data.split(b'\r\n\r\n', 1)
            m = re.search(rb'(?i)\r\nRange: *bytes=(\d+)-(\d*)', head)
            if not m or b'/uri-res/N2R?' not in head:
                s.sendall(b'HTTP/1.1 404 Not Found\r\nContent-Length: 0\r\n\r\n')
                continue
            first, last = int(m.group(1)), int(m.group(2) or len(self.data) - 1)
            part = self.data[first:last + 1]
            s.sendall(b'HTTP/1.1 206 Partial Content\r\nServer: test\r\nContent-Type: application/binary\r\n'
                      b'Content-Range: bytes %d-%d/%d\r\nContent-Length: %d\r\n\r\n'
                      % (first, first + len(part) - 1, len(self.data), len(part)) + part)

sources = [Source('pushed-firewalled.bin', packet('NA', address(CLOSED, 7777)), packet('FW')),
           Source('pushed-without-address.bin'),
           # the second address is an IPv6 one
           Source('pushed-closed.bin', packet('NA', address(CLOSED, 7777)), packet('NA', bytes(range(18))))]
# two sources of a file, that never connect
kept = [Source('kept.bin'), Source('kept.bin', packet('NA', address(CLOSED, 7777)))]
kept[1].sha1 = kept[0].sha1
# it can be reached, but the first time it is busy
busy = Source('busy.bin', packet('NA', address(CLOSED, 7779)))
calls = []
def busy_client(listener):
    while True:
        s, _ = listener.accept()
        calls.append(time.monotonic())
        if len(calls) == 1:
            s.recv(65536)
            s.sendall(b'HTTP/1.1 503 Busy\r\nRetry-After: 30\r\nContent-Length: 0\r\n\r\n')
        else:
            threading.Thread(target=busy.serve, args=(s,), daemon=True).start()
threading.Thread(target=busy_client, args=(socket.create_server((CLOSED, 7779)),), daemon=True).start()
# a client with two files, that closes the connection after the last part of each one, and so never
# answers our request of the tigertree
closing = [Source('closes%d.bin' % i, packet('NA', address(CLOSED, 7780))) for i in (1, 2)]
closing[1].guid = closing[0].guid
for c in closing:
    c.data = c.data[:120000]
    c.sha1 = hashlib.sha1(c.data).digest()
def closing_client(listener):
    while True:
        s, _ = listener.accept()
        threading.Thread(target=close_after, args=(s,), daemon=True).start()
def close_after(s):
    data = b''
    while True:
        while b'\r\n\r\n' not in data:
            d = s.recv(65536)
            if not d:
                return
            data += d
        head, data = data.split(b'\r\n\r\n', 1)
        if b'/uri-res/N2T?' in head:
            continue
        source = [c for c in closing if base64.b32encode(c.sha1) in head.split(b'\r\n')[0]][0]
        m = re.search(rb'(?i)\r\nRange: *bytes=(\d+)-(\d+)', head)
        first, last = int(m.group(1)), int(m.group(2))
        source.sent = getattr(source, 'sent', 0) + last + 1 - first
        s.sendall(b'HTTP/1.1 206 Partial Content\r\nServer: test\r\nContent-Type: application/binary\r\n'
                  b'X-Thex-URI: /uri-res/N2T?urn:sha1:test;ROOT\r\n'
                  b'Content-Range: bytes %d-%d/%d\r\nContent-Length: %d\r\n\r\n'
                  % (first, last, len(source.data), last + 1 - first) + source.data[first:last + 1])
        if source.sent >= len(source.data):
            s.shutdown(socket.SHUT_RDWR)
            s.close()
            return
threading.Thread(target=closing_client, args=(socket.create_server((CLOSED, 7780)),), daemon=True).start()
# eDonkey already downloads it, and gives the same name to its temp file
twice = Source('twice.bin')
twice.hash = b'ed2k\0' + b'\x77' * 16
def answer(s, p):
    for source in sources + kept + closing + [busy, twice]:
        if source.name[:7 if source in closing else 4].encode() in b' '.join(c[1] for c in p[2].get('DN', [])):
            s.sendall(source.hit(p[1]))

core = Core('core', IP, client_ip='"%s"' % IP, force_client_ip='true', allowed_ips='["%s";]' % IP,
            auto_commit='true', enable_gnutella='false', enable_gnutella2='true', enable_donkey='false',
            enable_bittorrent='false', verbosity='"mc ms mr verb"',
            files={'files.ini': {'files': '[{ file_network = Donkey file_size = 9 file_state = Paused '
                                 'file_filename = "of-donkey.bin" file_md4 = "%s" '
                                 'file_diskname = "temp/urn_ed2k_%s" }]' % ('77' * 16, '77' * 16)},
                   'gnutella2.ini': {'client_port': str(CORE_PORT), 'hostfiles': '[]',
                                     'cache': '{\n ultrapeers = [("%s", %d);]\n}' % (HUB, PORT)}})
mine = os.urandom(2000000)
with open(core.path('incoming/files/shared-mine.bin'), 'wb') as f:
    f.write(mine)
core.start()
if not check('it connects to the hub', until(lambda: links and named('LNI', 'hub'), 90), core.log()[-1500:]):
    finish()
link = links[-1]
guid = named('LNI', 'hub')[0][2]['GU'][0][1]

def download(name):
    core.admin('s ' + name)
    until(lambda: name + '.bin' in core.admin('vr'), 10)
    core.telnet('admin', 'vr', *('d ' + n for n in re.findall(r'\[ *(\d+)\][^\n]*' + name, core.admin('vr'))))
download('busy')
core.admin('s twice')
number = until(lambda: re.search(r'\[ *(\d+)\][^\n]*twice', core.admin('vr')), 15, 1) and re.search(
    r'\[ *(\d+)\][^\n]*twice', core.admin('vr')).group(1)
if check('the file that eDonkey downloads is found', number, core.admin('vr')):
    text = core.telnet('admin', 'vr', 'd ' + number)
    check('it is refused with the reason', 'This file is already in the download queue, in the network Donkey' in text, text[-400:])
    text = core.admin('vd')
    check('and eDonkey keeps it', 'of-donkey.bin' in text and 'twice.bin' not in text, text)

# we download
core.admin('s pushed')
if not check('the search finds the files', until(
        lambda: core.admin('vr').count('pushed-') >= len(sources), 30, 1), (core.admin('vr'), named('Q2', 'hub'))):
    finish()
core.telnet('admin', 'vr', *('d ' + n for n in re.findall(r'\[ *(\d+)\][^\n]*pushed-', core.admin('vr'))))
asked = []
for source in sources:
    ok = until(lambda: pushes(source.guid, 'hub') and pushes(source.guid, 'other hub'), 10)
    check('%s: a push is asked to our hub and to the one of the source' % source.name, ok,
          ([h for h, p in received if p[0] == 'PUSH'], core.admin('vd')[-500:]))
    if ok:
        check('with our address', {p[1] for p in pushes(source.guid, 'hub', 'other hub')} ==
              {address(IP, CORE_PORT)}, pushes(source.guid, 'hub'))
        source.connect()
        asked.append(source)
def arrived(source):
    try:
        with open(core.path('incoming/files/' + source.name), 'rb') as f:
            return f.read() == source.data
    except OSError:
        return False
for source in asked:
    check('%s is downloaded' % source.name, until(lambda: arrived(source), 20), core.admin('vd')[-500:])

# a source that gave all that we wanted is asked again at once, and not after min_reask_delay
for source in closing:
    download(source.name[:-4])
    check('%s is downloaded' % source.name, until(lambda: arrived(source), 20), core.admin('vd')[-500:])

# the others download
def hits():
    """a new search, until the file has its hashes"""
    query = os.urandom(16)
    link.sendall(packet('Q2', query, packet('DN', b'shared mine')))
    until(lambda: [p for p in named('QH2', 'hub') if p[1][1:] == query], 2, .1)
    return [p for p in named('QH2', 'hub') if p[1][1:] == query and 'URN' in p[2]['H'][0][2]]
found = until(hits, 30, 1)
if check('the hub finds our file', found, core.admin('upstats')[-500:]):
    hit = found[0][2]
    file = hit['H'][0][2]
    check('with our identity', hit['GU'][0][1] == guid, hit['GU'])
    check('our address', hit['NA'][0][1] == address(IP, CORE_PORT), hit['NA'])
    check('our hub', [c[1] for c in hit['NH']] == [address(HUB, PORT)], hit['NH'])
    check('its name', file['DN'][0][1] == b'shared-mine.bin', file['DN'])
    check('its size', int.from_bytes(file['SZ'][0][1], 'little') == len(mine), file['SZ'])
    sha1 = hashlib.sha1(mine).digest()
    check('and its hash', any(sha1 in c[1] for c in file['URN']), file['URN'])
    # each minute, if they changed
    check('the hub knows its words, and only ours', until(
        lambda: words('shared', 'mine', urn(sha1), 'nothing', 'else') == [1, 1, 1, 0, 0], 65),
        words('shared', 'mine', urn(sha1), 'nothing', 'else'))

# a message by UDP, in two parts, that comes twice
asks = packet('PI')
before = len(named('PO', 'hub udp'))
for number, part, data in [(700, 1, asks[:2]), (700, 2, asks[2:])] * 2:
    hub_udp.sendto(b'GND\2' + struct.pack('<HBB', number, part, 2) + data, (IP, CORE_PORT))
    time.sleep(.2)
check('each part of a message is acknowledged', until(lambda: len(acks) >= 4, 5) and
      acks[-4:] == [(700, 1), (700, 2)] * 2, acks)
time.sleep(1)
check('and the message is read only once', len(named('PO', 'hub udp')) == before + 1, named('PO', 'hub udp'))

behind = socket.create_server((CLOSED, 7778))
def push(to):
    return packet('PUSH', address(CLOSED, 7778), packet('TO', to))
link.sendall(push(os.urandom(16)))
hub_udp.sendto(b'GND\2\1\0\1\1' + push(guid), (IP, CORE_PORT))
behind.settimeout(5)
def connection():
    try:
        return behind.accept()[0]
    except socket.timeout:
        return None
check('a push for another client, or by UDP, is ignored', not connection())
link.sendall(push(guid))
s = connection()
if check('with a push for us, it connects', s, core.log()[-1500:]):
    s.settimeout(10)
    f = s.makefile('rb')
    line = f.readline()
    check('and says who it is', line.decode().lower() == 'giv 0:%s/\n' % guid.hex() and f.readline() == b'\n', line)
    s.sendall(b'GET /uri-res/N2R?urn:sha1:%s HTTP/1.1\r\nUser-Agent: test\r\nRange: bytes=0-%d\r\n\r\n'
              % (base64.b32encode(sha1), len(mine) - 1))
    status, headers = f.readline(), {}
    while True:
        h = f.readline().decode().strip()
        if not h:
            break
        k, v = h.split(':', 1)
        headers[k.lower()] = v.strip()
    check('our file can be downloaded', b' 20' in status and
          f.read(int(headers.get('content-length', 0))) == mine, (status, headers))

# the same file, slower: one request that needs 40 seconds. What follows needs more
core.admin('set max_hard_upload_rate 50')
slow = []
def slow_client():
    s = socket.create_connection((IP, CORE_PORT), 5)
    s.sendall(b'GET /uri-res/N2R?urn:sha1:%s HTTP/1.1\r\nUser-Agent: test\r\n\r\n' % base64.b32encode(sha1))
    began = time.monotonic()
    f = s.makefile('rb')
    while f.readline() not in (b'\r\n', b''):
        pass
    data = f.read(len(mine))
    slow.append((time.monotonic() - began, data))
threading.Thread(target=slow_client, daemon=True).start()

# the sources are saved
download('kept')
def details():
    number = re.search(r'\[G *(\d+)\][^\n]*kept', core.admin('vd'))
    return core.admin('vd ' + number.group(1)) if number else ''
check('a file with two sources', until(lambda: '2 sources' in details(), 10), details())

# at most one minute more: the core looks for the sources to try each minute
check('a busy source is tried again when it says', until(lambda: len(calls) > 1, 100) and
      30 <= calls[1] - calls[0] <= 95, [t - calls[0] for t in calls])
check('and its file is downloaded', until(lambda: arrived(busy), 20), core.admin('vd')[-500:])
until(lambda: slow, 30)
check('a slow upload is not cut', slow and slow[0][1] == mine and slow[0][0] > 35,
      [(t, len(d)) for t, d in slow])
totals = core.totals()
check('the totals have what was sent and received', totals.get('G2') == totals.get(None) ==
      (2 * len(mine), sum(len(s.data) for s in sources + closing + [busy])), totals)
check('without a push', not pushes(busy.guid, 'hub', 'other hub'))
new = sources[0]
check('the hub knows the words of a finished download', until(
    lambda: words('firewalled', urn(new.sha1)) == [1, 1], 65), words('firewalled', urn(new.sha1)))
# it hears of other hubs, and nobody is there
link.sendall(packet('KHL', b'', *(packet('NH', address(CLOSED, 9000 + i)) for i in range(40))))
time.sleep(1)
core.stop()
with open(core.path('gnutella2.ini')) as f:
    saved = re.findall(r'\("([\d.]+)", (\d+)\)', re.search(r' ultrapeers = \[(.*?)\]', f.read(), re.S).group(1))
check('the hub that works is the first of the saved ones', len(saved) > 20 and saved[0] == (HUB, str(PORT)), saved)
core.start()
check('it has them after a restart', all(s.guid.hex() in details().lower() for s in kept), details())
core.stop()
finish()

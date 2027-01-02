"""The trackers of a torrent: what vd and the GUIs say of each one, and to whom"""
import http.server, threading, urllib.parse
from core import *

inside, other = two_hosts()
KEY = 'secretkey'

class Handler(http.server.BaseHTTPRequestHandler):
    """/<name>/secretkey/announce"""
    def do_GET(self):
        name = urllib.parse.urlparse(self.path).path.split('/')[1]
        asked.append(name)
        code, answer = ANSWERS[name]
        self.send_response(code)
        self.send_header('Content-Length', str(len(answer)))
        self.end_headers()
        self.wfile.write(answer)
    def log_message(self, *args):
        pass
asked = []
PEERS = compact_peers([('192.0.2.%d' % n, 7000) for n in (1, 2)])
ANSWERS = {
    'good': (200, bencode({'interval': 1800, 'complete': 0, 'incomplete': 3, 'peers': PEERS})),
    'refuses': (200, bencode({'failure reason': 'bad key ' + KEY, 'interval': 0})),
    'missing': (404, b'no'),
    'empty': (200, b''),
    'page': (200, b'<html>' + KEY.encode()),
}
server = http.server.ThreadingHTTPServer((IP, 8000), Handler)
threading.Thread(target=server.serve_forever, daemon=True).start()

def udp_tracker(port, answer):
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind((IP, port))
    def serve():
        while True:
            data, peer = sock.recvfrom(2000)
            action, txn = struct.unpack('>I4s', data[8:16])
            if answer:
                sock.sendto(answer(action, txn), peer)
    threading.Thread(target=serve, daemon=True).start()
def udp_good(action, txn):
    if action == 0:
        return struct.pack('>I4sQ', 0, txn, 7)
    return struct.pack('>I4sIII', 1, txn, 1700, 4, 5) + PEERS + PEERS[:6]
udp_tracker(8001, udp_good)
udp_tracker(8002, lambda action, txn: struct.pack('>I4s', 3, txn) + b'not here ' + KEY.encode() + b'\0')
udp_tracker(8003, None)

web = lambda name: 'http://%s:8000/%s/%s/announce' % (IP, name, KEY)
udp = lambda port: 'udp://%s:%d' % (IP, port)
GOOD, REFUSES, MISSING, EMPTY, PAGE = map(web, ('good', 'refuses', 'missing', 'empty', 'page'))
CLOSED, UNKNOWN = 'http://u:%s@%s:9/%s' % (KEY, IP, KEY), 'http://tracker.invalid/?k=' + KEY
HERE, TLS, SOCKET = 'http://127.0.0.1:4080/' + KEY, 'https://tracker.example:444/' + KEY, 'wss://tracker.example'
UDP_GOOD, UDP_REFUSES, UDP_SILENT = udp(8001), udp(8002), udp(8003)
ALL = [GOOD, REFUSES, MISSING, EMPTY, PAGE, CLOSED, UNKNOWN, HERE, TLS, SOCKET, UDP_GOOD, UDP_REFUSES, UDP_SILENT]

core = Core('core', OTHER_IP, inside, allowed_ips='["%s";]' % IP, files={'bittorrent.ini': {
    'dht_port': '0', 'tracker_port': '0', 'tracker_retries': '2', 'min_tracker_reask_interval': '10'}})
core.start()
for name, groups in (('owner', 'family'), ('friend', 'family'), ('stranger', 'none')):
    core.admin('groupadd family false', 'useradd %s %s %s' % (name, name, groups))
    core.passwords[name] = name
core.admin('startbt ' + torrent(core.path('t.torrent'), 'name.bin', announce=ALL[0],
                                **{'announce-list': [[t] for t in ALL]}))
started = time.monotonic()
found = re.search(r'\[.*?(\d+)\s*\].*name.bin', core.admin('vd'))
if not check('the download is there', found, core.admin('vd')):
    finish()
number = int(found.group(1))
core.admin('chown owner %d' % number, 'chgrp family %d' % number)

NAMES = 'address complete state error text failures last next seeds leechers downloaded addresses'.split()
def trackers(gui, num=None):
    """the result, and {address: the other fields} or a list if the addresses are cut"""
    messages = gui.send(gui_message(81, int32(num or number)), expect=66)
    data = [d for op, d in messages if op == 66]
    if not check('one message 66', len(data) == 1 and not refusals(messages), messages):
        return None, []
    f = Fields(data[0])
    check('of this download', f.number('i') == (num or number))
    result = f.number('h')
    def tracker():
        values = [f.text(), f.number('b'), f.number('h'), f.number('h'), f.text()] + [f.number('i') for _ in range(7)]
        return dict(zip(NAMES, values))
    trackers = f.list(tracker)
    check('nothing more in 66', f.rest() == b'', f.rest())
    return result, trackers

def is_(what, tracker, **expected):
    check(what, tracker and all(v(tracker[k]) if callable(v) else tracker[k] == v
                                for k, v in expected.items()), tracker)

admin = core.gui('admin', 46)
by = {}
def answered():
    by.update((t['address'], t) for t in trackers(admin)[1])
    return all(by[t]['error'] for t in (REFUSES, MISSING, EMPTY, PAGE, CLOSED, UNKNOWN, HERE, UDP_REFUSES)) \
        and all(by[t]['last'] >= 0 for t in (GOOD, UDP_GOOD))
until(answered, 20, 1)
NEVER = dict(seeds=-1, leechers=-1, downloaded=-1)
check('all of them are there', sorted(by) == sorted(ALL), by)
recent = lambda n: 0 <= n < 40
is_('one that answers', by[GOOD], complete=1, state=0, error=0, text='', failures=0, last=recent,
    next=lambda n: 0 <= n <= 1800, seeds=0, leechers=3, downloaded=-1, addresses=2)
is_('UDP: one that answers', by[UDP_GOOD], state=0, error=0, failures=0, last=recent, seeds=5, leechers=4,
    downloaded=-1, addresses=3)
is_('one that refuses', by[REFUSES], state=4, error=6, text='bad key ' + KEY, failures=1, last=recent, next=recent, **NEVER)
is_('UDP: one that refuses', by[UDP_REFUSES], state=4, error=6, text='not here ' + KEY, failures=1, **NEVER)
is_('HTTP error', by[MISSING], state=4, error=3, text='404', failures=1, last=-1, next=0, addresses=-1, **NEVER)
is_('an empty answer', by[EMPTY], state=4, error=4, text='', failures=1, **NEVER)
is_('a page', by[PAGE], state=4, error=5, text='', failures=1, **NEVER)
is_('a closed port', by[CLOSED], state=4, error=2, text='', failures=1, last=-1)
is_('a host that is not found', by[UNKNOWN], state=4, error=1, text='', failures=1, last=-1)
is_('the address of the core itself', by[HERE], state=4, error=7, text=lambda s: 'this computer' in s, last=-1)
if core.has_tls():
    is_('https: its host is not found either', by[TLS], state=4, error=1, failures=1, last=-1, addresses=-1, **NEVER)
else:
    is_('https', by[TLS], state=2, error=0, failures=0, last=-1, next=-1, addresses=-1, **NEVER)
is_('another type', by[SOCKET], state=3, error=0, next=-1)
is_('UDP: one that says nothing, yet', by[UDP_SILENT], state=0, error=0, last=-1)

# who sees what
owner, friend, stranger = (core.gui(u, 46) for u in ('owner', 'friend', 'stranger'))
result, own = trackers(owner)
check('the owner gets the complete addresses and texts', result == 0 and {t['address'] for t in own} == set(ALL)
      and all(t['complete'] == 1 for t in own) and any(KEY in t['text'] for t in own), own)
result, shown = trackers(friend)
HOSTS = ['http://%s:8000' % IP] * 5 + ['http://%s:9' % IP, 'http://tracker.invalid', 'http://127.0.0.1:4080',
         'https://tracker.example:444', SOCKET, UDP_GOOD, UDP_REFUSES, UDP_SILENT]
check('the group only gets protocol, host and port', sorted(t['address'] for t in shown) == sorted(HOSTS), shown)
check('and it is said', all(t['complete'] == (t['address'] in (SOCKET, UDP_GOOD, UDP_REFUSES, UDP_SILENT))
                            for t in shown), shown)
check('no text of the trackers', KEY not in str(shown) and {t['text'] for t in shown} == {'', '404'}, shown)
check('the rest is the same', sorted((t['state'], t['error'], t['seeds']) for t in shown)
      == sorted((t['state'], t['error'], t['seeds']) for t in own), shown)
for what, num in ('another user', number), ('the same for one that does not exist', 9999):
    messages = stranger.send(gui_message(81, int32(num)))
    check(what, [r[:4] for r in refusals(messages)] == [(81, 1, num, '')] and 66 not in [op for op, _ in messages], messages)
messages = admin.send(gui_message(81, int32(9999)))
check('an admin: it does not exist', [r[:3] for r in refusals(messages)] == [(81, 0, 9999)], messages)
old = core.gui('admin', 45)
messages = old.send(gui_message(81, int32(number)))
check('GUI 45: nothing', not {60, 66} & {op for op, _ in messages}, messages)

out = core.telnet('owner', 'vd %d' % number)
for address, text in ((MISSING, 'failed (try 1): HTTP error: 404'), (TLS, 'its host is not found' if core.has_tls() else 'disabled: https is not supported'),
                      (REFUSES, 'the tracker refuses it: bad key ' + KEY), (CLOSED, 'no connection'),
                      (UNKNOWN, 'its host is not found')):
    check('vd: ' + text, re.search(re.escape(address) + '.*, .*' + re.escape(text), out), out)
check('vd: one that answers', re.search(re.escape(GOOD) + r'\s*$', out, re.M), out)
out = core.telnet('friend', 'vd %d' % number)
check('vd of the group: without the keys', KEY not in out and 'http://%s:8000, failed (try 1)' % IP in out, out)
check('web: the owner', GOOD in core.web('owner', '/submit?q=vd+%d' % number))
out = core.web('friend', '/submit?q=vd+%d' % number)
check('web: the group', KEY not in out and 'http://%s:8000' % IP in out, out[-3000:])

core.admin('dllink ed2k://|file|other.bin|5000000|%s|/' % ('A' * 32))
other_number = int(re.search(r'\[.*?(\d+)\s*\].*other.bin', core.admin('vd')).group(1))
check('a download that is not a torrent', trackers(admin, other_number) == (1, []))

core.admin('dllink magnet:?xt=urn:btih:%s&dn=alone' % ('c' * 40))
# its name is not known yet
alone = [int(n) for n in re.findall(r'^\[\w+ +(\d+)', core.admin('vd'), re.M) if int(n) not in (number, other_number)]
check('a torrent without trackers', len(alone) == 1 and trackers(admin, alone[0]) == (0, []), alone)

# the next minute they are asked again
def later():
    by.update((t['address'], t) for t in trackers(admin)[1])
    return by[REFUSES]['state'] == 5 and by[MISSING]['state'] == 6 and by[UDP_SILENT]['error']
until(later, max(5, 100 - (time.monotonic() - started)), 2)
is_('it refuses too many times', by[REFUSES], state=5, error=6, failures=2, next=-1)
is_('without any answer it is put aside', by[MISSING], state=6, error=3, failures=1, next=-1)
is_('UDP: it says nothing', by[UDP_SILENT], state=lambda n: n in (4, 6), error=2, failures=1)
is_('the good one is not asked before its time', by[GOOD], state=0, failures=0)
check('each one is asked only when it has to be', asked.count('good') == 1 and asked.count('missing') == 1, asked)
ANSWERS['missing'] = ANSWERS['good']
core.admin('pause %d' % number)
paused = {t['address']: t for t in trackers(admin)[1]}
is_('paused: there is no next request', paused[GOOD], next=-1)
core.admin('resume %d' % number)
until(lambda: [by.update((t['address'], t) for t in trackers(admin)[1]), by[MISSING]['last'] >= 0][1], 15, 1)
is_('it works again', by[MISSING], state=0, error=0, text='', failures=0, last=recent, leechers=3, addresses=2)
core.admin('set BT-use_trackers false')
check('the trackers are off', {t['state'] for t in trackers(admin)[1]} == {1})
check('vd: they are off', 'disabled: the trackers are off' in core.admin('vd %d' % number))
for g in admin, owner, friend, stranger, old:
    g.sock.close()
core.stop()
finish()

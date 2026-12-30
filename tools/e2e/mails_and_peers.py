"""useradd, the mails of finished downloads, and the peers given by a tracker"""
import http.server, os, re, socket, socketserver, struct, threading
from core import *

one_host()
SMTP, WEB_FILES, SEED, PEER = 2525, 8099, 7001, 7010
socketserver.ThreadingTCPServer.allow_reuse_address = True
socketserver.ThreadingTCPServer.daemon_threads = True

def serve(address, handler):
    server = socketserver.ThreadingTCPServer(address, handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()

mails = []          # (commands, lines of the message), when it ends
class Smtp(socketserver.StreamRequestHandler):
    def handle(self):
        def answer(line):
            self.wfile.write(line + b'\r\n')
            self.wfile.flush()
        commands, body = [], []
        answer(b'220 test')
        for line in self.rfile:
            line = line.rstrip(b'\r\n')
            commands.append(line)
            if line[:4].upper() == b'DATA':
                answer(b'354 go')
                for line in self.rfile:
                    if line in (b'.\r\n', b'.\n'):
                        break
                    body.append(line)
                answer(b'250 ok')
            elif line[:4].upper() == b'QUIT':
                answer(b'221 bye')
                break
            else:
                answer(b'250 ok')
        mails.append((commands, body))

connections = {}    # of each peer
def listen(name, address):
    server = socket.create_server(address)
    connections[name] = 0
    def run():
        while True:
            server.accept()[0].close()
            connections[name] += 1
    threading.Thread(target=run, daemon=True).start()
PEERS = [('127.0.0.2', PEER), ('0.0.0.0', PEER + 1), (IP, PEER + 2)]
listen('127.0.0.2', PEERS[0])
listen('0.0.0.0', ('127.0.0.1', PEER + 1))
listen('good', PEERS[2])

announced = []
class Web(http.server.BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass
    def do_HEAD(self):
        self.do_GET()
    def do_GET(self):
        path = self.path.split('?')[0]
        if path.startswith('/announce'):
            announced.append(path)
            peers = {'/announce_dict': [{'ip': a, 'port': p, 'peer id': '-XX0001-%012d' % p}
                                        for a, p in PEERS],
                     '/announce_seed': compact_peers([(IP, SEED)])
                     }.get(path, compact_peers(PEERS))
            data = bencode({'interval': 1800, 'complete': 3, 'incomplete': 3, 'peers': peers})
        else:
            data = b'y' * 3000
        self.send_response(200)
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        if self.command == 'GET':
            self.wfile.write(data)

DATA = b'z' * 50000
class Seed(socketserver.StreamRequestHandler):
    """a BitTorrent client with all of DATA, in one piece"""
    def handle(self):
        try:
            handshake = self.rfile.read(68)
            self.wfile.write(b'\x13BitTorrent protocol' + bytes(8) + handshake[28:48] +
                             b'-XX0001-seedseedseed' + struct.pack('>IBB', 2, 5, 0x80) +
                             struct.pack('>IB', 1, 1))
            while True:
                size = self.rfile.read(4)
                if len(size) < 4:
                    break
                message = self.rfile.read(struct.unpack('>I', size)[0])
                if message[:1] == b'\6':
                    piece, pos, n = struct.unpack('>III', message[1:13])
                    self.wfile.write(struct.pack('>IBII', 9 + n, 7, piece, pos) + DATA[pos:pos + n])
        except OSError:
            pass

serve(('127.0.0.1', SMTP), Smtp)
serve((IP, WEB_FILES), Web)
serve((IP, SEED), Seed)
core = Core('core', smtp_server='"127.0.0.1"', smtp_port=str(SMTP), auto_commit='true',
            files={'bittorrent.ini': {'enable_dht': 'false'}}).start()
admin, telnet, web = core.admin, core.telnet, core.web

print('-- useradd')
core.passwords.update(norm='pw1', boss='pw2', grp='pw3')
admin('useradd norm pw1', 'useradd boss pw2 mldonkey', 'useradd grp pw3 none')
for user, is_admin in ('norm', False), ('grp', False), ('boss', True):
    r = telnet(user, 'useradd by_%s x' % user)
    check('%s is %san admin' % (user, '' if is_admin else 'not '),
          ('by_' + user in admin('users')) == is_admin, r)
admin('useradd norm pw9')
core.passwords['norm'] = 'pw9'
r = telnet('norm', 'dllink ed2k://|file|n1.bin|20000000|%s|/' % ('0123456789abcdef' * 2), 'vd')
check('new password, and a normal user can download', 'n1.bin' in r, r)

print('-- mails')
r = web('norm', '/submit?q=usermail+norm+%22a@b.c%0D%0ARCPT%20TO:%3Cevil@x.y%3E%22')
admin('save')
with open(core.path('users.ini')) as f:
    check('address with an end of line', 'evil' not in f.read(), r[-300:])
r = web('norm', '/submit?q=usermail+norm+norm@b.c')
check('normal address', 'norm@b.c' in admin('users'), r[-300:])
telnet('norm', 'http http://%s:%d/file1.bin' % (IP, WEB_FILES))
if check('a mail when a download ends', until(lambda: mails, 60), core.log()[-400:]):
    commands, body = mails[-1]
    check('its text and address', any(b'file1.bin' in l for l in body) and
          any(b'norm@b.c' in c for c in commands), mails[-1])
admin('usermail admin admin@b.c')
before = len(mails)
EVIL = ('x\r\n.\r\nMAIL FROM:<evil@x.y>\r\nRCPT TO:<victim@x.y>\r\nDATA\r\nspam\r\n.\r\nNOOP')
admin('startbt ' + torrent(core.path('evil.torrent'), EVIL,
                           'http://%s:%d/announce_seed' % (IP, WEB_FILES), data=DATA))

print('-- peers')
for kind in 'compact', 'dict':
    admin('startbt ' + torrent(core.path(kind + '.torrent'), 'peer_' + kind,
                               'http://%s:%d/announce_%s' % (IP, WEB_FILES, kind),
                               data=kind.encode() * 999))
until(lambda: {'/announce_compact', '/announce_dict'} <= set(announced)
      and connections['good'] > 1, 60)
# time to connect to the wrong ones
time.sleep(6)
check('the tracker is asked for both', {'/announce_compact', '/announce_dict'} <= set(announced),
      announced)
check('the good peer is used', connections['good'] > 0, connections)
for name in '127.0.0.2', '0.0.0.0':
    check('no connection to the peer ' + name, connections[name] == 0, connections)

print('-- a torrent with SMTP commands in its name')
if check('it is downloaded, with a mail', until(lambda: len(mails) > before, 90),
         admin('vd')[-300:]):
    commands, body = mails[before]
    check('no commands from the name', not any(b'evil' in c for c in commands), commands)
    check('the whole mail arrives', any(b'Host:' in l for l in body) and b'..\r\n' in body, body)
core.stop()
finish()

"""Direct Connect: downloads in both directions with EiskaltDC++, with a simulated hub.
EiskaltDC++ requires encrypted connections if its settings don't say otherwise: the core doesn't
have them."""
import hashlib, json, os, shutil, socket, socketserver, subprocess, sys, threading, time, urllib.request
from core import *

if not shutil.which('eiskaltdcpp-daemon'):
    sys.exit('eiskaltdcpp-daemon is needed (package eiskaltdcpp-daemon)')
inside, other_host = two_hosts()
HUB_IP, HUB_PORT, RPC = '10.99.0.9', 4111, 3121
ip('addr', 'add', HUB_IP + '/32', 'dev', 'lo')

users, talk, lock = {}, [], threading.Lock()
class Hub(socketserver.StreamRequestHandler):
    """an NMDC hub: it sends the messages of each client to the others"""
    def send(self, message):
        try:
            self.wfile.write(message.encode('latin1') + b'|')
        except OSError:
            pass
    def handle(self):
        nick = None
        self.send('$Lock EXTENDEDPROTOCOLtesthubtesthub Pk=test')
        try:
            while True:
                message = b''
                while not message.endswith(b'|'):
                    c = self.rfile.read(1)
                    if not c:
                        return
                    message += c
                message = message[:-1].decode('latin1')
                talk.append((nick, message))
                command, _, args = message.partition(' ')
                with lock:
                    others = [u for n, u in users.items() if n != nick]
                    if command == '$Supports':
                        self.send('$Supports TTHSearch NoGetINFO UserIP2')
                    elif command == '$ValidateNick':
                        nick = args
                        self.info = '$MyINFO $ALL %s $ $1\x01$$0$' % nick
                        users[nick] = self
                        self.send('$HubName test hub')
                        self.send('$Hello ' + nick)
                    elif command == '$GetNickList':
                        self.send('$NickList ' + ''.join(n + '$$' for n in users))
                        for u in users.values():
                            self.send(u.info)
                    elif command == '$MyINFO':
                        self.info = message
                        for u in users.values():
                            u.send(message)
                    elif command == '$Search':
                        for u in others:
                            u.send(message)
                    elif command in ('$ConnectToMe', '$RevConnectToMe'):
                        to = args.split(' ')[0 if command == '$ConnectToMe' else 1]
                        if to in users:
                            users[to].send(message)
                    elif command == '$SR':
                        message, _, to = message.rpartition('\x05')
                        if to in users:
                            users[to].send(message)
        except (OSError, ValueError):
            pass
        finally:
            with lock:
                if users.get(nick) is self:
                    del users[nick]
socketserver.ThreadingTCPServer.allow_reuse_address = True
socketserver.ThreadingTCPServer.daemon_threads = True
threading.Thread(target=socketserver.ThreadingTCPServer((HUB_IP, HUB_PORT), Hub).serve_forever,
                 daemon=True).start()

core = Core('core', IP, client_ip='"%s"' % IP, force_client_ip='true', allowed_ips='["%s";]' % IP,
            auto_commit='true', enable_directconnect='true', enable_donkey='false',
            enable_bittorrent='false', web_infos='[]', verbosity='"ms mc"',
            files={'directconnect.ini': {'client_port': '4444', 'login': 'mldonkey', 'client_write_timeout': '2'}})
top = os.path.dirname(core.dir)
home, share, incoming = (os.path.join(top, d) for d in ('eiskalt', 'share', 'downloads'))
for d in home, share, incoming:
    os.makedirs(d)
sums, magnets = {}, {}
def make(name, directory, size):
    data, path = os.urandom(size), os.path.join(directory, name)
    sums[name] = hashlib.md5(data).hexdigest()
    with open(path, 'wb') as f:
        f.write(data)
    out = subprocess.run([MLD_HASH, path], stdout=subprocess.PIPE, stderr=subprocess.STDOUT).stdout.decode()
    magnets[name] = 'magnet:?xt=urn:tree:tiger:%s&xl=%d&dn=%s' % (
        re.search(r'urn:bitprint:\w+\.(\w{39})', out).group(1), size, name)
def arrived(name, directory):
    try:
        with open(os.path.join(directory, name), 'rb') as f:
            return hashlib.md5(f.read()).hexdigest() == sums[name]
    except OSError:
        return False
# only one from EiskaltDC++: the core searches one file in each minute
# the big one needs more time than client_write_timeout: it must not be cut
SIZES = {'small': 1000, 'big': 40000000}
make('eiskalt_big.bin', share, SIZES['big'])
for kind, size in SIZES.items():
    make('mldonkey_%s.bin' % kind, core.path('incoming/files'), size)

with open(home + '/DCPlusPlus.xml', 'w') as f:
    f.write('''<?xml version="1.0" encoding="utf-8" standalone="yes"?>
<DCPlusPlus><Settings>
<Nick type="string">eiskalt</Nick><DownloadDirectory type="string">%s/</DownloadDirectory>
<ExternalIp type="string">%s</ExternalIp><InPort type="int">3412</InPort>
<UDPPort type="int">3412</UDPPort><IncomingConnections type="int">0</IncomingConnections>
<Slots type="int">5</Slots><AutoSearch type="int">1</AutoSearch>
<RequireTLS type="int">0</RequireTLS>
</Settings><Share><Directory Virtual="share">%s/</Directory></Share></DCPlusPlus>
''' % (incoming, OTHER_IP, share))
eiskalt = subprocess.Popen(inside + ['eiskaltdcpp-daemon', '-v', '-c', home, '-l', home, '-L', OTHER_IP,
                                     '-P', str(RPC)], env=dict(os.environ, HOME=home, LC_ALL='C.UTF-8'),
                           stdout=open(home + '/output.txt', 'w'), stderr=subprocess.STDOUT)
def rpc(method, **params):
    try:
        with urllib.request.urlopen(urllib.request.Request(
                'http://%s:%d/' % (OTHER_IP, RPC), json.dumps(
                    {'jsonrpc': '2.0', 'id': 1, 'method': method, 'params': params}).encode(),
                {'Content-Type': 'application/json'}), timeout=10) as r:
            return r.read().decode(errors='replace')
    except OSError as e:
        return repr(e)
check('EiskaltDC++ starts', until(lambda: 'result' in rpc('show.version'), 20), rpc('show.version'))
core.start()
hub = '%s:%d' % (HUB_IP, HUB_PORT)
rpc('hub.add', huburl='dchub://' + hub, enc='')
core.admin('dcn %s %d' % (HUB_IP, HUB_PORT))
def connected():
    if 'mldonkey' not in users:
        core.admin('c ' + re.search(r'Connect +(\d+)\]', core.admin('vma')).group(1))
    return {'mldonkey', 'eiskalt'} <= set(users)
check('both are in the hub', until(connected, 40, 2), (list(users), core.admin('vma'), rpc('hub.list'), talk[-9:]))
# it starts without making them
rpc('hash.pause')
rpc('share.refresh')
check('EiskaltDC++ has the hashes of its files', until(
    lambda: '"filesleft":0' in rpc('hash.status') and '38.' in rpc('share.list'), 30),
    (rpc('hash.status'), rpc('share.list')))
check('MLDonkey has the hashes of its files', until(
    lambda: core.log().count('New shared file (') == len(SIZES), 60),
    core.admin('dcshared'))

start = time.monotonic()
for name in sums:
    if name.startswith('eiskalt'):
        core.admin('dllink ' + magnets[name])
    else:
        rpc('magnet.add', magnet=magnets[name], directory=incoming + '/')
        # it searches its queue by itself only once every some minutes
        rpc('search.send', searchstring=magnets[name].split(':')[4].split('&')[0], searchtype=8,
            sizemode=0, sizetype=0, size=0, huburls='')
        time.sleep(1)
until(lambda: all(arrived(n, incoming if n.startswith('mldonkey') else core.path('incoming/files'))
                  for n in sums), 150, 1)
print('     %d s' % (time.monotonic() - start))
for name in sums:
    mine = name.startswith('eiskalt')
    check('%s from %s' % (name, 'EiskaltDC++' if mine else 'MLDonkey'),
          arrived(name, core.path('incoming/files') if mine else incoming),
          (core.admin('vd')[-300:], rpc('queue.list')[-300:]))
totals = core.totals()
check('the totals have what was sent and received', totals.get('Direct Connect') == totals.get(None) ==
      (sum(SIZES.values()), SIZES['big']), totals)
core.stop()
check('EiskaltDC++: still running', eiskalt.poll() is None)
eiskalt.terminate()
finish()

"""BitTorrent: the exchange of peers (PEX) with libtorrent (qBittorrent, Deluge) and Transmission.
The tracker tells the core only about one client, and the others only about the core"""
import http.server, json, threading, urllib.parse
from core import *

if subprocess.run([sys.executable, '-c', 'import libtorrent']).returncode != 0 \
        or not shutil.which('transmission-daemon'):
    sys.exit('needed: packages python3-libtorrent and transmission-daemon, transmission-cli')
inside, other_host = two_hosts()
SEED, LEECH, TRANSMISSION = '10.99.0.11', '10.99.0.12', '10.99.0.13'
SEED_PORT, LEECH_PORT, TRANSMISSION_PORT = 6891, 6892, 6893
for a in SEED, LEECH, TRANSMISSION:
    subprocess.run(inside + ['ip', 'addr', 'add', a + '/24', 'dev', 'mld1'], check=True)
SIZE = 6000000
asked = []

class Tracker(http.server.BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass
    def do_GET(self):
        query = urllib.parse.parse_qs(self.path.split('?')[1], encoding='latin-1')
        if 'port' not in query:     # a scrape
            return self.send_error(404)
        port = int(query['port'][0])
        asked.append(port)
        peers = {6882: [(SEED, SEED_PORT)], TRANSMISSION_PORT: [(IP, 6882)]}.get(port, [])
        answer = bencode({'interval': 1800, 'peers': compact_peers(peers)})
        self.send_response(200)
        self.send_header('Content-Length', str(len(answer)))
        self.end_headers()
        self.wfile.write(answer)
threading.Thread(target=http.server.ThreadingHTTPServer((IP, 7100), Tracker).serve_forever, daemon=True).start()

core = Core('core', IP, allowed_ips='["%s";]' % IP, auto_commit='true',
            files={'bittorrent.ini': {'client_port': '6882', 'dht_port': '0'}})
top = os.path.dirname(core.dir)
for d in 'seed', 'leech', 'transmission':
    os.mkdir(os.path.join(top, d))
name = os.path.join(top, 'seed', 'pex.bin')
with open(name, 'wb') as f:
    f.write(os.urandom(SIZE))
torrent = os.path.join(top, 'pex.torrent')
subprocess.run(['transmission-create', '-o', torrent, '-t', 'http://%s:7100/announce' % IP, name],
               check=True, stdout=subprocess.DEVNULL)

# the one that has it all sends slowly: the download has to last some minutes
LIBTORRENT = '''
import json, libtorrent as lt, sys, time
torrent, directory, address, port, limit, other = json.loads(sys.argv[1])
s = lt.session({'listen_interfaces': '%s:%d' % (address, port), 'outgoing_interfaces': address,
                'enable_dht': False, 'enable_lsd': False, 'enable_upnp': False, 'enable_natpmp': False,
                'enable_outgoing_utp': False, 'enable_incoming_utp': False})
h = s.add_torrent({'ti': lt.torrent_info(torrent), 'save_path': directory})
h.set_upload_limit(limit)
while True:
    if other and not any(p.ip[0] == other[0] for p in h.get_peer_info()):
        h.connect_peer(tuple(other))
    print(json.dumps([[p.ip[0], p.ip[1], bool(p.source & lt.peer_info.pex)] for p in h.get_peer_info()]), flush=True)
    time.sleep(1)
'''
def libtorrent(directory, address, port, limit, other):
    log = open(os.path.join(top, directory + '.txt'), 'w')
    return subprocess.Popen(inside + [sys.executable, '-c', LIBTORRENT, json.dumps(
        [torrent, os.path.join(top, directory), address, port, limit, other])], stdout=log, stderr=subprocess.STDOUT)
def seen(directory):
    """the peers that a libtorrent had at any moment"""
    with open(os.path.join(top, directory + '.txt')) as f:
        lines = f.read().splitlines()
    try:
        return {tuple(p) for l in lines if l.startswith('[') for p in json.loads(l)}
    except ValueError:
        return set()
def hosts(directory):
    return {p[0] for p in seen(directory)}

programs = [libtorrent('seed', SEED, SEED_PORT, 15000, None),
            libtorrent('leech', LEECH, LEECH_PORT, 15000, [SEED, SEED_PORT])]
check('the two libtorrent are connected', until(lambda: SEED in hosts('leech'), 40), seen('leech'))
core.start()
core.admin('startbt ' + torrent)
check('the core connects with the one of the tracker', until(lambda: IP in hosts('seed'), 40), seen('seed'))
start = time.monotonic()
# the other one could find the core too: then it connects to its port
check('libtorrent tells the core about the other one, and the core connects with it', until(
    lambda: any(p[0] == IP and p[1] != 6882 for p in seen('leech')), 100), (seen('leech'), asked))
print('     %d s' % (time.monotonic() - start))

settings = os.path.join(top, 'transmission-settings')
os.mkdir(settings)
with open(settings + '/settings.json', 'w') as f:
    json.dump({'download-dir': os.path.join(top, 'transmission'), 'peer-port': TRANSMISSION_PORT,
               'bind-address-ipv4': TRANSMISSION, 'dht-enabled': False, 'lpd-enabled': False, 'pex-enabled': True,
               'port-forwarding-enabled': False, 'rpc-port': 9091, 'rpc-whitelist-enabled': False,
               'utp-enabled': False, 'encryption': 1}, f)
programs.append(subprocess.Popen(inside + ['transmission-daemon', '-f', '-g', settings, '--log-level=debug'],
                                 stdout=open(top + '/transmission.txt', 'w'), stderr=subprocess.STDOUT))
def remote(*args):
    return subprocess.run(['transmission-remote', OTHER_IP + ':9091', *args],
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT).stdout.decode()
check('Transmission starts', until(lambda: 'Sum:' in remote('-l'), 20), remote('-l'))
remote('-a', torrent)
start = time.monotonic()
known = until(lambda: (lambda l: l if IP in l else '')(remote('-t', '1', '-ip')), 40)
check('Transmission connects with the core', known, (remote('-t', '1', '-i'), asked))
check('the core tells it about the others', until(
    lambda: {SEED, LEECH} & set(re.findall(r'10\.99\.0\.1[12]', remote('-t', '1', '-ip'))), 90), remote('-t', '1', '-ip'))
print('     %d s' % (time.monotonic() - start))
check('the core is the only one that the tracker gives to Transmission', TRANSMISSION_PORT in asked, asked)
core.stop()
for p in programs:
    check('%s: still running' % p.args[len(inside)], p.poll() is None)
    p.terminate()
finish()

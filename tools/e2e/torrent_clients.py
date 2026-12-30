"""Torrents in both directions with libtorrent (qBittorrent, Deluge) and Transmission"""
import glob, hashlib, json, os, shutil, subprocess, sys, time
from core import *

if subprocess.run([sys.executable, '-c', 'import libtorrent']).returncode != 0 \
        or not shutil.which('transmission-daemon'):
    sys.exit('needed: packages python3-libtorrent and transmission-daemon, transmission-cli')
inside, other_host = two_hosts()
TRACKER = 'http://%s:6881/announce' % IP
core = Core('core', IP, client_ip='"%s"' % IP, force_client_ip='true', verbosity='"ms"',
            allowed_ips='["%s";]' % IP, auto_commit='true',
            files={'bittorrent.ini': {'client_port': '6882', 'tracker_port': '6881',
                                      'enable_dht': 'false', 'use_trackers': 'true',
                                      'min_tracker_reask_interval': '30',
                                      'tracker_force_local_torrents': 'false'}})
top = os.path.dirname(core.dir)
sums = {}
def make(name, directory, size=3000000):
    data = os.urandom(size)
    sums[name] = hashlib.md5(data).hexdigest()
    os.makedirs(directory, exist_ok=True)
    with open(os.path.join(directory, name), 'wb') as f:
        f.write(data)
def arrived(name, directory):
    try:
        with open(os.path.join(directory, name), 'rb') as f:
            return hashlib.md5(f.read()).hexdigest() == sums[name]
    except OSError:
        return False
CLIENTS = 'libtorrent', 'transmission'
directories = {c: os.path.join(top, c) for c in CLIENTS}
for c in CLIENTS:
    for kind in 'torrent', 'magnet':
        make('%s_to_%s_%s.bin' % ('mldonkey', c, kind), core.path('incoming/files'))
        make('%s_to_%s_%s.bin' % (c, 'mldonkey', kind), directories[c])
core.start()

def torrent_of_core(name):
    core.admin('compute_torrent incoming/files/' + name)
    return until(lambda: glob.glob(core.path('torrents/seeded/*%s*.torrent' % name[:-4])), 20)[0]
def info_hash(path):
    with open(path, 'rb') as f:
        return hashlib.sha1(bencode(bdecode(f.read())[0][b'info'])).hexdigest()
def link(path):
    return 'magnet:?xt=urn:btih:%s&tr=%s' % (info_hash(path), TRACKER)
def make_torrent(client, name):
    path = os.path.join(top, name + '.torrent')
    subprocess.run(['transmission-create', '-o', path, '-t', TRACKER,
                    os.path.join(directories[client], name)], check=True, stdout=subprocess.DEVNULL)
    return path
theirs = {c: {k: make_torrent(c, '%s_to_mldonkey_%s.bin' % (c, k)) for k in ('torrent', 'magnet')}
          for c in CLIENTS}
ours = {c: {k: torrent_of_core('mldonkey_to_%s_%s.bin' % (c, k)) for k in ('torrent', 'magnet')}
        for c in CLIENTS}
# the others ask the tracker once every 10 minutes: the core has to be there before
check('the core seeds its torrents', until(
    lambda: core.log().count('Tracker sending') >= 4, 90), core.log()[-500:])

LIBTORRENT = '''
import json, libtorrent as lt, sys, time
directory, files, links = json.loads(sys.argv[1])
s = lt.session({'listen_interfaces': '%s:6891', 'enable_dht': False, 'enable_lsd': False,
                'enable_upnp': False, 'enable_natpmp': False, 'alert_mask': lt.alert.category_t.all_categories})
for f in files:
    s.add_torrent({'ti': lt.torrent_info(f), 'save_path': directory})
for l in links:
    p = lt.parse_magnet_uri(l)
    p.save_path = directory
    s.add_torrent(p)
while True:
    for a in s.pop_alerts():
        if 'peer' in type(a).__name__ or 'tracker' in type(a).__name__ or 'metadata' in type(a).__name__:
            print(type(a).__name__, a.message(), flush=True)
    time.sleep(.2)
''' % OTHER_IP
lt = subprocess.Popen(inside + [sys.executable, '-c', LIBTORRENT, json.dumps(
    [directories['libtorrent'], list(theirs['libtorrent'].values()) + [ours['libtorrent']['torrent']],
     [link(ours['libtorrent']['magnet'])]])],
    stdout=open(top + '/libtorrent.txt', 'w'), stderr=subprocess.STDOUT)

settings = os.path.join(top, 'transmission-settings')
os.mkdir(settings)
with open(settings + '/settings.json', 'w') as f:
    # with uTP it takes minutes to try TCP, the only one that the core has
    json.dump({'download-dir': directories['transmission'], 'peer-port': 6892, 'dht-enabled': False,
               'lpd-enabled': False, 'port-forwarding-enabled': False, 'rpc-port': 9091,
               'rpc-whitelist-enabled': False, 'utp-enabled': False, 'encryption': 1,
               'ratio-limit-enabled': False,
               # write the parts at once: it can keep a finished download in memory for a minute
               'cache-size-mb': 0}, f)
tr = subprocess.Popen(inside + ['transmission-daemon', '-f', '-g', settings, '--log-level=debug'],
                      stdout=open(top + '/transmission.txt', 'w'), stderr=subprocess.STDOUT)
def remote(*args):
    return subprocess.run(['transmission-remote', OTHER_IP + ':9091', *args],
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT).stdout.decode()
check('Transmission starts', until(lambda: 'Sum:' in remote('-l'), 20), remote('-l'))
for t in list(theirs['transmission'].values()) + [ours['transmission']['torrent'],
                                                link(ours['transmission']['magnet'])]:
    remote('-a', t)

# and in the other direction they have to be there before the core asks
def announced():
    log = core.log()
    return all(re.search('info_hash: %s\\n.*peer_id: %s' % (info_hash(t).upper(), id), log)
               for c, id in (('libtorrent', '2D4C54'), ('transmission', '2D5452'))
               for t in theirs[c].values())
check('the others seed their torrents', until(announced, 40), core.log()[-500:])

start = time.monotonic()
for c in CLIENTS:
    shutil.copy(theirs[c]['torrent'], core.path('incoming/%s.torrent' % c))
    core.admin('startbt ' + theirs[c]['torrent'], 'dllink ' + link(theirs[c]['magnet']))
def missing():
    return [n for n in sums if not arrived(
        n, core.path('incoming/files') if '_to_mldonkey_' in n else directories[n.split('_')[2]])]
until(lambda: not missing(), 150, 1)
print('     %d s' % (time.monotonic() - start))
for n in sums:
    check(n[:-4].replace('_', ' '), n not in missing(), (core.admin('vd')[-500:], remote('-l')[-700:]))
core.stop()
for p in lt, tr:
    check('%s: still running' % p.args[len(inside)], p.poll() is None)
    p.terminate()
finish()

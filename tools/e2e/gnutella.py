"""Gnutella: finds the first host with a simulated web cache, searches, and downloads in both
directions with gtk-gnutella. The core needs --enable-gnutella."""
import hashlib, http.server, os, shutil, subprocess, sys, threading, time
from core import *

GTKG = os.environ.get('GTK_GNUTELLA') or shutil.which('gtk-gnutella')
if not GTKG:
    sys.exit('gtk-gnutella is needed, in the path or in GTK_GNUTELLA (built with --topless)')
inside, other_host = two_hosts()
CACHE, PORT, GTKG_PORT = '10.99.0.9', 6346, 6350
ip('addr', 'add', CACHE + '/32', 'dev', 'lo')

asked, asked_here = [], []
class Cache(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        (asked if self.server.server_address[0] == CACHE else asked_here).append(self.path)
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b'H|%s:%d|120\r\nI|access|period|3600\r\n' % (OTHER_IP.encode(), GTKG_PORT))
    def log_message(self, *args):
        pass
threading.Thread(target=http.server.ThreadingHTTPServer((CACHE, 8000), Cache).serve_forever,
                 daemon=True).start()

# a cache with a name of this host: nothing must ask it
threading.Thread(target=http.server.ThreadingHTTPServer(('127.0.0.1', 8001), Cache).serve_forever,
                 daemon=True).start()

core = Core('core', IP, client_ip='"%s"' % IP, force_client_ip='true', allowed_ips='["%s";]' % IP,
            auto_commit='true', enable_gnutella='true', enable_gnutella2='false', enable_donkey='false',
            enable_bittorrent='false', verbosity='"mc ms mr verb"',
            files={'gnutella.ini': {'client_port': str(PORT), 'hostfiles': '["http://%s:8000/";"http://localhost:8001/";]' % CACHE}})
top = os.path.dirname(core.dir)
home, share, downloads = (os.path.join(top, d) for d in ('gtkg', 'share', 'downloads'))
for d in home, share, downloads, downloads + '/tmp', downloads + '/bad':
    os.makedirs(d)
sums, sha1 = {}, {}
def make(name, directory, size):
    data, path = os.urandom(size), os.path.join(directory, name)
    sums[name] = hashlib.md5(data).hexdigest()
    with open(path, 'wb') as f:
        f.write(data)
    out = subprocess.run([MLD_HASH, path], stdout=subprocess.PIPE, stderr=subprocess.STDOUT).stdout.decode()
    sha1[name] = re.search(r'urn:bitprint:(\w{32})\.', out).group(1)
def arrived(name, directory):
    try:
        with open(os.path.join(directory, name), 'rb') as f:
            return hashlib.md5(f.read()).hexdigest() == sums[name]
    except OSError:
        return False
SIZES = {'small': 1000, 'big': 5000000}
for kind, size in SIZES.items():
    make('gtkgnut-%s.bin' % kind, share, size)
    make('mldonkey-%s.bin' % kind, core.path('incoming/files'), size)

with open(home + '/config_gnet', 'w') as f:
    f.writelines('%s = %s\n' % v for v in {
        'configured_peermode': 2, 'allow_private_network_connection': 'TRUE',
        'listen_port': GTKG_PORT, 'force_local_ip': 'TRUE', 'forced_local_ip': '"%s"' % OTHER_IP,
        'shared_dirs': '"%s"' % share, 'store_downloading_files_to': '"%s/tmp"' % downloads,
        'move_downloading_files_to': '"%s"' % downloads, 'move_corrupted_files_to': '"%s/bad"' % downloads,
        'enable_dht': 'FALSE', 'enable_g2': 'FALSE',
        'allow_firewalled_ultra': 'TRUE'}.items())
# it refuses to run as root
nobody = inside + ['setpriv', '--reuid=65534', '--regid=65534', '--clear-groups']
for d, _, names in list(os.walk(home)) + list(os.walk(share)) + list(os.walk(downloads)):
    for path in [d] + [os.path.join(d, n) for n in names]:
        os.chown(path, 65534, 65534)
env = dict(os.environ, HOME=home, GTK_GNUTELLA_DIR=home, LC_ALL='C.UTF-8')
gtkg = subprocess.Popen(nobody + [GTKG, '--topless', '--no-supervise', '--no-restart'], env=env,
                        stdin=subprocess.DEVNULL, stdout=open(home + '/output.txt', 'w'), stderr=subprocess.STDOUT)
def shell(*commands):
    try:
        return subprocess.run(nobody + [GTKG, '--shell'], env=env, input='\n'.join(commands + ('quit', '')).encode(),
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=10).stdout.decode(errors='replace')
    except subprocess.TimeoutExpired as e:
        return 'timeout'
if not check('gtk-gnutella starts', until(lambda: 'Mode' in shell('status'), 30, 1), shell('status')):
    finish()
start = time.monotonic()
core.start()
check('the core asks the web cache', until(lambda: asked, 30))
if not check('it connects', until(lambda: re.search(r'gtk-gnutella.*\n.*Connected', core.admin('vma')), 90, 2),
      (core.admin('vma'), shell('nodes'))):
    finish()
print('     %d s' % (time.monotonic() - start))
# only once: the ultrapeers ignore a search that is repeated
core.admin('s gtkgnut')
check('its search finds the files', until(
    lambda: core.admin('vr').count('gtkgnut-') >= len(SIZES), 20, 1), core.admin('vr'))
results = core.admin('vr')
core.telnet('admin', 'vr', *('d ' + n for n in re.findall(r'\[ *(\d+)\][^\n]*gtkgnut-', results)))
for name in sums:
    if name.startswith('mldonkey'):
        shell('download add magnet:?xt=urn:sha1:%s&dn=%s&xl=%d&xs=http://%s:%d/uri-res/N2R?urn:sha1:%s'
              % (sha1[name], name, SIZES[name[9:-4]], IP, PORT, sha1[name]))
until(lambda: all(arrived(n, downloads if n.startswith('mldonkey') else core.path('incoming/files'))
                  for n in sums), 100, 1)
print('     %d s' % (time.monotonic() - start))
for name in sums:
    mine = name.startswith('gtkgnut')
    check('%s from %s' % (name, 'gtk-gnutella' if mine else 'MLDonkey'),
          arrived(name, core.path('incoming/files') if mine else downloads),
          (core.admin('vd')[-300:], shell('downloads')[-300:]))
check('the tigertree of gtk-gnutella is used', '[TTR] set_verifier' in core.log())

# with our tigertree, gtk-gnutella only downloads again the block that was wrong
name = 'mldonkey-damaged.bin'
make(name, core.path('incoming/files'), 5000000)
path = core.path('incoming/files/' + name)
core.admin('reshare')
def hashed():
    return any(sha1[name] in f for f in os.listdir(core.path('ttr')))
check('the new file is shared', until(hashed, 60, 1), core.admin('upstats')[-500:])
time.sleep(1)
def write(data):
    """without a change of the date, or the core would not share it anymore"""
    times = os.stat(path)
    with open(path, 'r+b') as f:
        f.seek(2500000)
        good = f.read(10)
        f.seek(2500000)
        f.write(data)
    os.utime(path, ns=(times.st_atime_ns, times.st_mtime_ns))
    return good
good = write(b'0123456789')
def gtkg_log():
    with open(home + '/output.txt', errors='replace') as f:
        return f.read()
magnet = 'download add magnet:?xt=urn:sha1:%s&dn=%s&xl=%d&xs=http://%s:%d/uri-res/N2R?urn:sha1:%s' % (
    sha1[name], name, 5000000, IP, PORT, sha1[name])
shell(magnet)
check('gtk-gnutella finds the wrong block', until(lambda: 'TTH tree sweep: bad slice' in gtkg_log(), 60),
      (shell('downloads'), gtkg_log()[-1500:]))
# the second time that it is wrong, it forgets the source
until(lambda: 'No sources' in shell('downloads'), 20)
kept = re.search(re.escape(name) + r'"[\s\S]*?Done: (\d+)%', shell('downloads'))
check('it keeps the other blocks', kept and 75 <= int(kept.group(1)) < 100, shell('downloads'))
write(good)
shell(magnet)
check('and gets it again', until(lambda: arrived(name, downloads), 60), (shell('downloads'), gtkg_log()[-1500:]))
bad = set(re.findall(r'bad slice #(\d+)', gtkg_log()))
check('only that one', len(bad) == 1, gtkg_log()[-1500:])
# the caches are asked one by one
check('the one with a name of this host has its turn', until(lambda: 'hostfile http://localhost:8001/' in core.log(), 130))
time.sleep(1)
check('and gets nothing', asked_here == [], asked_here)
core.stop()
check('gtk-gnutella: still running', gtkg.poll() is None)
gtkg.terminate()
finish()

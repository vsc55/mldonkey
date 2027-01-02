"""Downloads from one core to another in a different network namespace"""
import functools, glob, hashlib, http.server, os, re, shutil, subprocess, threading, time
from core import *

inside, other_host = two_hosts()
BLOCK = 9728000
# files of an exact number of eDonkey blocks have one more hash, of an empty block
SIZES = {'small': 1000, 'one_block': BLOCK, 'two_blocks': 2 * BLOCK,
         'two_and_a_part': 2 * BLOCK + 12345, 'torrent': 5000000, 'magnet': 3000000, 'web': 700000}

def core(name, ip, inside=()):
    return Core(name, ip, inside, client_ip='"%s"' % ip, force_client_ip='true',
                allowed_ips='["%s";]' % IP, auto_commit='true',
                files={'donkey.ini': {'port': '4662', 'update_server_list_server': 'false'},
                       'bittorrent.ini': {'client_port': '6882', 'tracker_port': '6881',
                                          'dht_port': '0', 'use_trackers': 'true',
                                          'min_tracker_reask_interval': '30'}})
seller, buyer = core('from', IP), core('to', OTHER_IP, inside)

web_dir = seller.path('web')
os.mkdir(web_dir)
md5 = {}
for name, size in SIZES.items():
    data = os.urandom(size)
    md5[name] = hashlib.md5(data).hexdigest()
    with open(web_dir + '/web.bin' if name == 'web' else
              seller.path('incoming/files/%s.bin' % name), 'wb') as f:
        f.write(data)

# a torrent with two files that have the same name on the disk, and its tracker
PIECE, pair = 262144, [os.urandom(400000), os.urandom(300000)]
os.makedirs(seller.path('incoming/directories/pair'))
os.makedirs(seller.path('torrents/seeded'))
for name, data in zip(('a_b.bin', 'a_b (1).bin'), pair):
    with open(seller.path('incoming/directories/pair/' + name), 'wb') as f:
        f.write(data)
info = {'name': 'pair', 'piece length': PIECE, 'pieces': b''.join(
            hashlib.sha1(b''.join(pair)[n:n + PIECE]).digest() for n in range(0, 700000, PIECE)),
        'files': [{'length': len(data), 'path': [name]} for name, data in zip(('a/b.bin', 'a\\b.bin'), pair)]}
for file in web_dir + '/pair.torrent', seller.path('torrents/seeded/pair.torrent'):
    with open(file, 'wb') as f:
        f.write(bencode({'announce': 'http://%s:8099/announce' % IP, 'info': info}))
with open(web_dir + '/announce', 'wb') as f:
    f.write(bencode({'interval': 30, 'min interval': 30, 'peers': compact_peers([(IP, 6882)])}))

class Web(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass
threading.Thread(target=http.server.ThreadingHTTPServer(
    (IP, 8099), functools.partial(Web, directory=web_dir)).serve_forever, daemon=True).start()

seller.start()
buyer.start()
def make_torrent(name):
    seller.admin('compute_torrent incoming/files/%s.bin' % name)
    found = until(lambda: glob.glob(seller.path('torrents/seeded/*%s*.torrent' % name)), 20)
    check('the torrent of %s is made' % name, found, os.listdir(seller.path('torrents/seeded')))
    return found[0]
shutil.copy(make_torrent('torrent'), web_dir + '/torrent.torrent')
with open(make_torrent('magnet'), 'rb') as f:
    info_hash = hashlib.sha1(bencode(bdecode(f.read())[0][b'info'])).hexdigest()
shared = lambda: seller.log().count('New shared file') >= len(SIZES) - 1
check('the files are shared', until(shared, 60), seller.log()[-600:])

links = []
for name in 'small', 'one_block', 'two_blocks', 'two_and_a_part':
    out = subprocess.run([MLD_HASH, '-hash', 'ed2k', seller.path('incoming/files/%s.bin' % name)],
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT).stdout.decode()
    links.append('dllink ed2k://|file|%s.bin|%d|%s|/|sources,%s:4662|/' % (
        name, SIZES[name], re.findall('[0-9A-Fa-f]{32}', out)[-1], IP))
start = time.monotonic()
buyer.admin(*links, 'startbt http://%s:8099/torrent.torrent' % IP, 'startbt http://%s:8099/pair.torrent' % IP,
            'dllink magnet:?xt=urn:btih:%s&tr=http://%s:6881/announce' % (info_hash, IP),
            'http http://%s:8099/web.bin' % IP)

def arrived():
    result = {}
    for file in glob.glob(buyer.path('incoming/files/*.bin')):
        with open(file, 'rb') as f:
            result[os.path.basename(file)[:-4]] = hashlib.md5(f.read()).hexdigest()
    return result
def both():
    """the files of the torrent with two equal names"""
    found = {}
    for name in glob.glob(buyer.path('incoming/directories/pair/*')):
        with open(name, 'rb') as f:
            found[os.path.basename(name)] = f.read()
    return found == {'a_b.bin': pair[0], 'a_b (1).bin': pair[1]}
until(lambda: len(arrived()) == len(SIZES) and both(), 150, 2)
result = arrived()
totals = buyer.totals()
check('the total of the downloads by HTTP', totals.get('FileTP') == (0, SIZES['web']), totals)
check('the total of all the networks', totals.get(None) == tuple(
    sum(v[i] for n, v in totals.items() if n) for i in (0, 1)) and totals[None][1] >= sum(SIZES.values()), totals)
totals = seller.totals()
check('the total of the uploads', totals.get(None, (0, 0))[0] >= sum(SIZES.values()) - SIZES['web'], totals)
print('     %d of %d files in %d s' % (len(result), len(SIZES), time.monotonic() - start))
for name in SIZES:
    check('%s: the same file arrives' % name, result.get(name) == md5[name],
          (result.get(name), buyer.admin('vd')[-500:]))

check('two files with the same name in a torrent', both(),
      (glob.glob(buyer.path('incoming/directories/*/*')), buyer.admin('vd')[-500:]))

def number(name):
    lines = [l for l in buyer.admin('vd').splitlines() if name in l]
    return lines and re.search(r'\[\w+ *(\d+) *\]', lines[0]).group(1)
shutil.copy(web_dir + '/web.bin', web_dir + '/cancelled.bin')
buyer.admin('set auto_commit false', 'http http://%s:8099/cancelled.bin' % IP)
finished = until(lambda: re.search('Downloaded 1 files', buyer.admin('vd')), 60)
check('a finished download waits', finished, buyer.admin('vd')[-500:])
num = number('cancelled.bin')
answer = buyer.admin('cancel %s' % num, 'confirm yes', 'vd')
check('it can be cancelled', 'Files to be cancelled' in answer and 'Downloaded 0 files' in answer,
      answer)
check('its data is gone', not [f for f in os.listdir(buyer.path('temp')) if f != 'web_infos'],
      os.listdir(buyer.path('temp')))
for url in 'gopher://%s:8099/web.bin' % IP, 'nothing':
    answer = buyer.admin('http ' + url)
    check('%s: refused' % url.split(':')[0], 'Unknown URL protocol' in answer and 'started' not in answer, answer)
answer = buyer.admin('vd')
check('and there is no download', not re.search(r'\[\w+ *\d+ *\]', answer), answer)
buyer.stop()
seller.stop()
other_host.stdin.close()
finish()

"""the tracker of the core: its counters are the ones of its list of peers"""
import urllib.parse, urllib.request
from core import *

one_host()
TRACKER = 6881
core = Core('tracker', files={'bittorrent.ini': {
    'dht_port': '0', 'tracker_port': str(TRACKER), 'tracker_force_local_torrents': 'false'}}).start()
HASH = b'h' * 20

def ask(page, **args):
    url = 'http://127.0.0.1:%d/%s?%s' % (TRACKER, page, urllib.parse.urlencode(args))
    return bdecode(urllib.request.urlopen(url, timeout=10).read())[0]

def announce(peer, left, event='', torrent=HASH):
    return ask('announce', info_hash=torrent, peer_id=peer * 20, port=7000, key='k',
               uploaded=0, downloaded=0, left=left, event=event)

def counters(torrent=HASH):
    """complete, incomplete and downloaded, in the scrape"""
    files = ask('scrape')[b'files']
    if isinstance(files, list):     # the format of 3.2.2
        files = {k: v for f in files for k, v in f.items()}
    f = files[torrent]
    return f[b'complete'], f[b'incomplete'], f[b'downloaded']

def step(what, expected, *args):
    answer = announce(*args)
    check(what, b'failure reason' not in answer and counters() == expected, (answer, counters()))

step('a client that starts', (0, 1, 0), 'a', 1000, 'started')
step('one that has it all', (1, 1, 0), 'b', 0, 'started')
step('one with 4 GB left', (1, 2, 0), 'c', 1 << 32, 'started')
step('the first one finishes', (2, 1, 1), 'a', 0, 'completed')
step('it says it again', (2, 1, 1), 'a', 0, 'completed')
step('one that finished without saying it', (3, 0, 1), 'c', 0)
step('one that wants more files of the torrent', (2, 1, 1), 'c', 500)
step('one that the tracker did not know finishes', (3, 1, 2), 'd', 0, 'completed')
step('one leaves', (2, 1, 2), 'd', 0, 'stopped')
step('one leaves with another number of bytes', (2, 0, 2), 'c', 0, 'stopped')
step('one that the tracker did not know leaves', (2, 0, 2), 'e', 1000, 'stopped')
announce('a', 1000, 'started', b'g' * 20)
files = ask('scrape')[b'files']
check('the scrape is a dictionary of torrents, in order', isinstance(files, dict) and list(files) == [b'g' * 20, HASH], files)
answer = announce('a', 0)
check('the answer has the same counters', (answer[b'complete'], answer[b'incomplete'], answer[b'downloaded']) == (2, 0, 2)
      and len(answer[b'peers']) == 2, answer)
core.stop()
finish()

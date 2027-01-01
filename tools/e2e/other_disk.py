"""The temp and incoming directories are in different file systems: a finished download is copied.
If that fails nothing is lost, and it can be tried again"""
import base64, http.server, threading
from core import *

MB = 1 << 20
one_host()
single = os.urandom(3 * MB)
files = {'a.txt': b'a' * 1000, 'sub/big.bin': os.urandom(3 * MB), 'sub/z.txt': b'z' * 2000}

class Web(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header('Content-Length', str(len(single)))
        self.end_headers()
        if self.command == 'GET':
            self.wfile.write(single)
    do_HEAD = do_GET
    def log_message(self, *args):
        pass
threading.Thread(target=http.server.ThreadingHTTPServer((IP, 8000), Web).serve_forever, daemon=True).start()

# the signal of a file that is too big would end the core: only the error
core = Core('core', inside=['env', '--ignore-signal=XFSZ'], auto_commit='false',
            files={'bittorrent.ini': {'dht_port': '0', 'use_trackers': 'false'}})
incoming = core.path('incoming')
subprocess.run(['mount', '-t', 'tmpfs', 'tmpfs', incoming], check=True)
os.makedirs(incoming + '/files')
core.start()

def limit(size):
    """of the files that the core writes: a full disk, that it can't see before"""
    subprocess.run(['prlimit', '--pid', str(core.process.pid), '--fsize=%s:' % size], check=True)

def tree(directory):
    """{name: data} of its files, and None for the directories"""
    result = {}
    for top, dirs, names in os.walk(directory):
        for name in dirs:
            result[os.path.relpath(os.path.join(top, name), directory)] = None
        for name in names:
            with open(os.path.join(top, name), 'rb') as f:
                result[os.path.relpath(os.path.join(top, name), directory)] = f.read()
    return result

def finished():
    return 'Downloaded 1 files' in core.admin('vd')

def moved(what, temp, there, wanted):
    """first with an error, and then without it"""
    print('--- ' + what)
    check('the download ends', until(finished, 30), core.admin('vd'))
    before = tree(temp) if os.path.isdir(temp) else open(temp, 'rb').read()
    limit(MB)
    answer = core.admin('commit')
    check('the error is told', 'File too large' in answer, answer)
    check('the download is still there', finished(), core.admin('vd'))
    check('and all its data', os.path.exists(temp)
          and (tree(temp) if os.path.isdir(temp) else open(temp, 'rb').read()) == before, os.listdir(core.path('temp')))
    left = [n for n in tree(incoming) if os.path.basename(there) in n or n.startswith('files/.')]
    check('nothing is left in incoming', not left, left)
    limit('unlimited')
    answer = core.admin('commit')
    def arrived():
        return os.path.exists(there) and not finished()
    check('the next time it arrives', until(arrived, 30), (answer[-300:], list(tree(incoming))))
    got = tree(there) if os.path.isdir(there) else open(there, 'rb').read()
    check('with its data', got == wanted)
    check('the temp file is removed', not os.path.exists(temp), os.listdir(core.path('temp')))

core.admin('http http://%s:8000/single.bin' % IP)
def temp_file():
    return [n for n in os.listdir(core.path('temp')) if os.path.getsize(core.path('temp/' + n)) == len(single)]
check('the temp file is complete', until(temp_file, 30), os.listdir(core.path('temp')))
moved('a file', core.path('temp/' + temp_file()[0]), incoming + '/files/single.bin', single)

data, PIECE = b''.join(files.values()), 262144
info = {'name': 'several', 'piece length': PIECE,
        'pieces': b''.join(hashlib.sha1(data[i:i + PIECE]).digest() for i in range(0, len(data), PIECE)),
        'files': [{'length': len(d), 'path': n.split('/')} for n, d in files.items()]}
with open(core.path('several.torrent'), 'wb') as f:
    f.write(bencode({'announce': 'http://%s:9/announce' % IP, 'info': info}))
temp = core.path('temp/BT-' + base64.b32encode(hashlib.sha1(bencode(info)).digest()).decode())
for name, d in files.items():
    os.makedirs(os.path.dirname(os.path.join(temp, name)), exist_ok=True)
    with open(os.path.join(temp, name), 'wb') as f:
        f.write(d)
core.admin('startbt ' + core.path('several.torrent'))
number = re.search(r'\[\w+ *(\d+) *\][^\n]*several', core.admin('vd'))
core.admin('verify_chunks %s' % number.group(1))
check('the torrent is complete', until(lambda: '100.0' in core.admin('vd'), 20), core.admin('vd'))
core.stop()  # a torrent that is complete without a peer is seen when it starts
core.start()
moved('a torrent with several files', temp, incoming + '/directories/several',
      dict(files, sub=None))
core.stop()
finish()

"""The SHA-256 of the shared files: what the GUIs get, and when a file is read again"""
import http.server, threading
from core import *

one_host()
core = Core('core', share_scan_interval='0', verbosity='"share"', auto_commit='true',
            files={'donkey.ini': {'update_server_list_server': 'false'}})

def write(name, size):
    data = os.urandom(size)
    with open(core.path('incoming/files/' + name), 'wb') as f:
        f.write(data)
    return hashlib.sha256(data).hexdigest()

def sha256(uids):
    found = [u[11:] for u in uids if u.startswith('urn:sha256:')]
    # always the last one
    return found[0] if len(found) == 1 and uids[-1].endswith(found[0]) else found or None

class Shares:
    """what a GUI knows: {name: (number, SHA-256)}"""
    def __init__(self, version):
        self.gui, self.files, self.removed, self.messages = core.gui('admin', version), {}, [], 0
        self.take(self.gui.first)

    def take(self, messages):
        for op, d in messages:
            if op == 48:
                num, network, name, size, uids = shared_file(d)
                self.files[name] = num, sha256(uids)
                self.messages += 1
            elif op == 35:
                num = Fields(d).number('i')
                self.removed.append(num)
                self.files = {k: v for k, v in self.files.items() if v[0] != num}
                self.messages += 1

    def hashes(self):
        self.take(self.gui.read(.3))
        return {name: hash for name, (num, hash) in self.files.items()}

# more than one part of 16 MB, and not exact
hashes = {'small': write('small', 5000), 'parts': write('parts', (35 << 20) + 123)}
core.start()
new, old = Shares(46), Shares(45)
check('the GUI gets each hash when it is ready', until(lambda: new.hashes() == hashes, 40, 0), (new.hashes(), hashes))
old.messages = 0
seen = lambda: [old.hashes(), old.messages]

number = new.files['small'][0]
hashes['small'] = write('small', 6000)
os.utime(core.path('incoming/files/small'), (1600000000, 1600000000))
core.admin('reshare')
check('a file changes: the old number leaves, and a new one has the new hash',
      until(lambda: new.hashes() == hashes, 40, 0) and number in new.removed and new.files['small'][0] != number,
      (new.hashes(), hashes, number, new.removed))
number = new.files['small'][0]
os.remove(core.path('incoming/files/small'))
del hashes['small']
core.admin('reshare')
check('a file is removed', until(lambda: new.hashes() == hashes, 20, 0) and number in new.removed, (new.hashes(), number))
check('version 45: no message without a request, and no hash',
      set(old.hashes().values()) <= {None} and old.messages == 0, seen())

# a download of a web site: nobody asked for its hash, and it has it when it is shared
data = os.urandom(3 << 20)
class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        first, last = 0, len(data) - 1
        part = re.match(r'bytes=(\d+)-(\d+)?$', self.headers.get('Range', ''))
        if part:
            first, last = int(part[1]), min(int(part[2] or last), last)
        self.send_response(206 if part else 200)
        if part:
            self.send_header('Content-Range', 'bytes %d-%d/%d' % (first, last, len(data)))
        self.send_header('Content-Length', str(last + 1 - first))
        self.end_headers()
        if self.command == 'GET':
            self.wfile.write(data[first:last + 1])
    do_HEAD = do_GET
    def log_message(self, *args):
        pass
server = http.server.ThreadingHTTPServer((IP, 8000), Handler)
threading.Thread(target=server.serve_forever, daemon=True).start()
core.admin('http http://%s:8000/download.bin' % IP)
hashes['download.bin'] = hashlib.sha256(data).hexdigest()
check('a finished download has it too', until(lambda: new.hashes() == hashes, 60, 0), (new.hashes(), hashes))
new.gui.sock.close()
old.gui.sock.close()
core.stop()

read = lambda: core.log().count('SHA-256 of')
core.start()
new = Shares(46)
check('after a restart the hashes are there', until(lambda: new.hashes() == hashes, 20, 0), (new.hashes(), hashes))
check('and no file was read again', read() == 0, read())
core.admin('set share_compute_sha256 false')
write('later', 4000)
core.admin('reshare')
until(lambda: 'later' in Shares(46).files, 20)
later = Shares(46)
check('turned off: a new file has none, and the others keep it', later.hashes() == dict(hashes, later=None), later.hashes())
core.admin('set share_compute_sha256 true')
hashes['later'] = hashlib.sha256(open(core.path('incoming/files/later'), 'rb').read()).hexdigest()
check('turned on again: it gets it', until(lambda: later.hashes() == hashes, 20, 0), (later.hashes(), hashes))
core.stop()
finish()

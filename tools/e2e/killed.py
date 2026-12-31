"""A core killed some seconds after a change of its options and lists, or between the end
of a download and its move to the incoming directory. And a core where nothing changes"""
import http.server, threading
from core import *

inside, other_host = two_hosts()
files = {'donkey.ini': {'update_server_list_server': 'false', 'port': '4662'},
         'bittorrent.ini': {'dht_port': '0'}}
core = Core('changes', files=files, client_ip='"%s"' % IP, auto_commit='false', verbosity='"share"')
os.mkdir(core.path('movies'))
with open(core.path('movies/film.avi'), 'wb') as f:
    f.write(os.urandom(300000))
quiet = Core('quiet', OTHER_IP, inside, files=files, client_ip='"%s"' % OTHER_IP, allowed_ips='["%s";]' % IP)
payload = os.urandom(200000)

class Web(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header('Content-Length', str(len(payload)))
        self.end_headers()
        if self.command == 'GET':
            self.wfile.write(payload)
    do_HEAD = do_GET
    def log_message(self, *args):
        pass
web = http.server.ThreadingHTTPServer((IP, 8000), Web)
threading.Thread(target=web.serve_forever, daemon=True).start()

def saved(name, text):
    try:
        with open(core.path(name), errors='replace') as f:
            return re.search(text, f.read())
    except OSError:
        return None

def changes(what, commands, expected, seconds=40):
    """the files that have the changes some seconds after the commands"""
    print('--- ' + what)
    out = core.admin(*commands)
    start = time.monotonic()
    until(lambda: all(saved(*e) for e in expected), seconds)
    for name, text in expected:
        check('%s: %s' % (name, text), saved(name, text), out[-500:])
    print('     %.0f s' % (time.monotonic() - start))

def crash():
    core.process.kill()
    core.process.wait()
    core.start()

core.start()
quiet.start()
quiet_start = time.monotonic()

changes('a new core', [
    'set max_hard_upload_rate 33', 'set ED2K-max_sources_per_file 777', 'set BT-ask_tracker_threshold 33',
    'dllink ed2k://|server|10.99.0.77|4661|/', 'dllink http://%s:8000/finished.bin' % IP,
    'share 3 "%s"' % core.path('movies')], [
    ('downloads.ini', r'max_hard_upload_rate = 33\b'), ('downloads.ini', r'movies"[^}]*priority = 3\b'),
    ('donkey.ini', r'max_sources_per_file = 777'), ('bittorrent.ini', r'ask_tracker_threshold = 33\b'),
    ('servers.ini', r'10\.99\.0\.77'), ('shared_files_new.ini', r'film\.avi'),
    ('files.ini', r'done_files = \[\s*\{[\s\S]*finished\.bin[\s\S]*\bfiles = ')])
crash()
for command, text in (('voo', r'max_hard_upload_rate\W+33\b'), ('voo ED2K-max_sources_per_file', '777'),
                      ('vma', r'10\.99\.0\.77'), ('shares', r'3 +\S*movies')):
    out = core.admin(command)
    check('after the crash, %s: %s' % (command, text), re.search(text, out), out[-600:])
check('film.avi is not hashed again', until(lambda: 'film.avi' in core.admin('upstats') or None, 15)
      and 'New shared file' not in core.log(), core.log()[-600:])

changes('values that change in place', [
    'preferred true 10.99.0.77', 'share 5 "%s"' % core.path('movies')], [
    ('servers.ini', 'server_preferred = true'), ('downloads.ini', r'movies"[^}]*priority = 5\b')])

print('--- a finished download that is not in the incoming directory')
core.admin('set auto_commit true')
until(lambda: os.path.exists(core.path('incoming/files/finished.bin')), 25)
try:
    with open(core.path('incoming/files/finished.bin'), 'rb') as f:
        check('it gets there after the crash', f.read() == payload)
except OSError:
    check('it gets there after the crash', False, core.admin('vd'))

print('--- a core where nothing changes')
FILES = ('downloads.ini', 'users.ini', 'servers.ini', 'friends.ini', 'searches.ini', 'files.ini', 'donkey.ini',
         'bittorrent.ini', 'directconnect.ini', 'fileTP.ini', 'shared_files.ini', 'shared_files_new.ini',
         'shared_files_dc.ini', 'file_sources.ini')
def dates():
    return {f: os.stat(quiet.path(f)).st_mtime for f in FILES if os.path.exists(quiet.path(f))}
time.sleep(max(0, quiet_start + 25 - time.monotonic()))
before = dates()
# the time between two saves of the same file is a minute
time.sleep(max(0, quiet_start + 90 - time.monotonic()))
after = dates()
check('it does not write its files', before == after, [f for f in after if after[f] != before.get(f)])
core.stop()
quiet.stop()
other_host.stdin.close()
finish()

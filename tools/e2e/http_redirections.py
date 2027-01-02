"""FileTP: downloads whose address redirects to another one, in the same server or in another, also in the middle
of the file, when the last one is not valid anymore"""
import http.server, threading
from core import *

one_host()
ip('addr', 'add', OTHER_IP + '/32', 'dev', 'lo')
PORT = 8098
HERE, THERE = 'http://%s:%d' % (IP, PORT), 'http://%s:%d' % (OTHER_IP, PORT)
SIZE = 1 << 20
DATA = os.urandom(SIZE)
# what each address answers: another one
MOVED = {
    '/a/same.bin': '../b/./same.bin', '/b/./same.bin': '/real/same.bin', '/b/same.bin': '/real/same.bin',
    '/a/other.bin': THERE + '/real/other.bin', '/a/scheme.bin': '//%s:%d/real/scheme.bin' % (OTHER_IP, PORT),
    '/a/query.bin': '?to=http://example.org/', '/a/query.bin?to=http://example.org/': '/real/query.bin',
    '/a/login.bin': '/real/login.bin', '/a/secret.bin': THERE + '/real/secret.bin',
    '/a/loop.bin': '/a/loop.bin', '/a/ftp.bin': 'ftp://%s/x.bin' % IP, '/a/nowhere.bin': ''}
got, valid, held = [], set(), threading.Event()

class Site(http.server.BaseHTTPRequestHandler):
    """/temp/x goes to an address that is only for one GET: the first one ends in the middle, and the one of
    /temp/held.bin waits there"""
    def do_GET(self):
        host = self.headers['Host']
        got.append((self.command, host, self.path, dict(self.headers)))
        to = MOVED.get(self.path)
        kind, name = self.path.split('/')[1], self.path.split('/')[-1]
        if kind == 'temp':
            token = str(len(got))
            valid.add(token)
            to = '%s/once/%s/%s' % (THERE, token, name)
        if to is not None:
            self.send_response(302)
            self.send_header('Location', to)
            return self.end_headers()
        token = self.path.split('/')[2]
        if kind == 'once' and token not in valid or kind == 'busy':
            return self.send_error(403 if kind == 'once' else 503)
        first, last = 0, SIZE - 1
        part = re.match(r'bytes=(\d+)-(\d+)$', self.headers.get('Range', ''))
        if part:
            first, last = int(part[1]), int(part[2])
        self.send_response(206 if part else 200)
        if part:
            self.send_header('Content-Range', 'bytes %d-%d/%d' % (first, last, SIZE))
        if 'gzip' in self.headers.get('Accept-Encoding', ''):
            # the size of a compressed file is another one
            self.send_header('Content-Encoding', 'gzip')
            last = first + 999
        if kind != 'nosize':
            self.send_header('Content-Length', str(last + 1 - first))
        self.end_headers()
        if self.command == 'HEAD':
            return
        if kind == 'once':
            valid.discard(token)
            if first == 0:
                last = SIZE // 2
        try:
            self.wfile.write(DATA[first:last + 1])
            if name == 'held.bin' and first == 0:
                self.wfile.flush()
                held.wait(40)
        except OSError:
            pass
    do_HEAD = do_GET
    def log_message(self, *args):
        pass
threading.Thread(target=http.server.ThreadingHTTPServer(('', PORT), Site).serve_forever, daemon=True).start()

def arrived(name):
    try:
        with open(core.path('incoming/files/' + name), 'rb') as f:
            return f.read() == DATA
    except OSError:
        return False
def asked(name, command='GET'):
    return [(host, path, headers) for c, host, path, headers in got if c == command and path.split('?')[0].endswith(name)]
paused = lambda name, why: until(lambda: re.search(r'Pausing file %s \(%s' % (re.escape(name), why), core.log()), 25, .2)

core = Core('core', auto_commit='true', files={'donkey.ini': {'update_server_list_server': 'false'}}).start()
login = HERE.replace('//', '//me:pass@')
# the first one: a server has one referer for all its downloads
core.admin('http %s/a/other.bin %s/page?secret' % (HERE, HERE),
           *['http %s/a/%s.bin' % (HERE, name) for name in ('same', 'scheme', 'query', 'loop', 'ftp', 'nowhere')],
           'http %s/a/login.bin' % login,
           'http %s/a/secret.bin' % login, 'http %s/temp/cut.bin' % HERE,
           'http %s/busy/busy.bin' % HERE, 'http %s/nosize/nosize.bin' % HERE)
for name in 'same', 'scheme', 'query', 'other', 'login', 'secret', 'cut':
    check('%s.bin arrives' % name, until(lambda: arrived(name + '.bin'), 30, .2), (asked(name + '.bin'), core.log()[-900:]))
host, path, headers = asked('other.bin')[0]
check('the other server gets its name, with the port', host == '%s:%d' % (OTHER_IP, PORT), host)
check('and the site where the link was, not the page', headers['Referer'] == HERE + '/', headers)
check('the same server gets the password', all('Authorization' in h for _, _, h in asked('login.bin')), asked('login.bin'))
check('another one does not', not any('Authorization' in h for host, _, h in asked('secret.bin') if OTHER_IP in host)
      and any('Authorization' in h for _, _, h in asked('secret.bin', 'HEAD')), asked('secret.bin'))
ranges = [(path.split('/')[1], h['Range'].split('-')[0]) for _, path, h in asked('cut.bin')]
half = 'bytes=%d' % (SIZE // 2 + 1)
check('an address that is not valid anymore: the first one is asked again, for the rest', ranges == [
    ('once', 'bytes=0'), ('once', half), ('temp', half), ('once', half)], ranges)
check('a loop: paused, with the reason', paused('loop.bin', 'It redirects more than 10 times'), core.log()[-900:])
# on a busy computer the core can ask for the size again before the first time ends
loops, more = divmod(len(asked('loop.bin', 'HEAD')), 11)
check('and it ends', 1 <= loops <= 3 and more == 0, (loops, more))
check('to ftp', paused('ftp.bin', 'It redirects to an address of ftp, and only http'), core.log()[-900:])
check('to nowhere', paused('nowhere.bin', 'It redirects to nowhere'), core.log()[-900:])
check('a server that does not say the size', paused('nosize.bin', 'The server does not say the size'), core.log()[-900:])
check('a busy server: paused, as until now', paused('busy.bin', '.*503'), core.log()[-900:])
MOVED['/a/loop.bin'] = '/real/loop.bin'
number = re.search(r'\[T *(\d+)\].*loop.bin', core.admin('vd'))
core.admin('resume ' + number[1])
check('it can be resumed', until(lambda: arrived('loop.bin'), 30, .2), asked('loop.bin'))

print('--- after a restart')
core.admin('http %s/temp/held.bin' % HERE)
check('the other one waits in the middle', until(lambda: asked('held.bin'), 15) and not arrived('held.bin'), asked('held.bin'))
time.sleep(1)
core.stop()
with open(core.path('files.ini')) as f:
    saved = f.read()
check('the address of the user is saved, not the other one', '/temp/held.bin' in saved and '/once/' not in saved, saved)
got.clear()
held.set()
core.start()
check('it continues from that address', until(lambda: arrived('held.bin'), 40, .2), (asked('held.bin'), core.log()[-900:]))
ranges = [(path.split('/')[1], h['Range'].startswith('bytes=0-')) for _, path, h in asked('held.bin')]
check('and only the rest is asked', ranges == [('temp', False), ('once', False)], ranges)
with open(core.path('fileTP.ini')) as f:
    old = f.read()
check('old_urls has the addresses of the user', until(lambda: '/a/other.bin' in open(core.path('fileTP.ini')).read(), 5)
      and '/real/' not in old, old[-900:])
core.stop()
finish()

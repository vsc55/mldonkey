"""Web servers with TLS and their certificates, for the tests of https. To import it prepares the addresses, and the
authority that the cores trust"""
import http.server, ssl, threading
from core import *

one_host()
ip('addr', 'add', OTHER_IP + '/32', 'dev', 'lo')
DIR = os.environ['E2E_DIR']
NAME = 'site.test'
# only in the mounts of this test
with open(DIR + '/hosts', 'w') as f:
    f.write('127.0.0.1 localhost\n%s %s\n' % (IP, NAME))
subprocess.run(['mount', '--bind', DIR + '/hosts', '/etc/hosts'], check=True)

file = lambda name: '%s/%s.pem' % (DIR, name)
def certificate(name, *args, san='DNS:%s,IP:%s' % (NAME, IP), ca='ca'):
    """the certificate of [san], and its key, in name.pem"""
    command = ['openssl', 'req', '-x509', '-newkey', 'ec', '-pkeyopt', 'ec_paramgen_curve:P-256', '-nodes',
               '-subj', '/CN=' + name, '-keyout', file(name + '.key'), '-out', file(name)]
    command += ['-CA', file(ca), '-CAkey', file(ca + '.key')] if ca else []
    command += ['-addext', 'subjectAltName=' + san, '-addext', 'basicConstraints=critical,CA:FALSE'] if san else []
    subprocess.run(command + list(args), check=True, capture_output=True)
    with open(file(name), 'a') as out, open(file(name + '.key')) as key:
        out.write(key.read())
certificate('ca', san='', ca='')
certificate('other_ca', san='', ca='')
certificate('good')
certificate('unknown', ca='other_ca')
certificate('self', ca='')
certificate('name', san='DNS:other.test,IP:' + OTHER_IP)
certificate('expired', '-not_before', '20200101000000Z', '-not_after', '20210101000000Z')
certificate('future', '-not_before', '20900101000000Z', '-not_after', '20910101000000Z')
os.environ['SSL_CERT_FILE'] = file('ca')

SIZE = 3 << 20
DATA = os.urandom(SIZE)
PEERS = compact_peers([('192.0.2.%d' % n, 7000) for n in (1, 2)])
ANSWER = bencode({'interval': 1800, 'complete': 4, 'incomplete': 3, 'peers': PEERS})

class Site(http.server.BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'
    def setup(self):
        # here, and not in the thread that accepts
        if self.server.context:
            self.request.settimeout(20)
            try:
                self.request = self.server.context.wrap_socket(self.request, server_side=True)
            except OSError as e:
                self.server.failed.append(e)
                self.request = None
        if self.request:
            super().setup()
    def handle(self):
        if self.request:
            super().handle()
    def finish(self):
        if self.request:
            super().finish()
            try:
                if self.server.context and not self.server.rude:
                    self.request.unwrap()
            except OSError:
                pass
    def do_GET(self):
        s = self.server
        path, _, query = self.path.partition('?')
        s.asked.append((path, dict(self.headers)))
        name = path.split('/')[-1]
        if path.startswith('/to/'):
            self.send_response(302)
            self.send_header('Location', s.to + '/' + name)
            self.send_header('Content-Length', '0')
            return self.end_headers()
        data = {'announce': ANSWER, 'server.met': b'\x0e\0\0\0\0'}.get(name, DATA)
        if name.endswith('.torrent'):
            with open('%s/%s' % (DIR, name), 'rb') as f:
                data = f.read()
        part = re.match(r'bytes=(\d+)-(\d+)$', self.headers.get('Range', ''))
        first, last = (int(part[1]), min(int(part[2]), len(data) - 1)) if part else (0, len(data) - 1)
        self.send_response(206 if part else 200)
        if part:
            self.send_header('Content-Range', 'bytes %d-%d/%d' % (first, last, len(data)))
        if s.rude == 'no length':
            self.close_connection = True
        else:
            self.send_header('Content-Length', str(last + 1 - first))
        if name.endswith('.torrent'):
            self.send_header('Content-Type', 'application/x-bittorrent')
        self.end_headers()
        if self.command == 'GET':
            try:
                self.wfile.write(data[first:last + 1])
            except OSError as e:
                s.failed.append(e)
    do_HEAD = do_GET
    def log_message(self, *args):
        pass

class Server(http.server.ThreadingHTTPServer):
    """rude: it closes without the end of TLS"""
    daemon_threads = True
    def __init__(self, port, name='', rude='', to='', old=False):
        self.asked, self.failed, self.rude, self.to, self.context, self.names = [], [], rude, to, None, []
        if name:
            self.context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            self.context.load_cert_chain(file(name))
            self.context.sni_callback = lambda sock, name, context: self.names.append(name)
            if old:
                self.context.set_ciphers('ALL:@SECLEVEL=0')
                self.context.minimum_version = self.context.maximum_version = ssl.TLSVersion.TLSv1_1
        super().__init__((IP, port), Site)
        threading.Thread(target=self.serve_forever, daemon=True).start()
    def paths(self):
        return [path for path, headers in self.asked]
    def url(self, name, host=NAME):
        return '%s://%s:%d/%s' % ('https' if self.context else 'http', host, self.server_port, name)

WHY = {'unknown': 'it is of an unknown authority', 'self': 'it is self-signed', 'name': 'it is for another name',
       'expired': 'it has expired', 'future': 'it is not valid yet'}
# what the log and the messages say
REJECTED = 'certificate is not accepted'
OF_SERVER = 'The certificate of the server is not accepted: '
# the options of bittorrent.ini
ONLY_TRACKERS = {'use_trackers': 'true', 'dht_port': '0', 'tracker_port': '0', 'ask_tracker_threshold': '0'}

def bad_sites():
    """{name: a server with a certificate that is not right}"""
    return {name: Server(8450 + n, name) for n, name in enumerate(WHY)}

def new_torrent(name, *trackers):
    return torrent('%s/%s.torrent' % (DIR, name), name, announce=trackers[0],
                   **{'announce-list': [[t] for t in trackers]})

def arrived(core, name):
    try:
        with open(core.path('incoming/files/' + name), 'rb') as f:
            return f.read() == DATA
    except OSError:
        return False

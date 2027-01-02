"""https: the web interface. The certificate that the core creates, and another one"""
from tls_sites import *

core = Core('core', https_port='4443')
core.start()
core.admin('startbt ' + new_torrent('a.bin', 'http://192.0.2.1/a'))

print('--- web interface')
mine = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
mine.check_hostname, mine.verify_mode = False, ssl.CERT_NONE
PORT = 4443
def connect(context=mine, name='localhost', source=None):
    return context.wrap_socket(socket.create_connection(('127.0.0.1', PORT), PATIENCE, source), server_hostname=name)
def page(path, sock=None, slow=False, *headers):
    s = sock or connect()
    login = base64.b64encode(b'admin:').decode()
    s.sendall(('GET %s HTTP/1.0\r\nHost: localhost:%d\r\nAuthorization: Basic %s\r\n%s\r\n\r\n' % (
        path, PORT, login, '\r\n'.join(headers or ['X-MLDonkey-Request: 1']))).encode())
    data = b''
    while True:
        if slow:
            time.sleep(.01)
        d = s.recv(2000 if slow else 65536)  # an error if it was cut: suppress_ragged_eofs is the other way
        if not d:
            return data.decode('latin1')
        data += d
pem = core.path('https.pem')
check('the core created its certificate', until(lambda: 'a new certificate was created' in core.log(), 1), core.log())
check('only its user can read it', os.stat(pem).st_mode & 0o777 == 0o600, oct(os.stat(pem).st_mode))
trust = ssl.create_default_context(cafile=pem)
for name in 'localhost', '127.0.0.1', socket.gethostname():
    try:
        with connect(trust, name) as s:
            check('it is right for %s, with %s' % (name, s.version()), s.version() == 'TLSv1.3', s.version())
    except OSError as e:
        check('it is right for ' + name, False, e)
text = page('/submit?q=vd')
check('a page', text.startswith('HTTP/1.1 200') and 'a.bin' in text, text[:300])
big = page('/submit?q=longhelp')
length = int(re.search(r'Content-length: (\d+)', big).group(1))
check('a big one is complete', len(big.split('\r\n\r\n', 1)[1]) == length > 30000, (len(big), length))
text = page('/submit?q=longhelp', None, True)
check('also for who reads slowly', len(text.split('\r\n\r\n', 1)[1]) > 30000, len(text))
text = page('/submit?q=pause+1', None, False, 'Origin: https://localhost:%d' % PORT)
check('the actions have the same protection', text.startswith('HTTP/1.1 403'), text[:300])
text = core.web('admin', '/submit?q=vd')
check('the page without TLS is still there', text.startswith('HTTP/1.1 200'), text[:300])
context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
context.check_hostname, context.verify_mode = False, ssl.CERT_NONE
context.maximum_version = ssl.TLSVersion.TLSv1_2
with connect(context) as s:
    check('TLS 1.2', s.version() == 'TLSv1.2' and page('/submit?q=vd', s).startswith('HTTP/1.1 200'))
context.set_ciphers('ALL:@SECLEVEL=0')
context.minimum_version, context.maximum_version = ssl.TLSVersion.TLSv1, ssl.TLSVersion.TLSv1_1
try:
    connect(context)
    check('TLS 1.1 is refused', False)
except OSError as e:
    check('TLS 1.1 is refused', True)
idle = [socket.create_connection(('127.0.0.1', PORT)) for _ in range(5)]
idle[0].sendall(b'\x16\x03\x01')
idle[1].sendall(b'GET / HTTP/1.0\r\n\r\n')
idle[2].sendall(os.urandom(3000))
check('http in this port, noise, and who says nothing, stop nobody', page('/submit?q=vd').startswith('HTTP/1.1 200'))
idle[1].settimeout(5)
text = read_all(idle[1])
check('and http gets no page', b'HTTP' not in text and b'html' not in text.lower(), text)
try:
    with connect(source=('127.0.0.2', 0)) as s:
        check('who is not in allowed_ips gets nothing', not page('/', s))
except OSError:
    check('who is not in allowed_ips gets nothing', True)
answer = core.admin('set https_port %d' % GUI)
check('the port is checked as the others', 'is already used by the option gui_port' in answer, answer)

print('--- another certificate')
shutil.copy(file('good'), core.path('mine.pem'))
core.admin('set https_certificate ' + core.path('mine.pem'))
def serves(cn):
    with connect() as s:
        return ('CN=' + cn).encode() in subprocess.run(['openssl', 'x509', '-inform', 'DER', '-noout', '-subject',
            '-nameopt', 'RFC2253'], input=s.getpeercert(True), capture_output=True).stdout
check('a new option is used without a restart', serves('good'))
time.sleep(1.1)
shutil.copy(file('name'), core.path('mine.pem'))
check('and a new file', serves('name'))
time.sleep(1.1)
with open(core.path('mine.pem'), 'w') as f:
    f.write('nothing\n')
check('with a wrong one, the last one stays', serves('name') and serves('name'))
check('and the log says it once', core.log().count('mine.pem: the certificate') == 1, core.log()[-900:])
core.stop()

finish()

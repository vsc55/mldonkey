"""Start a core in an empty directory, and talk with it as its interfaces do"""
import base64, hashlib, os, re, shutil, socket, struct, subprocess, sys, tempfile, time

EXE = os.path.abspath(os.environ.get('MLNET', './mlnet'))
MLD_HASH = os.path.join(os.path.dirname(EXE), 'mld_hash')
# address of this side in the network of the tests. Not 127.0.0.1: the core ignores
# the peers and trackers of its own host
IP = '10.99.0.1'
OTHER_IP = '10.99.0.2'
TELNET, GUI, WEB = 4000, 4001, 4080
# seconds without an answer of a core: on a busy machine it can need several
PATIENCE = 30

failed = 0

def check(what, ok, info=''):
    global failed
    failed += not ok
    print(('ok   ' if ok else 'FAIL ') + what + ('' if ok else ': %.400r' % (info,)), flush=True)
    return ok

def finish():
    print('failed: %d' % failed)
    sys.exit(1 if failed else 0)

def until(condition, seconds, pause=.5):
    """the last value of the condition: true, or false after that time"""
    end = time.monotonic() + seconds
    while True:
        value = condition()
        if value or time.monotonic() > end:
            return value
        time.sleep(pause)

def ip(*args):
    subprocess.run(['ip', *args], check=True)

def one_host():
    ip('link', 'set', 'lo', 'up')
    ip('addr', 'add', IP + '/32', 'dev', 'lo')

def two_hosts():
    """a second network namespace with OTHER_IP: the start of a command to run in it"""
    ip('link', 'set', 'lo', 'up')
    # it ends when this process does
    other = subprocess.Popen(['unshare', '-n', 'cat'], stdin=subprocess.PIPE)
    mine = os.readlink('/proc/self/ns/net')
    until(lambda: os.readlink('/proc/%d/ns/net' % other.pid) != mine, 5, .05)
    inside = ['nsenter', '-t', str(other.pid), '-n']
    ip('link', 'add', 'mld0', 'type', 'veth', 'peer', 'name', 'mld1')
    ip('link', 'set', 'mld1', 'netns', str(other.pid))
    ip('addr', 'add', IP + '/24', 'dev', 'mld0')
    ip('link', 'set', 'mld0', 'up')
    for args in (['link', 'set', 'lo', 'up'], ['addr', 'add', OTHER_IP + '/24', 'dev', 'mld1'],
                 ['link', 'set', 'mld1', 'up']):
        subprocess.run(inside + ['ip'] + args, check=True)
    return inside, other

def string(s):
    s = s.encode()
    return struct.pack('<h', len(s)) + s

def int32(n):
    return struct.pack('<i', n)

def gui_message(opcode, *fields):
    body = struct.pack('<h', opcode) + b''.join(fields)
    return int32(len(body)) + body

def read_all(sock):
    """until the other side closes, or sends nothing for the timeout of the socket"""
    data = b''
    try:
        while True:
            d = sock.recv(65536)
            if not d:
                break
            data += d
    except socket.timeout:
        pass
    return data

class Core:
    options = {
        'enable_donkey': 'true', 'enable_bittorrent': 'true', 'enable_overnet': 'false',
        'enable_kademlia': 'false', 'enable_fasttrack': 'false', 'enable_directconnect': 'false',
        'upnp_port_forwarding': 'false', 'web_infos': '[]', 'gift_port': '0',
        'html_use_gzip': 'false', 'allow_local_network': 'true',
        'max_hard_upload_rate': '0', 'max_hard_download_rate': '0',
        # without it nobody can connect, not even from this host
        'allowed_ips': '["127.0.0.1";]'}

    def __init__(self, name, ip='127.0.0.1', inside=(), files={}, **options):
        self.dir = os.path.join(os.environ.get('E2E_DIR') or tempfile.mkdtemp(), name)
        self.ip, self.inside = ip, list(inside)
        self.passwords = {'admin': ''}
        os.makedirs(self.dir + '/incoming/files', 0o700)
        files = dict(files)
        files['downloads.ini'] = dict(self.options, **options)
        for file, values in files.items():
            with open(self.path(file), 'w') as f:
                f.writelines('%s = %s\n' % v for v in values.items())
        self.process = None

    def path(self, name):
        return os.path.join(self.dir, name)

    def start(self, *args):
        self.process = subprocess.Popen(
            self.inside + [EXE, '-stdout', *args], env=dict(os.environ, MLDONKEY_DIR=self.dir),
            stdout=open(self.path('log.txt'), 'w'), stderr=subprocess.STDOUT, cwd=self.dir)
        def ready():
            try:
                # the port is open some time before the core answers
                with socket.create_connection((self.ip, TELNET), PATIENCE) as s:
                    return bool(s.recv(1000))
            except OSError:
                return False
        if not until(ready, 20, .1):
            print(self.log()[-2000:])
            sys.exit('the core does not start')
        return self

    def log(self):
        with open(self.path('log.txt'), errors='replace') as f:
            return f.read()

    def has_tls(self):
        """built with GnuTLS"""
        return re.search(r'Features:.* tls ', self.admin('buildinfo')) is not None

    def telnet(self, user, *commands):
        s = socket.create_connection((self.ip, TELNET), PATIENCE)
        lines = ['auth %s %s' % (user, self.passwords[user] or '""'), *commands, 'q']
        s.sendall(('\n'.join(lines) + '\n').encode())
        return re.sub(rb'\x1b\[[0-9;]*m', b'', read_all(s)).decode('latin1')

    def admin(self, *commands):
        return self.telnet('admin', *commands)

    def web(self, user, path, *headers):
        """as a script; with [headers], only with those ones"""
        s = socket.create_connection((self.ip, WEB), PATIENCE)
        login = base64.b64encode(('%s:%s' % (user, self.passwords[user])).encode()).decode()
        headers = headers or ['X-MLDonkey-Request: 1']
        s.sendall(('GET %s HTTP/1.0\r\nHost: %s:%d\r\nAuthorization: Basic %s\r\n%s\r\n\r\n'
                   % (path, self.ip, WEB, login, '\r\n'.join(headers))).encode())
        return read_all(s).decode('latin1')

    def gui(self, user, version=43):
        return Gui(self, user, version)

    def shares(self):
        """(number of the network, name, uids, format) of each shared file, as a
        GUI that connects now sees them. Not for torrents of several files"""
        result = []
        gui = Gui(self, 'admin', 43, login=False)
        for op, d in gui.send(gui_message(52, string(self.passwords['admin']), string('admin'))):
            if op == 48:
                def text(pos):
                    n = struct.unpack('<H', d[pos:pos + 2])[0]
                    return d[pos + 2:pos + 2 + n].decode(), pos + 2 + n
                name, pos = text(8)
                pos += 8 + 8 + 4
                count, pos = struct.unpack('<H', d[pos:pos + 2])[0], pos + 2
                uids = []
                for _ in range(count):
                    uid, pos = text(pos)
                    uids.append(uid)
                subfiles, pos = struct.unpack('<H', d[pos:pos + 2])[0], pos + 2
                result.append((struct.unpack('<i', d[4:8])[0], os.path.basename(name), uids,
                               None if subfiles else text(pos)[0]))
        gui.sock.close()
        return result

    def totals(self):
        """bytes sent and received since it started: {name of the network, or None for all: (sent, received)}"""
        result = {}
        gui = self.gui('admin')
        for op, d in gui.first + gui.read(1):  # the message 49 comes each second
            if op == 49:
                result[None] = struct.unpack('<qq', d[:16])
            elif op == 20:
                pos = 4
                n = struct.unpack('<H', d[pos:pos + 2])[0]
                name, pos = d[pos + 2:pos + 2 + n].decode(), pos + 2 + n + 1
                pos += 2 + struct.unpack('<H', d[pos:pos + 2])[0]
                result[name] = struct.unpack('<qq', d[pos:pos + 16])
        gui.sock.close()
        return result

    def stop(self):
        """check that it ends well"""
        check('%s: still running' % os.path.basename(self.dir), self.process.poll() is None)
        self.admin('kill')
        try:
            code = self.process.wait(20)
        except subprocess.TimeoutExpired:
            self.process.kill()
            code = 'timeout'
        check('%s: exit 0' % os.path.basename(self.dir), code == 0, code)
        lines = [re.sub(r'\[\d+-\d+\]', '[...]', l[20:].strip()) for l in self.log().splitlines()
                 if re.search('xception|unexpected', l)]
        for l in sorted(set(lines)):
            print('     log: %s (%d)' % (l, lines.count(l)))

class Gui:
    def __init__(self, core, user, version, login=True):
        self.data = b''
        self.sock = socket.create_connection((core.ip, GUI), 5)
        self.sock.sendall(gui_message(0, int32(version)))
        if login:
            self.sock.sendall(gui_message(52, string(core.passwords[user]), string(user)))
            # what every GUI gets after the login: it has a welcome (19), or the password is wrong (47). With a busy
            # machine they can take more than a second, and then they would be taken as the answer of what comes next
            self.first = self.read(1)
            end = time.monotonic() + 15
            while not {19, 47} & {op for op, d in self.first} and time.monotonic() < end:
                time.sleep(.1)
                self.first += self.read(1)

    def read(self, silence=.5):
        """the messages that arrive until there is nothing for some time: (opcode, data)"""
        self.sock.settimeout(silence)
        self.data += read_all(self.sock)
        messages = []
        while len(self.data) >= 4:
            n = struct.unpack('<i', self.data[:4])[0]
            if len(self.data) < 4 + n:
                break
            messages.append((struct.unpack('<h', self.data[4:6])[0], self.data[6:4 + n]))
            self.data = self.data[4 + n:]
        return messages

    def send(self, *messages, expect=None):
        """the answers; with [expect], wait for a message with that opcode"""
        self.sock.sendall(b''.join(messages))
        answers = self.read()
        end = time.monotonic() + 15
        while expect is not None and expect not in [op for op, d in answers] \
                and time.monotonic() < end:
            answers += self.read()
        return answers

class Fields:
    """the fields of a message, in their order"""
    def __init__(self, data):
        self.data, self.pos = data, 0

    def number(self, format):
        n = struct.unpack_from('<' + format, self.data, self.pos)[0]
        self.pos += struct.calcsize('<' + format)
        return n

    def text(self):
        n = self.number('H')
        self.pos += n
        return self.data[self.pos - n:self.pos].decode()

    def list(self, element):
        return [element() for _ in range(self.number('H'))]

    def rest(self):
        return self.data[self.pos:]

def shared_file(data):
    """message 48, since version 41: number, network, name, size and uids. Not for torrents of several files"""
    f = Fields(data)
    num, network, name, size = f.number('i'), f.number('i'), f.text(), f.number('q')
    f.pos += 12
    return num, network, os.path.basename(name), size, f.list(f.text)

def console(messages):
    return b''.join(d for op, d in messages if op == 19).decode('latin1')

def refusals(messages):
    """messages 60: opcode, reason, number, option, text"""
    result = []
    for op, d in messages:
        if op == 60:
            fields, pos = list(struct.unpack('<hhi', d[:8])), 8
            for _ in range(2):
                n = struct.unpack('<H', d[pos:pos + 2])[0]
                fields.append(d[pos + 2:pos + 2 + n].decode())
                pos += 2 + n
            result.append(tuple(fields))
    return result

def bencode(v):
    if isinstance(v, int):
        return b'i%de' % v
    if isinstance(v, str):
        v = v.encode()
    if isinstance(v, bytes):
        return b'%d:%s' % (len(v), v)
    if isinstance(v, list):
        return b'l' + b''.join(map(bencode, v)) + b'e'
    return b'd' + b''.join(bencode(k) + bencode(v[k]) for k in sorted(v)) + b'e'

def bdecode(data, pos=0):
    """the value at that position, and where it ends"""
    c = data[pos:pos + 1]
    if c == b'i':
        end = data.index(b'e', pos)
        return int(data[pos + 1:end]), end + 1
    if c in b'ld':
        values, pos = [], pos + 1
        while data[pos:pos + 1] != b'e':
            value, pos = bdecode(data, pos)
            values.append(value)
        return (values if c == b'l' else dict(zip(values[::2], values[1::2]))), pos + 1
    start = data.index(b':', pos) + 1
    end = start + int(data[pos:start - 1])
    return data[start:end], end

def torrent(file, name, announce='http://192.0.2.1/a', files=None, data=b'x' * 1000, **fields):
    """write a torrent of one piece"""
    info = {'name': name, 'piece length': 262144, 'pieces': hashlib.sha1(data).digest()}
    if files:
        info['files'] = [{'length': len(data) // len(files), 'path': p} for p in files]
    else:
        info['length'] = len(data)
    with open(file, 'wb') as f:
        f.write(bencode(dict(announce=announce, info=info, **fields)))
    return file

def compact_peers(peers):
    return b''.join(socket.inet_aton(a) + struct.pack('>H', p) for a, p in peers)

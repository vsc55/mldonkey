"""Direct Connect: a simulated hub, and simulated clients that send files"""
import os, re, socket, socketserver, subprocess, threading
from core import *

users, talk, lock = {}, [], threading.Lock()
class Hub(socketserver.StreamRequestHandler):
    """an NMDC hub: it sends the messages of each client to the others"""
    def send(self, message):
        try:
            self.wfile.write(message.encode('latin1') + b'|')
        except OSError:
            pass
    def handle(self):
        nick = None
        self.send('$Lock EXTENDEDPROTOCOLtesthubtesthub Pk=test')
        try:
            while True:
                message = b''
                while not message.endswith(b'|'):
                    c = self.rfile.read(1)
                    if not c:
                        return
                    message += c
                message = message[:-1].decode('latin1')
                talk.append((nick, message))
                command, _, args = message.partition(' ')
                with lock:
                    others = [u for n, u in users.items() if n != nick]
                    if command == '$Supports':
                        self.send('$Supports TTHSearch NoGetINFO UserIP2')
                    elif command == '$ValidateNick':
                        nick = args
                        self.info = '$MyINFO $ALL %s $ $1\x01$$0$' % nick
                        users[nick] = self
                        self.send('$HubName test hub')
                        self.send('$Hello ' + nick)
                    elif command == '$GetNickList':
                        self.send('$NickList ' + ''.join(n + '$$' for n in users))
                        for u in users.values():
                            self.send(u.info)
                    elif command == '$MyINFO':
                        self.info = message
                        for u in users.values():
                            u.send(message)
                    elif command == '$Search':
                        for u in others:
                            u.send(message)
                    elif command in ('$ConnectToMe', '$RevConnectToMe'):
                        to = args.split(' ')[0 if command == '$ConnectToMe' else 1]
                        if to in users:
                            users[to].send(message)
                    elif command == '$SR':
                        message, _, to = message.rpartition('\x05')
                        if to in users:
                            users[to].send(message)
        except (OSError, ValueError):
            pass
        finally:
            with lock:
                if users.get(nick) is self:
                    del users[nick]
def start_hub(ip, port):
    Hub.address = ip, port
    socketserver.ThreadingTCPServer.allow_reuse_address = True
    socketserver.ThreadingTCPServer.daemon_threads = True
    threading.Thread(target=socketserver.ThreadingTCPServer((ip, port), Hub).serve_forever, daemon=True).start()

class Seller:
    """a client of this hub, without a connection to it. [files]: for each hash, the data that it sends and
    where it closes the connection. It doesn't send the ones that begin before [first]"""
    def __init__(self, nick, first=0):
        self.nick, self.first, self.files, self.asked = nick, first, {}, []
        self.info = '$MyINFO $ALL %s $ $1\x01$$0$' % nick
        with lock:
            users[nick] = self
            for u in users.values():
                u.send(self.info)

    def have(self, root, name, data, end=None, found=True):
        self.files[root] = name, data, len(data) if end is None else end, found

    def here(self, to):
        """the other one asks at once for what it waits for from this one"""
        users[to].send(self.info)

    def send(self, message):
        """a message of the hub"""
        m = re.match(r'\$ConnectToMe \S+ ([\d.]+):(\d+)', message)
        if m:
            threading.Thread(target=self.talk, args=((m.group(1), int(m.group(2))),), daemon=True).start()
        m = re.match(r'\$Search ([\d.]+):(\d+) .*TTH:(\w+)', message)
        if m and m.group(3) in self.files and self.files[m.group(3)][3]:
            name, data = self.files[m.group(3)][:2]
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
                s.sendto(('$SR %s dir\\%s\x05%d 1/1\x05TTH:%s (%s:%d)|' % (
                    self.nick, name, len(data), m.group(3), *Hub.address)).encode(), (m.group(1), int(m.group(2))))

    def talk(self, address):
        try:
            with socket.create_connection(address, 20) as s, s.makefile('rb') as f:
                def read(command):
                    while True:
                        message = b''
                        while not message.endswith(b'|'):
                            c = f.read(1)
                            if not c:
                                raise OSError
                            message += c
                        if message.startswith(command):
                            return message[:-1].decode('latin1')
                s.sendall(b'$MyNick %s|$Lock EXTENDEDPROTOCOLseller Pk=test|' % self.nick.encode())
                read(b'$Key')
                s.sendall(b'$Supports XmlBZList ADCGet TTHF|$Direction Upload 1|$Key x|')
                while True:
                    root, start = re.match(r'\$ADCGET file TTH/(\w+) (\d+) -1', read(b'$ADCGET')).groups()
                    start = int(start)
                    name, data, end, _ = self.files[root]
                    self.asked.append((name, start))
                    if start < self.first or start >= end:
                        s.sendall(b'$MaxedOut|')
                        return
                    s.sendall(b'$ADCSND file TTH/%s %d %d|' % (root.encode(), start, len(data) - start))
                    s.sendall(data[start:end])
                    if end < len(data):
                        return
        except (OSError, KeyError, AttributeError):
            pass

class DcCore(Core):
    """a core that only has Direct Connect, and a hub for it"""
    HUB = '10.99.0.9', 4111

    def __init__(self, name):
        Core.__init__(self, name, IP, client_ip='"%s"' % IP, force_client_ip='true', allowed_ips='["%s";]' % IP,
                      auto_commit='true', enable_directconnect='true', enable_donkey='false', enable_bittorrent='false',
                      files={'directconnect.ini': {'client_port': '4444', 'login': 'mldonkey', 'search_timeout': '3'}})
        ip('addr', 'add', self.HUB[0] + '/32', 'dev', 'lo')
        start_hub(*self.HUB)

    def connect(self):
        self.start()
        self.admin('dcn %s %d' % self.HUB)
        def connected():
            if 'mldonkey' not in users:
                self.admin('c ' + re.search(r'Connect +(\d+)\]', self.admin('vma')).group(1))
            return 'mldonkey' in users
        check('the core is in the hub', until(connected, 40, 2), self.admin('vma'))

    def make(self, name, size):
        """its data, the same with another byte, and its hash"""
        data, path = os.urandom(size), self.path(name)
        with open(path, 'wb') as f:
            f.write(data)
        out = subprocess.run([MLD_HASH, '-hash', 'bp', path], stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT).stdout.decode()
        os.remove(path)
        return data, bytes([data[0] ^ 1]) + data[1:], re.findall(r'bitprint:\w+\.([A-Z2-7]{39})', out)[-1]

    def download(self, seller, root, name, size):
        self.admin('dcloadfile %s %s dir %s %d' % (seller.nick, root, name, size))

    def arrived(self, name, data, seconds=40, seller=None):
        """[seller]: who the core has to find before, with a search"""
        def there():
            if seller:
                seller.here('mldonkey')
            try:
                with open(self.path('incoming/files/' + name), 'rb') as f:
                    return f.read() == data
            except OSError:
                return False
        return until(there, seconds, 1)

    def queue(self):
        return self.admin('vd').partition('> > vd')[2]

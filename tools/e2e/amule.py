"""Downloads in both directions with aMule, with a simulated eDonkey server"""
import glob, hashlib, os, shutil, socket, socketserver, struct, subprocess, sys, threading, time
from core import *

if not shutil.which('amuled'):
    sys.exit('amuled and amulecmd are needed (packages amule-daemon and amule-utils)')
inside, other_host = two_hosts()
SERVER_IP, SERVER_PORT = '10.99.0.9', 4661
ip('addr', 'add', SERVER_IP + '/32', 'dev', 'lo')
BLOCK = 9728000
# not one block of 9728000 bytes: aMule 2.3.3 never accepts it, it checks the block with the
# hash of the file
# aMule sends about 350 KB/s here whatever its limits are, so it has less to send
SIZES = {'mldonkey': {'small': 1000, 'two_blocks': 2 * BLOCK, 'two_and_a_part': 2 * BLOCK + 12345},
         'amule': {'small': 1000, 'one_and_a_part': BLOCK + 12345}}

offered = {}        # address: hashes
class Server(socketserver.StreamRequestHandler):
    """it gives a high ID, and the clients that offer a file"""
    def handle(self):
        address = OTHER_IP if self.client_address[0] == OTHER_IP else IP
        def send(opcode, data):
            self.wfile.write(struct.pack('<BIB', 0xe3, len(data) + 1, opcode) + data)
        try:
            while True:
                protocol, size = struct.unpack('<BI', self.rfile.read(5))
                message = self.rfile.read(size)
                if protocol == 0xd4:
                    import zlib
                    message = message[:1] + zlib.decompress(message[1:])
                if message[0] == 0x01:              # login
                    send(0x40, socket.inet_aton(address) + struct.pack('<I', 0))
                    send(0x34, struct.pack('<II', 2, 6))
                elif message[0] == 0x15:            # files
                    offered.setdefault(address, []).append(message)
                elif message[0] in (0x19, 0x23):    # sources of a file
                    file = message[1:17]
                    sources = [a for a in (IP, OTHER_IP) if a != address
                               and any(file in m for m in offered.get(a, []))]
                    send(0x42, file + bytes([len(sources)]) + b''.join(
                        socket.inet_aton(a) + struct.pack('<H', 4662) for a in sources))
        except (OSError, struct.error):
            pass
socketserver.ThreadingTCPServer.allow_reuse_address = True
socketserver.ThreadingTCPServer.daemon_threads = True
threading.Thread(target=socketserver.ThreadingTCPServer(
    (SERVER_IP, SERVER_PORT), Server).serve_forever, daemon=True).start()

# aMule 2.3.3 sometimes stops reading a connection that is much faster than this, or any one if it has
# no limit (MaxDownload): its socket stays full of data that it never takes. A failure says if it was that
core = Core('core', IP, client_ip='"%s"' % IP, force_client_ip='true', max_hard_upload_rate='3000',
            allowed_ips='["%s";]' % IP, auto_commit='true',
            files={'donkey.ini': {'port': '4662', 'update_server_list_server': 'false'}})
home = os.path.join(os.path.dirname(core.dir), 'amule')
for d in 'Incoming', 'Temp':
    os.makedirs('%s/.aMule/%s' % (home, d))
password = hashlib.md5(b'secret').hexdigest()
with open(home + '/.aMule/amule.conf', 'w') as f:
    f.write('''[eMule]
Nick=amule
Port=4662
UDPPort=4672
UDPEnable=1
Autoconnect=0
ConnectToKad=0
ConnectToED2K=1
FilterLanIPs=0
Serverlist=0
AddServerListFromServer=0
AddServerListFromClient=0
SlotAllocation=1000
UploadCapacity=10000
MaxUpload=10000
DownloadCapacity=10000
MaxDownload=10000
IncomingDir=%s/.aMule/Incoming
TempDir=%s/.aMule/Temp
[ExternalConnect]
AcceptExternalConnections=1
ECAddress=%s
ECPort=4712
ECPassword=%s
''' % (home, home, OTHER_IP, password))

sums, paths = {}, {}
def make(owner, directory):
    for name, size in SIZES[owner].items():
        name = '%s_%s.bin' % (owner, name)
        data = os.urandom(size)
        sums[name] = hashlib.md5(data).hexdigest()
        paths[name] = os.path.join(directory, name)
        with open(paths[name], 'wb') as f:
            f.write(data)
make('mldonkey', core.path('incoming/files'))
make('amule', home + '/.aMule/Incoming')

def link(name):
    out = subprocess.run([MLD_HASH, '-hash', 'ed2k', paths[name]],
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT).stdout.decode()
    return 'ed2k://|file|%s|%d|%s|/' % (name, os.path.getsize(paths[name]),
                                        re.findall('[0-9A-Fa-f]{32}', out)[-1])
links = {name: link(name) for name in sums}

amuled = subprocess.Popen(inside + ['amuled', '-c', home + '/.aMule'], env=dict(os.environ, HOME=home),
                          stdout=open(home + '/output.txt', 'w'), stderr=subprocess.STDOUT)
def amule(*commands):
    return '\n'.join(subprocess.run(
        ['amulecmd', '-h', OTHER_IP, '-p', '4712', '-P', 'secret', '-c', c],
        env=dict(os.environ, HOME=home), stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT).stdout.decode(errors='replace') for c in commands)
check('aMule starts', until(lambda: 'eD2k' in amule('status'), 30), amule('status'))
def offers(owner, address):
    """has it announced all of its files?"""
    messages = list(offered.get(address, []))
    return all(any(bytes.fromhex(links[n].split('|')[4]) in m for m in messages)
               for n in links if n.startswith(owner))
core.start()
core.admin('n %s %d' % (SERVER_IP, SERVER_PORT))
amule('add ed2k://|server|%s|%d|/' % (SERVER_IP, SERVER_PORT), 'connect ed2k')
# each of them announces its new files once a minute
connected = time.monotonic()
check('both offer their files', until(lambda: core.admin('c') and offers('mldonkey', IP)
                                      and offers('amule', OTHER_IP), 100, 2),
      ({a: len(m) for a, m in offered.items()}, amule('status'), core.admin('vma')))

def here(directory, owner):
    done = []
    for name in sums:
        if name.startswith(owner):
            try:
                with open(os.path.join(directory, name), 'rb') as f:
                    if hashlib.md5(f.read()).hexdigest() == sums[name]:
                        done.append(name)
            except OSError:
                pass
    return done
print('     %d s until the files are announced' % (time.monotonic() - connected))
def links_of(owner, address):
    """with the source: they ask the server for it once a minute, or later"""
    return ['%s|sources,%s:4662|/' % (links[n], address) for n in sums if n.startswith(owner)]
from_amule = lambda: here(core.path('incoming/files'), 'amule')
from_mldonkey = lambda: here(home + '/.aMule/Incoming', 'mldonkey')
def unread():
    out = subprocess.run(inside + ['ss', '-tnH', 'state', 'established', '( sport = :4662 or dport = :4662 )'],
                         stdout=subprocess.PIPE).stdout.decode()
    return '%d bytes that aMule does not read' % sum(int(l.split()[0]) for l in out.splitlines())
# One direction after the other. aMule forgets a source when its connection is closed before it asks
# for the file: the core closes it when it has finished, and also when both connect at the same time
start = time.monotonic()
amule(*['add ' + l for l in links_of('mldonkey', IP)])
until(lambda: len(from_mldonkey()) == len(SIZES['mldonkey']), 100, 1)
print('     %d s' % (time.monotonic() - start))
check('from MLDonkey to aMule', len(from_mldonkey()) == len(SIZES['mldonkey']), (unread(), from_mldonkey(), amule('show dl')[-700:]))
start = time.monotonic()
core.admin(*['dllink ' + l for l in links_of('amule', OTHER_IP)])
until(lambda: len(from_amule()) == len(SIZES['amule']), 60, 1)
print('     %d s' % (time.monotonic() - start))
check('from aMule to MLDonkey', len(from_amule()) == len(SIZES['amule']), (unread(), from_amule(), core.admin('vd')[-700:]))
clients = core.admin('vma') + core.admin('uploaders')
core.stop()
check('aMule: still running', amuled.poll() is None)
amule('shutdown')
finish()

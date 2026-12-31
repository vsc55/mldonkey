"""A core killed in the middle of an eDonkey download: the list of downloads and the progress"""
import glob, os, re, socket, socketserver, struct, subprocess, threading
from core import *

inside, other_host = two_hosts()
SERVER_IP = '10.99.0.9'
ip('addr', 'add', SERVER_IP + '/32', 'dev', 'lo')
BLOCK = 9728000
SIZE = 4 * BLOCK + 12345

class Server(socketserver.StreamRequestHandler):
    """an eDonkey server that knows the seller as the source of all the files"""
    def handle(self):
        def send(opcode, data):
            self.wfile.write(struct.pack('<BIB', 0xe3, len(data) + 1, opcode) + data)
        try:
            while True:
                size = struct.unpack('<BI', self.rfile.read(5))[1]
                message = self.rfile.read(size)
                if message[0] == 0x01:              # login
                    send(0x40, socket.inet_aton(OTHER_IP) + struct.pack('<I', 0))
                elif message[0] in (0x19, 0x23):    # sources of a file
                    send(0x42, message[1:17] + b'\1' + socket.inet_aton(IP) + struct.pack('<H', 4662))
        except (OSError, struct.error):
            pass
socketserver.ThreadingTCPServer.daemon_threads = True
threading.Thread(target=socketserver.ThreadingTCPServer(
    (SERVER_IP, 4661), Server).serve_forever, daemon=True).start()

def core(name, ip, inside=(), **options):
    return Core(name, ip, inside, client_ip='"%s"' % ip, force_client_ip='true',
                allowed_ips='["%s";]' % IP, auto_commit='true',
                files={'donkey.ini': {'port': '4662', 'update_server_list_server': 'false'},
                       'bittorrent.ini': {'enable_dht': 'false'}}, **options)
seller, buyer = core('from', IP), core('to', OTHER_IP, inside, max_hard_download_rate='700', save_progress_delay='5.0')
data = os.urandom(SIZE)
with open(seller.path('incoming/files/film.bin'), 'wb') as f:
    f.write(data)
seller.start()
buyer.start()
check('the file is shared', until(lambda: 'New shared file' in seller.log(), 60), seller.log()[-600:])
out = subprocess.run([MLD_HASH, '-hash', 'ed2k', seller.path('incoming/files/film.bin')],
                     stdout=subprocess.PIPE, stderr=subprocess.STDOUT).stdout.decode()
md4 = re.findall('[0-9A-Fa-f]{32}', out)[-1]
link = 'dllink ed2k://|file|film.bin|%d|%s|/|sources,%s:4662|/' % (SIZE, md4, IP)

server = 'dllink ed2k://|server|%s|4661|/' % SERVER_IP

def downloaded():
    """bytes that the core says it has, and its blocks: missing, partial, complete, verified"""
    text = buyer.admin('vd 1')
    numbers = re.search(r'Partial +(\d+)[\s\S]*Chunks: \d+ = (\d+) \+ (\d+) \+ (\d+) \+ (\d+)', text)
    return [int(n) for n in numbers.groups()] if numbers else None

def crash():
    buyer.process.kill()
    buyer.process.wait()

def saved():
    try:
        with open(buyer.path('files.ini'), errors='replace') as f:
            return f.read()
    except OSError:
        return ''

print('--- the list of downloads')
buyer.admin('groupadd friends false', 'useradd anna secret friends', 'useradd gone secret', 'userdel gone')
buyer.passwords['anna'] = 'secret'
buyer.telnet('anna', link)
check('it is saved soon', until(lambda: 'film.bin' in saved(), 20), saved()[-300:])
buyer.admin('priority 7 1', 'rename 1 "my film.bin"')
check('and its changes', until(lambda: 'my film.bin' in saved() and re.search(r'file_priority = 7\b', saved()), 20),
      saved()[-300:])
def has_blocks():
    now = downloaded()
    return now and now[0] > BLOCK and now[4] >= 1 and now
def progress():
    """the bytes and verified blocks that files.ini says, when there is one"""
    size, blocks = (re.search(p, saved()) for p in (r'file_downloaded = (\d+)', r'file_chunks = "?(\d+)'))
    return size and blocks and '3' in blocks.group(1) and [int(size.group(1)), blocks.group(1).count('3')]
there = until(has_blocks, 60)
check('some blocks arrive', there, buyer.admin('vd 1'))
# more than what it had when the list changed, that is also saved
more = lambda: progress() and progress()[0] > (there or [0])[0] + 2000000
check('the progress is saved while it downloads', until(more, 30), (progress(), there, downloaded()))
kept = progress() or [0, 0]
crash()
buyer.start()
now = downloaded() or [0] * 5
check('it goes on from there', now[0] >= kept[0] > BLOCK and now[4] >= kept[1] > 0, (kept, now))
text = buyer.admin('vd 1')
users = buyer.admin('users')
check('it has the users that were made with commands', re.search(r'\banna\b.*friends', users)
      and not re.search(r'\bgone\b', users), users)
check('it has the download with its name, owner and priority', all(s in text for s in
      ('my film.bin', 'anna/friends', 'priority 7')), text)

print('--- without the list')
crash()
for f in glob.glob(buyer.path('files.ini*')) + glob.glob(buyer.path('old_config/files.ini*')):
    os.remove(f)
buyer.start()
check('the data that was there is a download again', until(downloaded, 20), buyer.admin('vd'))
buyer.admin('set max_hard_download_rate 0', server)
most, states = 0, [downloaded()]
def look():
    global most
    now = downloaded()
    if now:
        most = max(most, now[0])
        if states[-1] != now:
            states.append(now)
    return now
def checked():
    # without the hashes, that come from the seller, this does nothing
    buyer.admin('verify_chunks 1')
    now = look()
    return now and now[3] == 0
check('it checks the data when it has the hashes', until(checked, 90, 3), states)
print('     before: %s, after: %s' % (there, states))
check('the good blocks stay, and only them', there and states[-1][4] >= there[4] and states[-1][0] < SIZE, states)
check('never more than the size of the file', most <= SIZE, states)
buyer.stop()
seller.stop()
other_host.stdin.close()
finish()

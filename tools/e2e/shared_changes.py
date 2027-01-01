"""Shared files that change, are copied or removed: what eDonkey shares after looking again"""
import re, subprocess
from core import *

one_host()
core = Core('core', enable_bittorrent='false',
            files={'donkey.ini': {'update_server_list_server': 'false'}})

def write(name, size, version):
    path = core.path('incoming/files/' + name)
    with open(path, 'wb') as f:
        f.write(os.urandom(size))
    # the date has to change even if the test is fast
    set_date(path, version * 100)
    return ed2k(path)

dates = {}
def set_date(path, seconds):
    """with a part of a second, as real files have"""
    dates[path] = 1700000000827455660 + seconds * 10**9
    os.utime(path, ns=(dates[path],) * 2)

def ed2k(path):
    out = subprocess.run([MLD_HASH, '-hash', 'ed2k', path],
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT).stdout.decode()
    return re.findall('[0-9A-Fa-f]{32}', out)[-1].upper()

def shares():
    """(name, hash) of each shared file"""
    return sorted((name, ''.join(uids).replace('urn:ed2k:', '').upper())
                  for network, name, uids, format in core.shares())

def look_again(what, new, *expected):
    """[new]: how many files it has to hash since it started"""
    expected = sorted(expected)
    hashed = lambda: core.log().count('New shared file')
    def ready():
        # it does nothing if it is still looking
        core.admin('reshare')
        return hashed() >= new and shares() == expected
    until(ready, 40, 1)
    time.sleep(1)  # and it stays so
    now = hashed(), shares()
    check(what, now == (new, expected), (now, new, expected))

a, b, c = write('a.bin', 5000, 0), write('b.bin', 6000, 0), write('c.bin', 7000, 0)
core.start()
look_again('three files', 3, ('a.bin', a), ('b.bin', b), ('c.bin', c))
a, b = write('a.bin', 5000, 1), write('b.bin', 9000, 1)
set_date(core.path('incoming/files/c.bin'), 900)
look_again('other data (with the same size and with another one), and only another date', 6,
           ('a.bin', a), ('b.bin', b), ('c.bin', c))
os.remove(core.path('incoming/files/b.bin'))
shutil.copy(core.path('incoming/files/c.bin'), core.path('incoming/files/d.bin'))
look_again('a file removed, and a copy of another one', 7, ('a.bin', a), ('c.bin', c))
b, d = write('b.bin', 6000, 2), write('d.bin', 7000, 2)
look_again('the removed name is used again, and the copy changes', 9,
           ('a.bin', a), ('b.bin', b), ('c.bin', c), ('d.bin', d))

# the requests of a client for a.bin, and what a GUI knows of them
peer = socket.create_connection((IP, int(re.search(r'port = (\d+)', open(core.path('donkey.ini')).read()).group(1))), 5)
def send(opcode, data):
    peer.sendall(struct.pack('<BIB', 0xe3, len(data) + 1, opcode) + data)
send(0x01, b'\x10' + os.urandom(16) + socket.inet_aton(IP) + struct.pack('<H', 4662) + int32(1) +
     b'\2' + string('\1') + string('peer') + bytes(6))
check('the core answers the client', peer.recv(100)[5:6] == b'\x4c')
gui = core.gui('admin')
gui.send(gui_message(49))
requests, got = 0, []
def told():
    # a 49 arrives each second: without a long silence
    got.extend(struct.unpack('<iqi', d[:16])[2] for op, d in gui.read(.2) if op == 34)
    return got
for n in 1, 2, 3, 4:
    for _ in range(n):
        send(0x58, bytes.fromhex(a))
        time.sleep(.2)
    requests += n
    time.sleep(.5)
    got.clear()
    gui.sock.sendall(gui_message(49))
    until(told, 4, 0)
    check('%d requests, the GUI knows it' % n, got == [requests], (got, requests))
core.stop()

# with the hashes saved by the other start
b = write('b.bin', 6000, 3)
core.start()
look_again('a file that changed while the core was stopped', 1,
           ('a.bin', a), ('b.bin', b), ('c.bin', c), ('d.bin', d))
now = {path: os.stat(path).st_mtime_ns for path in dates}
check('the core does not change the dates of the files', now == dates, (now, dates))
core.stop()
finish()

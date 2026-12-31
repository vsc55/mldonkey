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
    os.utime(path, (1700000000 + version * 100,) * 2)
    return ed2k(path)

def ed2k(path):
    out = subprocess.run([MLD_HASH, '-hash', 'ed2k', path],
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT).stdout.decode()
    return re.findall('[0-9A-Fa-f]{32}', out)[-1].upper()

def shares():
    """(name, hash) of each shared file, as a GUI that connects now sees them"""
    result = []
    gui = Gui(core, 'admin', 43, login=False)
    for op, d in gui.send(gui_message(52, string(''), string('admin'))):
        if op == 48:
            n = struct.unpack('<H', d[8:10])[0]
            name, pos = d[10:10 + n].decode(), 10 + n + 8 + 8 + 4
            count, pos = struct.unpack('<H', d[pos:pos + 2])[0], pos + 2
            uids = []
            for _ in range(count):
                n = struct.unpack('<H', d[pos:pos + 2])[0]
                uids.append(d[pos + 2:pos + 2 + n].decode())
                pos += 2 + n
            result.append((os.path.basename(name), ''.join(uids).replace('urn:ed2k:', '').upper()))
    gui.sock.close()
    return sorted(result)

def look_again(what, new, *expected):
    """[new]: how many files it has to hash since it started"""
    expected = sorted(expected)
    hashed = lambda: core.log().count('New shared file')
    def ready():
        # it does nothing if it is still looking
        core.admin('reshare')
        return hashed() >= new and shares() == expected
    until(ready, 20, 1)
    time.sleep(1)  # and it stays so
    now = hashed(), shares()
    check(what, now == (new, expected), (now, new, expected))

a, b, c = write('a.bin', 5000, 0), write('b.bin', 6000, 0), write('c.bin', 7000, 0)
core.start()
look_again('three files', 3, ('a.bin', a), ('b.bin', b), ('c.bin', c))
a, b = write('a.bin', 5000, 1), write('b.bin', 9000, 1)
os.utime(core.path('incoming/files/c.bin'), (1700000900,) * 2)
look_again('other data (with the same size and with another one), and only another date', 6,
           ('a.bin', a), ('b.bin', b), ('c.bin', c))
os.remove(core.path('incoming/files/b.bin'))
shutil.copy(core.path('incoming/files/c.bin'), core.path('incoming/files/d.bin'))
look_again('a file removed, and a copy of another one', 7, ('a.bin', a), ('c.bin', c))
b, d = write('b.bin', 6000, 2), write('d.bin', 7000, 2)
look_again('the removed name is used again, and the copy changes', 9,
           ('a.bin', a), ('b.bin', b), ('c.bin', c), ('d.bin', d))
core.stop()

# with the hashes saved by the other start
b = write('b.bin', 6000, 3)
core.start()
look_again('a file that changed while the core was stopped', 1,
           ('a.bin', a), ('b.bin', b), ('c.bin', c), ('d.bin', d))
core.stop()
finish()

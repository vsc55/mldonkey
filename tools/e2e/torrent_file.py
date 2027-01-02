"""A GUI asks for the .torrent of a download or of a shared file: it gets the same bytes, or why not"""
from core import *

one_host()
# a buffer that is smaller than some of the torrents: the connection must not be closed
core = Core('core', interface_buffer='300000', files={'bittorrent.ini': {'dht_port': '0'}})
KEY = 'http://192.0.2.1/announce?key=secret'
os.makedirs(core.path('torrents/seeded'))
with open(core.path('incoming/files/shared.bin'), 'wb') as f:
    f.write(b's' * 1000)
shared = torrent(core.path('torrents/seeded/shared.bin.torrent'), 'shared.bin', KEY, data=b's' * 1000)
core.start()
core.admin('reshare_torrents')
for name, groups in (('owner', 'family'), ('friend', 'family'), ('stranger', 'none')):
    core.admin('groupadd family false', 'useradd %s %s %s' % (name, name, groups))
    core.passwords[name] = name

def write(file, size=1000, **info):
    """a torrent of a bit more than [size] bytes. They are not pieces: the other messages have all of them, and would
    be too big for the buffer. The bytes that are not UTF-8 are on purpose"""
    info = dict({'name': file + '.bin', 'piece length': 16384, 'length': 16384 * 50,
                 'pieces': os.urandom(1000), 'padding': os.urandom(size)}, **info)
    data = bencode({'announce': KEY, 'comment': b'caf\xe9 \xff\0\r\n\xc3\xa9', 'info': info})
    with open(core.path(file + '.torrent'), 'wb') as f:
        f.write(data)
    return data

def number(name):
    found = re.search(r'^\[\w+ *(\d+) *\].*' + re.escape(name), core.admin('vd'), re.M)
    if not check('%s is there' % name, found, core.admin('vd')):
        finish()
    return int(found.group(1))

def start(file, **more):
    data = write(file, **more)
    core.admin('startbt ' + core.path(file + '.torrent'))
    os.remove(core.path(file + '.torrent'))
    n = number(file + '.bin')
    core.admin('chown owner %d' % n, 'chgrp family %d' % n)
    return n, data

def parts(data):
    f = Fields(data)
    kind, num, result = f.number('h'), f.number('i'), f.number('h')
    if result:
        return kind, num, result, f.rest()
    private, name, size = f.number('b'), f.text(), f.number('i')
    return kind, num, result, private, name, size == len(f.rest()) and f.rest()

def ask(gui, num, kind=0):
    """the fields of the message 69"""
    messages = gui.send(gui_message(85, struct.pack('<h', kind), int32(num)), expect=69)
    data = [d for op, d in messages if op == 69]
    check('one message 69', len(data) == 1 and not refusals(messages), [(op, d[:200]) for op, d in messages])
    return parts(data[0]) if data else None

def refused(what, gui, num, kind=0):
    messages = gui.send(gui_message(85, struct.pack('<h', kind), int32(num)), expect=60)
    check(what, [r[:4] for r in refusals(messages)] == [(85, 1, num, '')] and 69 not in [op for op, d in messages], messages)

def same(what, answer, *expected):
    check(what, answer == expected, answer and [a[:80] if isinstance(a, bytes) else a for a in answer])

admin = core.gui('admin', 46)
first = Fields(next(d for op, d in admin.first if op == 0))
check('the core says that it knows the messages', [first.number('i') for _ in range(3)] == [46, 69, 85])

public, public_data = start('public')
private, private_data = start('private', private=1)
big, big_data = start('big', size=3000000)
huge, _ = start('huge', size=8 * 1024 * 1024)
same('the same bytes', ask(admin, public), 0, public, 0, 0, 'public.bin.torrent', public_data)
same('a private one', ask(admin, private), 0, private, 0, 1, 'private.bin.torrent', private_data)
same('one of 3 MB', ask(admin, big), 0, big, 0, 0, 'big.bin.torrent', big_data)
same('more than 8 MB', ask(admin, huge), 0, huge, 4, b'')

# five requests before the first answer is read
admin.sock.sendall(b''.join(gui_message(85, struct.pack('<h', 0), int32(n)) for n in (big, public, big, private, big)))
messages = []
until(lambda: messages.extend(admin.read()) or [op for op, d in messages].count(69) == 5, 30, .1)
check('five at once', [parts(d)[1::4] for op, d in messages if op == 69] == [(n, d) for n, d in (
      (big, big_data), (public, public_data), (big, big_data), (private, private_data), (big, big_data))],
      [(op, len(d)) for op, d in messages])

print('--- who can')
owner, friend, stranger = (core.gui(u, 46) for u in ('owner', 'friend', 'stranger'))
same('the owner', ask(owner, private), 0, private, 0, 1, 'private.bin.torrent', private_data)
refused('the group only sees the download', friend, private)
refused('another user', stranger, private)
refused('the same for one that does not exist', stranger, 9999)
same('an admin: it does not exist', ask(admin, 9999), 0, 9999, 1, b'')

print('--- without it')
core.admin('dllink ed2k://|file|other.bin|5000000|%s|/' % ('A' * 32))
other = number('other.bin')
same('a download of eDonkey', ask(admin, other), 0, other, 1, b'')
known = {public, private, big, huge, other}
core.admin('dllink magnet:?xt=urn:btih:%s&dn=alone' % ('c' * 40))
magnet = [int(n) for n in re.findall(r'^\[\w+ +(\d+)', core.admin('vd'), re.M) if int(n) not in known]
if check('a magnet link', len(magnet) == 1, core.admin('vd')):
    same('its torrent did not arrive yet', ask(admin, magnet[0]), 0, magnet[0], 2, b'')
saved = core.path('torrents/downloads/public.bin.torrent')
check('the file of the core', os.path.isfile(saved), os.listdir(core.path('torrents/downloads')))
os.rename(saved, saved + '.old')
same('its file is not there', ask(admin, public), 0, public, 3, b'')
os.mkfifo(saved)
same('it is not a file', ask(admin, public), 0, public, 3, b'')
os.remove(saved)
os.rename(saved + '.old', saved)
same('it is there again', ask(admin, public), 0, public, 0, 0, 'public.bin.torrent', public_data)

print('--- shared files')
files = {os.path.basename(name): num for num, network, name, size, uids in
         (shared_file(d) for op, d in admin.first if op == 48)}
if check('the torrent is shared', 'shared.bin' in files, files):
    num = files['shared.bin']
    with open(shared, 'rb') as f:
        same('its torrent', ask(admin, num, 1), 1, num, 0, 0, 'shared.bin.torrent', f.read())
    refused('only for admins', owner, num, 1)
    refused('also if it does not exist', owner, 9999, 1)
with open(core.path('incoming/files/plain.bin'), 'wb') as f:
    f.write(b'p' * 200000)
core.admin('reshare')
plain = {}
def found():
    plain.update((os.path.basename(shared_file(d)[2]), shared_file(d)[0]) for op, d in admin.read() if op == 48)
    return 'plain.bin' in plain
if check('another shared file', until(found, 60, .2), plain):
    same('it has no torrent', ask(admin, plain['plain.bin'], 1), 1, plain['plain.bin'], 1, b'')
same('a shared file that does not exist', ask(admin, 9999, 1), 1, 9999, 1, b'')
same('another kind', ask(admin, public, 7), 7, public, 1, b'')

print('--- GUI 45')
old = core.gui('admin', 45)
messages = old.send(gui_message(85, struct.pack('<h', 0), int32(public)))
check('nothing', not {60, 69} & {op for op, _ in messages}, messages)
check('and it continues', 19 in [op for op, _ in old.send(gui_message(29, string('uptime')), expect=19)])

core.stop()
finish()

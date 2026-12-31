"""verify_chunks: the blocks that are in the disk, and the bytes that the core counts"""
import base64, hashlib, os, re
from core import *

PIECE, PIECES = 262144, 12
SIZE = PIECE * PIECES - 1000
THERE = 0, 1, 5, 11  # the last one is shorter
one_host()
data = os.urandom(SIZE)
pieces = [data[i:i + PIECE] for i in range(0, SIZE, PIECE)]
info = {b'length': SIZE, b'name': b'recheck.bin', b'piece length': PIECE,
        b'pieces': b''.join(hashlib.sha1(p).digest() for p in pieces)}
core = Core('core', files={'bittorrent.ini': {'enable_dht': 'false', 'use_trackers': 'false'}})
core.start()
with open(core.path('a.torrent'), 'wb') as f:
    f.write(bencode({b'announce': b'http://%s:9/announce' % IP.encode(), b'info': info}))
core.admin('startbt ' + core.path('a.torrent'))

def state():
    text = core.admin('vd 1')
    numbers = re.search(r'Partial +(\d+)[\s\S]*Chunks: \d+ = (\d+) \+ (\d+) \+ (\d+) \+ (\d+)', text)
    return [int(n) for n in numbers.groups()] if numbers else text
check('nothing at first', state() == [0, PIECES, 0, 0, 0], state())

uid = base64.b32encode(hashlib.sha1(bencode(info)).digest()).decode()
with open(core.path('temp/BT-' + uid), 'r+b' if os.path.exists(core.path('temp/BT-' + uid)) else 'wb') as f:
    for i in THERE:
        f.seek(i * PIECE)
        f.write(pieces[i])
expected = [sum(len(pieces[i]) for i in THERE), PIECES - len(THERE), 0, 0, len(THERE)]
for time in 'first', 'second':
    core.admin('verify_chunks 1')
    speeds = []
    def checked():
        speeds.extend(re.findall(r'recheck\.bin.* (\S+) +\S+ *$', core.admin('vd'), re.M))
        return state() == expected
    until(checked, 20)
    until(lambda: checked() and False, 3)
    check('and it is not a download speed', speeds and set(speeds) == {'-'}, speeds)
    check('after the %s check, only what is in the disk' % time, state() == expected, (state(), expected))
core.stop()
finish()

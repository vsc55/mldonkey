"""BitTorrent: a GUI that is already connected gets the program of the clients that come"""
import hashlib, socket
from core import *

one_host()
info = {'name': 'program.bin', 'piece length': 1 << 18, 'length': 40 << 18, 'pieces': os.urandom(20 * 40)}
core = Core('core', files={'bittorrent.ini': {'dht_port': '0', 'client_port': '6882'}}).start()
with open(core.path('program.torrent'), 'wb') as f:
    f.write(bencode({'announce': 'http://192.0.2.1/a', 'info': info}))
core.admin('startbt ' + core.path('program.torrent'))

def come(program):
    """a client that connects, and says its program in the peer id later than the rest"""
    sock = socket.create_connection((IP, 6882), 10)
    sock.sendall(b'\x13BitTorrent protocol' + bytes(8) + hashlib.sha1(bencode(info)).digest())
    sock.settimeout(10)
    check('the core answers', sock.recv(20) == b'\x13BitTorrent protocol')
    time.sleep(2)
    sock.sendall(program + os.urandom(12))
    return sock
def messages(gui, seconds):
    # the core sends something each second: wait for some time, not for a silence
    got, end = [], time.monotonic() + seconds
    while time.monotonic() < end:
        got += gui.read(.2)
    return got
def programs(messages):
    """the descriptions of clients (message 15) that have the program"""
    return [d for op, d in messages if op == 15 and string('Transmission') in d and string('4.11') in d]

gui = core.gui('admin', 45)
check('no client at first', not [d for op, d in gui.first if op == 15])
sock = come(b'-TR4110-')
got = messages(gui, 3)
check('the GUI gets its program and its version, once', len(programs(got)) == 1,
      [(op, d) for op, d in got if op in (15, 16)])
check('and that it is connected', [d for op, d in got if op in (15, 16)], [op for op, d in got])
if programs(got):
    asks = core.gui('admin', 45)
    # the answer can already be in what send reads
    got = asks.send(gui_message(36, programs(got)[0][:4])) + messages(asks, 3)
    check('a GUI that asks for the client gets them too', programs(got), [op for op, d in got])
sock.close()
core.stop()
finish()
